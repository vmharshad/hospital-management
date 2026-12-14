"""Business logic for the hospital.

Views call these functions. They validate input, run SQL through the
request-scoped connection and raise ValidationError with a readable message
when a rule is broken. Keep HTTP concerns out of this module.
"""

import math
import sqlite3
from datetime import date, datetime

from .db import get_db

GENDERS = ("Female", "Male", "Other")
BLOOD_GROUPS = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")
PAYMENT_METHODS = ("Cash", "Card", "UPI", "Insurance")
APPOINTMENT_STATUSES = ("scheduled", "completed", "cancelled")
INVOICE_STATUSES = ("unpaid", "partially_paid", "paid")
INVOICE_STATUS_LABELS = {
    "unpaid": "Unpaid",
    "partially_paid": "Partially paid",
    "paid": "Paid",
}
EPSILON = 0.005

_DOCTOR_SELECT = (
    "SELECT d.*, dep.name AS department_name "
    "FROM doctors d JOIN departments dep ON dep.id = d.department_id"
)
_APPOINTMENT_SELECT = (
    "SELECT a.*, p.full_name AS patient_name, p.mrn AS patient_mrn, "
    "d.full_name AS doctor_name, dep.name AS department_name "
    "FROM appointments a "
    "JOIN patients p ON p.id = a.patient_id "
    "JOIN doctors d ON d.id = a.doctor_id "
    "JOIN departments dep ON dep.id = d.department_id"
)
_INVOICE_SELECT = (
    "SELECT i.*, p.full_name AS patient_name, p.mrn AS patient_mrn, "
    "COALESCE((SELECT SUM(pay.amount) FROM payments pay "
    "WHERE pay.invoice_id = i.id), 0) AS paid "
    "FROM invoices i JOIN patients p ON p.id = i.patient_id"
)


class ValidationError(ValueError):
    """Raised when input breaks a business rule. The message is user-facing."""


# --------------------------------------------------------------------------
# Input helpers
# --------------------------------------------------------------------------

def _now():
    return datetime.now().isoformat(timespec="seconds")


def _str(data, key, label="", required=False):
    value = str(data.get(key) or "").strip()
    if required and not value:
        raise ValidationError(f"{label} is required.")
    return value


def _id(value, label):
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{label} is required.")


def _email(value):
    if value and ("@" not in value or "." not in value.split("@")[-1]):
        raise ValidationError("Email address looks invalid.")
    return value


def _date(value, label):
    try:
        return date.fromisoformat(str(value or "").strip())
    except ValueError:
        raise ValidationError(f"{label} must be a valid date (YYYY-MM-DD).")


def _money(value, label, allow_zero=False):
    try:
        amount = float(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{label} must be a number.")
    if not math.isfinite(amount) or amount < 0 or (amount == 0 and not allow_zero):
        requirement = "zero or more" if allow_zero else "greater than zero"
        raise ValidationError(f"{label} must be {requirement}.")
    return round(amount, 2)


# --------------------------------------------------------------------------
# Departments
# --------------------------------------------------------------------------

def list_departments():
    return get_db().execute("SELECT * FROM departments ORDER BY name").fetchall()


def get_department(department_id):
    return get_db().execute(
        "SELECT * FROM departments WHERE id = ?", (department_id,)
    ).fetchone()


def create_department(name, description=""):
    name = (name or "").strip()
    if not name:
        raise ValidationError("Department name is required.")
    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO departments (name, description) VALUES (?, ?)",
            (name, (description or "").strip()),
        )
    except sqlite3.IntegrityError:
        raise ValidationError("A department with that name already exists.")
    db.commit()
    return cur.lastrowid


# --------------------------------------------------------------------------
# Patients
# --------------------------------------------------------------------------

def _patient_values(data):
    full_name = _str(data, "full_name", "Full name", required=True)
    dob = _date(data.get("date_of_birth"), "Date of birth")
    if dob > date.today():
        raise ValidationError("Date of birth cannot be in the future.")
    gender = _str(data, "gender")
    if gender not in GENDERS:
        raise ValidationError("Please choose a valid gender.")
    blood_group = _str(data, "blood_group")
    if blood_group and blood_group not in BLOOD_GROUPS:
        raise ValidationError("Please choose a valid blood group.")
    return {
        "full_name": full_name,
        "date_of_birth": dob.isoformat(),
        "gender": gender,
        "phone": _str(data, "phone"),
        "email": _email(_str(data, "email")),
        "address": _str(data, "address"),
        "blood_group": blood_group,
    }


def create_patient(data):
    values = _patient_values(data)
    db = get_db()
    cur = db.execute(
        "INSERT INTO patients (mrn, full_name, date_of_birth, gender, phone, "
        "email, address, blood_group, created_at) VALUES "
        "('', :full_name, :date_of_birth, :gender, :phone, :email, :address, "
        ":blood_group, :created_at)",
        {**values, "created_at": _now()},
    )
    patient_id = cur.lastrowid
    db.execute(
        "UPDATE patients SET mrn = ? WHERE id = ?",
        (f"MRN-{patient_id:06d}", patient_id),
    )
    db.commit()
    return patient_id


