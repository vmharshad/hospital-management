"""Unit tests for the business rules in hms.services."""

import pytest

from helpers import DOCTOR, FUTURE, PATIENT, department_id
from hms import services
from hms.services import ValidationError


# ---------------------------------------------------------------- departments

def test_default_departments_cover_multi_speciality(ctx):
    names = {d["name"] for d in services.list_departments()}
    assert {"Cardiology", "Orthopedics", "Pediatrics", "Neurology", "Emergency Medicine"} <= names
    assert len(names) >= 8


def test_create_department(ctx):
    dept_id = services.create_department("Radiology", "Imaging services")
    assert services.get_department(dept_id)["name"] == "Radiology"


def test_duplicate_department_rejected(ctx):
    with pytest.raises(ValidationError, match="already exists"):
        services.create_department("Cardiology")


def test_department_name_required(ctx):
    with pytest.raises(ValidationError, match="Department name is required"):
        services.create_department("   ")


# ------------------------------------------------------------------- patients

def test_create_patient_assigns_mrn(ctx):
    patient_id = services.create_patient(dict(PATIENT))
    patient = services.get_patient(patient_id)
    assert patient["mrn"] == f"MRN-{patient_id:06d}"
    assert patient["full_name"] == PATIENT["full_name"]
    assert patient["created_at"]


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"full_name": "   "}, "Full name is required."),
        ({"date_of_birth": "not-a-date"}, "must be a valid date"),
        ({"date_of_birth": "2999-01-01"}, "cannot be in the future"),
        ({"gender": "Unknown"}, "valid gender"),
        ({"blood_group": "Z+"}, "valid blood group"),
        ({"email": "bad-email"}, "Email address looks invalid"),
    ],
)
def test_patient_validation(ctx, overrides, message):
    with pytest.raises(ValidationError, match=message):
        services.create_patient({**PATIENT, **overrides})


def test_update_patient(ctx, patient_id):
    assert services.update_patient(patient_id, {**PATIENT, "phone": "555-9999"})
    assert services.get_patient(patient_id)["phone"] == "555-9999"


def test_update_missing_patient_returns_false(ctx):
    assert services.update_patient(9999, dict(PATIENT)) is False


def test_search_patients_by_name_mrn_or_phone(ctx):
    alice = services.create_patient({**PATIENT, "full_name": "Alice Zhang", "phone": "555-1111"})
    bob = services.create_patient({**PATIENT, "full_name": "Bob Stone", "phone": "555-2222"})

    assert [p["id"] for p in services.list_patients("Alice")] == [alice]
    assert [p["id"] for p in services.list_patients("555-2222")] == [bob]
    assert [p["id"] for p in services.list_patients(services.get_patient(alice)["mrn"])] == [alice]
    assert len(services.list_patients()) == 2


# -------------------------------------------------------------------- doctors

def test_doctor_requires_valid_department(ctx):
    with pytest.raises(ValidationError, match="valid department"):
        services.create_doctor({**DOCTOR, "department_id": 9999})


def test_negative_consultation_fee_rejected(ctx):
    with pytest.raises(ValidationError, match="Consultation fee must be zero or more"):
        services.create_doctor(
            {**DOCTOR, "department_id": department_id("Cardiology"), "consultation_fee": "-5"}
        )


def test_filter_doctors_by_department(ctx, doctor_id):
    assert [d["id"] for d in services.list_doctors(department_id=department_id("Cardiology"))] == [doctor_id]
    assert services.list_doctors(department_id=department_id("Neurology")) == []


def test_update_doctor_can_deactivate(ctx, doctor_id):
    data = {**DOCTOR, "department_id": department_id("Cardiology"), "active": ""}
    assert services.update_doctor(doctor_id, data)
    assert services.get_doctor(doctor_id)["active"] == 0
    assert services.list_doctors(active_only=True) == []


# --------------------------------------------------------------- appointments

def _book(patient_id, doctor_id, when=FUTURE):
    return services.create_appointment(
        {"patient_id": patient_id, "doctor_id": doctor_id, "scheduled_at": when, "reason": "Checkup"}
    )


def test_book_appointment(ctx, patient_id, doctor_id):
    appointment_id = _book(patient_id, doctor_id)
    appointment = services.get_appointment(appointment_id)
    assert appointment["status"] == "scheduled"
    assert appointment["patient_name"] == PATIENT["full_name"]
    assert appointment["department_name"] == "Cardiology"


def test_double_booking_rejected(ctx, patient_id, doctor_id):
    other = services.create_patient({**PATIENT, "full_name": "Second Patient"})
    _book(patient_id, doctor_id)
    with pytest.raises(ValidationError, match="already has an appointment"):
        _book(other, doctor_id)


def test_past_appointment_rejected(ctx, patient_id, doctor_id):
    with pytest.raises(ValidationError, match="in the future"):
        _book(patient_id, doctor_id, when="2020-01-01T09:00")