def update_patient(patient_id, data):
    if get_patient(patient_id) is None:
        return False
    values = _patient_values(data)
    assignments = ", ".join(f"{column} = :{column}" for column in values)
    db = get_db()
    db.execute(
        f"UPDATE patients SET {assignments} WHERE id = :id",
        {**values, "id": patient_id},
    )
    db.commit()
    return True


def get_patient(patient_id):
    return get_db().execute(
        "SELECT * FROM patients WHERE id = ?", (patient_id,)
    ).fetchone()


def list_patients(search=""):
    sql = "SELECT * FROM patients"
    params = []
    if search:
        sql += " WHERE full_name LIKE ? OR mrn LIKE ? OR phone LIKE ?"
        like = f"%{search}%"
        params = [like, like, like]
    sql += " ORDER BY full_name"
    return get_db().execute(sql, params).fetchall()


# --------------------------------------------------------------------------
# Doctors
# --------------------------------------------------------------------------

def _doctor_values(data):
    full_name = _str(data, "full_name", "Full name", required=True)
    department_id = _id(data.get("department_id"), "Department")
    if get_department(department_id) is None:
        raise ValidationError("Please choose a valid department.")
    return {
        "full_name": full_name,
        "department_id": department_id,
        "specialization": _str(data, "specialization"),
        "phone": _str(data, "phone"),
        "email": _email(_str(data, "email")),
        "consultation_fee": _money(
            data.get("consultation_fee") or 0, "Consultation fee", allow_zero=True
        ),
        "active": 1 if data.get("active") else 0,
    }


def create_doctor(data):
    values = _doctor_values(data)
    columns = ", ".join(values)
    placeholders = ", ".join(f":{column}" for column in values)
    db = get_db()
    cur = db.execute(
        f"INSERT INTO doctors ({columns}) VALUES ({placeholders})", values
    )
    db.commit()
    return cur.lastrowid


def update_doctor(doctor_id, data):
    if get_doctor(doctor_id) is None:
        return False
    values = _doctor_values(data)
    assignments = ", ".join(f"{column} = :{column}" for column in values)
    db = get_db()
    db.execute(
        f"UPDATE doctors SET {assignments} WHERE id = :id",
        {**values, "id": doctor_id},
    )
    db.commit()
    return True


def get_doctor(doctor_id):
    return get_db().execute(
        _DOCTOR_SELECT + " WHERE d.id = ?", (doctor_id,)
    ).fetchone()


def list_doctors(department_id=None, active_only=False):
    sql = _DOCTOR_SELECT
    clauses, params = [], []
    if department_id:
        clauses.append("d.department_id = ?")
        params.append(department_id)
    if active_only:
        clauses.append("d.active = 1")
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY d.full_name"
    return get_db().execute(sql, params).fetchall()


# --------------------------------------------------------------------------
# Appointments
# --------------------------------------------------------------------------

def _parse_datetime(value):
    try:
        when = datetime.fromisoformat(str(value or ""))
    except ValueError:
        raise ValidationError("Please provide a valid date and time.")
    return when.replace(second=0, microsecond=0)


def create_appointment(data):
    patient_id = _id(data.get("patient_id"), "Patient")
    doctor_id = _id(data.get("doctor_id"), "Doctor")
    if get_patient(patient_id) is None:
        raise ValidationError("Patient not found.")
    doctor = get_doctor(doctor_id)
    if doctor is None or not doctor["active"]:
        raise ValidationError("Please choose an active doctor.")

    when = _parse_datetime(data.get("scheduled_at"))
    if when < datetime.now().replace(second=0, microsecond=0):
        raise ValidationError("Appointments must be scheduled in the future.")
    scheduled = when.isoformat(timespec="minutes")

    db = get_db()
    clash = db.execute(
        "SELECT 1 FROM appointments WHERE doctor_id = ? AND scheduled_at = ? "
        "AND status = 'scheduled'",
        (doctor_id, scheduled),
    ).fetchone()
    if clash:
        raise ValidationError("This doctor already has an appointment at that time.")

    cur = db.execute(
        "INSERT INTO appointments (patient_id, doctor_id, scheduled_at, reason) "
        "VALUES (?, ?, ?, ?)",
        (patient_id, doctor_id, scheduled, _str(data, "reason")),
    )
    db.commit()
    return cur.lastrowid


def get_appointment(appointment_id):
    return get_db().execute(
        _APPOINTMENT_SELECT + " WHERE a.id = ?", (appointment_id,)
    ).fetchone()


def list_appointments(status=None, patient_id=None, from_now=False):
    sql = _APPOINTMENT_SELECT
    clauses, params = [], []
    if status:
        clauses.append("a.status = ?")
        params.append(status)
    if patient_id:
        clauses.append("a.patient_id = ?")
        params.append(patient_id)
    if from_now:
        clauses.append("a.scheduled_at >= ?")
        params.append(datetime.now().isoformat(timespec="minutes"))
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY a.scheduled_at"
    return get_db().execute(sql, params).fetchall()


def set_appointment_status(appointment_id, status):
    if status not in APPOINTMENT_STATUSES:
        raise ValidationError("Invalid appointment status.")
    if get_appointment(appointment_id) is None:
        return False
    db = get_db()
    db.execute(
        "UPDATE appointments SET status = ? WHERE id = ?", (status, appointment_id)
    )
    db.commit()
    return True


# --------------------------------------------------------------------------
# Billing and payments
# --------------------------------------------------------------------------

def _invoice_dict(row):
    data = dict(row)
    data["paid"] = round(data["paid"], 2)
    data["balance"] = round(data["amount"] - data["paid"], 2)
    if data["balance"] <= EPSILON:
        status = "paid"
    elif data["paid"] > EPSILON:
        status = "partially_paid"
    else:
        status = "unpaid"
    data["status"] = status
    data["status_label"] = INVOICE_STATUS_LABELS[status]
    return data


def create_invoice(data):
    patient_id = _id(data.get("patient_id"), "Patient")
    if get_patient(patient_id) is None:
        raise ValidationError("Patient not found.")
    description = _str(data, "description", "Description", required=True)

    appointment_id = data.get("appointment_id")
    if appointment_id in (None, ""):
        appointment_id = None
    else:
        appointment_id = _id(appointment_id, "Appointment")
        appointment = get_appointment(appointment_id)
        if appointment is None or appointment["patient_id"] != patient_id:
            raise ValidationError("Appointment does not belong to this patient.")

    amount_raw = data.get("amount")
    if amount_raw in (None, "") and appointment_id is not None:
        amount_raw = get_doctor(appointment["doctor_id"])["consultation_fee"]
    if amount_raw in (None, ""):
        raise ValidationError("Amount is required.")
    amount = _money(amount_raw, "Amount")

    db = get_db()
    cur = db.execute(
        "INSERT INTO invoices (invoice_no, patient_id, appointment_id, description, "
        "amount, created_at) VALUES ('', ?, ?, ?, ?, ?)",
        (patient_id, appointment_id, description, amount, _now()),
    )
    invoice_id = cur.lastrowid
    db.execute(
        "UPDATE invoices SET invoice_no = ? WHERE id = ?",
        (f"INV-{invoice_id:06d}", invoice_id),
    )
    db.commit()
    return invoice_id


def get_invoice(invoice_id):
    row = get_db().execute(
        _INVOICE_SELECT + " WHERE i.id = ?", (invoice_id,)
    ).fetchone()
    return _invoice_dict(row) if row else None


def list_invoices(patient_id=None, status=None):
    sql = _INVOICE_SELECT
    params = []
    if patient_id:
        sql += " WHERE i.patient_id = ?"
        params.append(patient_id)
    sql += " ORDER BY i.id DESC"
    invoices = [_invoice_dict(row) for row in get_db().execute(sql, params)]
    if status:
        invoices = [inv for inv in invoices if inv["status"] == status]
    return invoices


def list_payments(invoice_id):
    return get_db().execute(
        "SELECT * FROM payments WHERE invoice_id = ? ORDER BY id", (invoice_id,)
    ).fetchall()


def record_payment(invoice_id, data):
    invoice = get_invoice(invoice_id)
    if invoice is None:
        raise ValidationError("Invoice not found.")
    method = _str(data, "method")
    if method not in PAYMENT_METHODS:
        raise ValidationError("Please choose a valid payment method.")
    amount = _money(data.get("amount"), "Payment amount")
    if invoice["balance"] <= EPSILON:
        raise ValidationError("This invoice is already fully paid.")
    if amount > invoice["balance"] + EPSILON:
        raise ValidationError(
            f"Payment exceeds the outstanding balance of {invoice['balance']:.2f}."
        )
    db = get_db()
    cur = db.execute(
        "INSERT INTO payments (invoice_id, amount, method, reference, paid_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (invoice_id, amount, method, _str(data, "reference"), _now()),
    )
    db.commit()
    return cur.lastrowid


def billing_summary():
    row = get_db().execute(
        "SELECT COALESCE((SELECT SUM(amount) FROM invoices), 0) AS billed, "
        "COALESCE((SELECT SUM(amount) FROM payments), 0) AS collected"
    ).fetchone()
    billed = round(row["billed"], 2)
    collected = round(row["collected"], 2)
    return {
        "billed": billed,
        "collected": collected,
        "outstanding": round(billed - collected, 2),
    }


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------

def dashboard_stats():
    db = get_db()
    today = date.today().isoformat()

    def count(sql, params=()):
        return db.execute(sql, params).fetchone()[0]

    stats = {
        "patients": count("SELECT COUNT(*) FROM patients"),
        "active_doctors": count("SELECT COUNT(*) FROM doctors WHERE active = 1"),
        "appointments_today": count(
            "SELECT COUNT(*) FROM appointments "
            "WHERE scheduled_at LIKE ? AND status = 'scheduled'",
            (f"{today}%",),
        ),
        "appointments_scheduled": count(
            "SELECT COUNT(*) FROM appointments WHERE status = 'scheduled'"
        ),
    }
    stats.update(billing_summary())
    return stats