def test_invalid_datetime_rejected(ctx, patient_id, doctor_id):
    with pytest.raises(ValidationError, match="valid date and time"):
        _book(patient_id, doctor_id, when="tomorrow-ish")


def test_inactive_doctor_cannot_be_booked(ctx, patient_id, doctor_id):
    services.update_doctor(
        doctor_id, {**DOCTOR, "department_id": department_id("Cardiology"), "active": ""}
    )
    with pytest.raises(ValidationError, match="active doctor"):
        _book(patient_id, doctor_id)


def test_appointment_status_lifecycle(ctx, patient_id, doctor_id):
    appointment_id = _book(patient_id, doctor_id)
    assert services.set_appointment_status(appointment_id, "completed")
    assert services.list_appointments(status="completed")[0]["id"] == appointment_id
    assert services.list_appointments(status="scheduled") == []
    with pytest.raises(ValidationError, match="Invalid appointment status"):
        services.set_appointment_status(appointment_id, "lost")
    assert services.set_appointment_status(9999, "cancelled") is False


# ---------------------------------------------------------- billing / payments

def test_invoice_uses_doctor_fee_for_appointment(ctx, patient_id, doctor_id):
    appointment_id = _book(patient_id, doctor_id)
    invoice_id = services.create_invoice(
        {"patient_id": patient_id, "appointment_id": appointment_id, "description": "Consultation"}
    )
    invoice = services.get_invoice(invoice_id)
    assert invoice["amount"] == 500
    assert invoice["invoice_no"] == f"INV-{invoice_id:06d}"
    assert invoice["status"] == "unpaid"


def test_invoice_appointment_must_belong_to_patient(ctx, patient_id, doctor_id):
    appointment_id = _book(patient_id, doctor_id)
    other = services.create_patient({**PATIENT, "full_name": "Someone Else"})
    with pytest.raises(ValidationError, match="does not belong to this patient"):
        services.create_invoice(
            {"patient_id": other, "appointment_id": appointment_id, "description": "x", "amount": "10"}
        )


def test_invoice_amount_required_without_appointment(ctx, patient_id):
    with pytest.raises(ValidationError, match="Amount is required"):
        services.create_invoice({"patient_id": patient_id, "description": "Lab"})


def test_partial_then_full_payment(ctx, patient_id):
    invoice_id = services.create_invoice(
        {"patient_id": patient_id, "description": "Lab", "amount": "200"}
    )
    services.record_payment(invoice_id, {"amount": "50", "method": "Cash"})
    invoice = services.get_invoice(invoice_id)
    assert invoice["status"] == "partially_paid"
    assert invoice["balance"] == 150

    services.record_payment(invoice_id, {"amount": "150", "method": "UPI", "reference": "TX1"})
    invoice = services.get_invoice(invoice_id)
    assert invoice["status"] == "paid"
    assert invoice["balance"] == 0
    assert len(services.list_payments(invoice_id)) == 2


def test_overpayment_rejected(ctx, patient_id):
    invoice_id = services.create_invoice({"patient_id": patient_id, "description": "x", "amount": "200"})
    with pytest.raises(ValidationError, match="exceeds the outstanding balance of 200.00"):
        services.record_payment(invoice_id, {"amount": "200.01", "method": "Card"})


def test_fully_paid_invoice_rejects_more_payments(ctx, patient_id):
    invoice_id = services.create_invoice({"patient_id": patient_id, "description": "x", "amount": "20"})
    services.record_payment(invoice_id, {"amount": "20", "method": "Cash"})
    with pytest.raises(ValidationError, match="already fully paid"):
        services.record_payment(invoice_id, {"amount": "1", "method": "Cash"})


def test_invalid_payment_method_rejected(ctx, patient_id):
    invoice_id = services.create_invoice({"patient_id": patient_id, "description": "x", "amount": "20"})
    with pytest.raises(ValidationError, match="valid payment method"):
        services.record_payment(invoice_id, {"amount": "5", "method": "Bitcoin"})


def test_payment_on_missing_invoice_rejected(ctx):
    with pytest.raises(ValidationError, match="Invoice not found"):
        services.record_payment(9999, {"amount": "5", "method": "Cash"})


def test_billing_summary_and_status_filter(ctx, patient_id):
    first = services.create_invoice({"patient_id": patient_id, "description": "a", "amount": "200"})
    services.create_invoice({"patient_id": patient_id, "description": "b", "amount": "100"})
    services.record_payment(first, {"amount": "50", "method": "Cash"})

    summary = services.billing_summary()
    assert summary == {"billed": 300.0, "collected": 50.0, "outstanding": 250.0}
    assert [i["description"] for i in services.list_invoices(status="unpaid")] == ["b"]
    assert [i["description"] for i in services.list_invoices(status="partially_paid")] == ["a"]


def test_dashboard_stats(ctx, patient_id, doctor_id):
    _book(patient_id, doctor_id)
    stats = services.dashboard_stats()
    assert stats["patients"] == 1
    assert stats["active_doctors"] == 1
    assert stats["appointments_scheduled"] == 1
    assert stats["appointments_today"] == 0
