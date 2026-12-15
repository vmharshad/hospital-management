"""HTTP routes: server-rendered pages (bp) and a small JSON API (api_bp)."""

from datetime import date

from flask import (
    Blueprint,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

from . import services
from .services import (
    APPOINTMENT_STATUSES,
    BLOOD_GROUPS,
    GENDERS,
    INVOICE_STATUSES,
    PAYMENT_METHODS,
    WEEKDAYS,
    ValidationError,
)

bp = Blueprint("main", __name__)
api_bp = Blueprint("api", __name__)


@bp.app_context_processor
def inject_constants():
    return {
        "GENDERS": GENDERS,
        "BLOOD_GROUPS": BLOOD_GROUPS,
        "PAYMENT_METHODS": PAYMENT_METHODS,
        "APPOINTMENT_STATUSES": APPOINTMENT_STATUSES,
        "WEEKDAYS": WEEKDAYS,
        "today": date.today().isoformat(),
    }


def _int_or_none(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _parse_day(value):
    try:
        return date.fromisoformat(str(value or ""))
    except ValueError:
        return None


def _invoice_choices():
    return {
        "patients": services.list_patients(),
        "appointments": [
            a for a in services.list_appointments() if a["status"] != "cancelled"
        ],
    }


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------

@bp.route("/")
def dashboard():
    return render_template(
        "dashboard.html",
        stats=services.dashboard_stats(),
        upcoming=services.list_appointments(status="scheduled", from_now=True)[:10],
    )


# --------------------------------------------------------------------------
# Patients
# --------------------------------------------------------------------------

@bp.route("/patients")
def patients_list():
    search = request.args.get("q", "").strip()
    return render_template(
        "patients/list.html",
        patients=services.list_patients(search),
        search=search,
    )


@bp.route("/patients/new", methods=["GET", "POST"])
def patient_new():
    if request.method == "POST":
        try:
            patient_id = services.create_patient(request.form)
        except ValidationError as exc:
            return (
                render_template(
                    "patients/form.html",
                    form=request.form,
                    patient=None,
                    error=str(exc),
                ),
                400,
            )
        flash("Patient registered.", "success")
        return redirect(url_for("main.patient_detail", patient_id=patient_id))
    return render_template("patients/form.html", form={}, patient=None, error=None)


@bp.route("/patients/<int:patient_id>")
def patient_detail(patient_id):
    patient = services.get_patient(patient_id)
    if patient is None:
        abort(404)
    return render_template(
        "patients/detail.html",
        patient=patient,
        appointments=services.list_appointments(patient_id=patient_id),
        invoices=services.list_invoices(patient_id=patient_id),
    )


@bp.route("/patients/<int:patient_id>/edit", methods=["GET", "POST"])
def patient_edit(patient_id):
    patient = services.get_patient(patient_id)
    if patient is None:
        abort(404)
    if request.method == "POST":
        try:
            services.update_patient(patient_id, request.form)
        except ValidationError as exc:
            return (
                render_template(
                    "patients/form.html",
                    form=request.form,
                    patient=patient,
                    error=str(exc),
                ),
                400,
            )
        flash("Patient details updated.", "success")
        return redirect(url_for("main.patient_detail", patient_id=patient_id))
    return render_template(
        "patients/form.html", form=dict(patient), patient=patient, error=None
    )


# --------------------------------------------------------------------------
# Doctors
# --------------------------------------------------------------------------

def _doctor_form(form, doctor, selected_ids, error=None, status=200):
    body = render_template(
        "doctors/form.html",
        form=form,
        doctor=doctor,
        departments=services.list_departments(),
        selected_department_ids=selected_ids,
        error=error,
    )
    return (body, status) if status != 200 else body


@bp.route("/doctors")
def doctors_list():
    department_id = request.args.get("department_id", type=int)
    return render_template(
        "doctors/list.html",
        doctors=services.list_doctors(department_id=department_id),
        departments=services.list_departments(),
        selected_department=department_id,
    )


@bp.route("/doctors/new", methods=["GET", "POST"])
def doctor_new():
    if request.method == "POST":
        try:
            services.create_doctor(request.form)
        except ValidationError as exc:
            selected = [_int_or_none(v) for v in request.form.getlist("department_ids")]
            return _doctor_form(request.form, None, selected, str(exc), 400)
        flash("Doctor added.", "success")
        return redirect(url_for("main.doctors_list"))
    return _doctor_form({"active": "on"}, None, [])


@bp.route("/doctors/<int:doctor_id>/edit", methods=["GET", "POST"])
def doctor_edit(doctor_id):
    doctor = services.get_doctor(doctor_id)
    if doctor is None:
        abort(404)
    if request.method == "POST":
        try:
            services.update_doctor(doctor_id, request.form)
        except ValidationError as exc:
            selected = [_int_or_none(v) for v in request.form.getlist("department_ids")]
            return _doctor_form(request.form, doctor, selected, str(exc), 400)
        flash("Doctor details updated.", "success")
        return redirect(url_for("main.doctors_list"))
    return _doctor_form(
        dict(doctor), doctor, services.doctor_department_ids(doctor_id)
    )


@bp.route("/doctors/<int:doctor_id>/schedule", methods=["GET", "POST"])
def doctor_schedule(doctor_id):
    doctor = services.get_doctor(doctor_id)
    if doctor is None:
        abort(404)
    error = None
    if request.method == "POST":
        try:
            services.add_schedule_block(doctor_id, request.form)
        except ValidationError as exc:
            error = str(exc)
            status = 400
        else:
            flash("Visiting hours added.", "success")
            return redirect(url_for("main.doctor_schedule", doctor_id=doctor_id))
    else:
        status = 200
    return (
        render_template(
            "doctors/schedule.html",
            doctor=doctor,
            blocks=services.list_schedule(doctor_id),
            form=request.form if request.method == "POST" else {"slot_minutes": "15"},
            error=error,
        ),
        status,
    )


@bp.route("/doctors/<int:doctor_id>/schedule/<int:block_id>/delete", methods=["POST"])
def doctor_schedule_delete(doctor_id, block_id):
    if services.delete_schedule_block(doctor_id, block_id):
        flash("Visiting hours removed.", "success")
    else:
        flash("That visiting block no longer exists.", "error")
    return redirect(url_for("main.doctor_schedule", doctor_id=doctor_id))


@bp.route("/schedule")
def visitation_schedule():
    department_id = request.args.get("department_id", type=int)
    blocks = services.weekly_schedule(department_id=department_id)
    grouped = [
        (name, [b for b in blocks if b["weekday"] == index])
        for index, name in enumerate(WEEKDAYS)
    ]
    return render_template(
        "schedule.html",
        grouped=grouped,
        departments=services.list_departments(),
        selected_department=department_id,
    )


@bp.route("/schedule/new", methods=["GET", "POST"])
def visitation_schedule_new():
    """Create a visiting block for any doctor, picked from a list."""
    error = None
    status = 200
    if request.method == "POST":
        doctor_id = _int_or_none(request.form.get("doctor_id"))
        try:
            if doctor_id is None:
                raise ValidationError("Please choose a doctor.")
            services.add_schedule_block(doctor_id, request.form)
        except ValidationError as exc:
            error, status = str(exc), 400
        else:
            flash("Visiting hours added.", "success")
            return redirect(url_for("main.visitation_schedule"))
    return (
        render_template(
            "schedule_new.html",
            doctors=services.list_doctors(active_only=True),
            form=request.form if request.method == "POST" else {"slot_minutes": "15"},
            error=error,
        ),
        status,
    )


@bp.route("/departments", methods=["GET", "POST"])
def departments_list():
    if request.method == "POST":
        try:
            services.create_department(
                request.form.get("name"), request.form.get("description")
            )
        except ValidationError as exc:
            flash(str(exc), "error")
        else:
            flash("Department added.", "success")
        return redirect(url_for("main.departments_list"))
    return render_template(
        "departments/list.html", departments=services.list_departments()
    )


# --------------------------------------------------------------------------
# Appointments (booked from doctors' visiting slots)
# --------------------------------------------------------------------------

def _render_booking(form, error=None, status=200):
    patient_id = _int_or_none(form.get("patient_id"))
    department_id = _int_or_none(form.get("department_id"))
    doctor_id = _int_or_none(form.get("doctor_id"))
    day = _parse_day(form.get("date"))

    # Slots are only searched when the "Show available slots" button was used,
    # or when a booking attempt is being re-rendered with its slot list.
    searching = request.method == "POST" or "search" in request.args
    slots = None
    if searching:
        if day is None:
            error = error or "Please choose a date."
        elif not (doctor_id or department_id):
            error = error or "Choose a speciality or a doctor to see available slots."
        else:
            slots = services.available_slots(
                day, doctor_id=doctor_id, department_id=None if doctor_id else department_id
            )

    body = render_template(
        "appointments/form.html",
        form=form,
        patients=services.list_patients(),
        doctors=services.list_doctors(active_only=True),
        departments=services.list_departments(),
        patient_id=patient_id,
        department_id=department_id,
        doctor_id=doctor_id,
        day=day.isoformat() if day else form.get("date", date.today().isoformat()),
        slots=slots,
        error=error,
    )
    return (body, status) if status != 200 else body


@bp.route("/appointments")
def appointments_list():
    status = request.args.get("status") or None
    if status not in APPOINTMENT_STATUSES:
        status = None
    return render_template(
        "appointments/list.html",
        appointments=services.list_appointments(status=status),
        status=status,
    )


@bp.route("/appointments/new", methods=["GET", "POST"])
def appointment_new():
    if request.method == "POST":
        # The slot button carries "doctor_id|YYYY-MM-DDTHH:MM".
        doctor_part, _, when = request.form.get("slot", "").partition("|")
        try:
            services.create_appointment(
                {
                    "patient_id": request.form.get("patient_id"),
                    "doctor_id": doctor_part,
                    "scheduled_at": when,
                    "reason": request.form.get("reason", ""),
                }
            )
        except ValidationError as exc:
            return _render_booking(request.form, error=str(exc), status=400)
        flash("Appointment booked.", "success")
        return redirect(url_for("main.appointments_list"))
    return _render_booking(request.args)


@bp.route("/appointments/<int:appointment_id>/status", methods=["POST"])
def appointment_status(appointment_id):
    status = request.form.get("status", "")
    try:
        updated = services.set_appointment_status(appointment_id, status)
    except ValidationError as exc:
        flash(str(exc), "error")
    else:
        if not updated:
            abort(404)
        flash(f"Appointment marked {status}.", "success")
    return redirect(url_for("main.appointments_list"))


# --------------------------------------------------------------------------
# Billing and payments
# --------------------------------------------------------------------------

@bp.route("/billing")
def billing_list():
    status = request.args.get("status") or None
    if status not in INVOICE_STATUSES:
        status = None
    return render_template(
        "billing/list.html",
        invoices=services.list_invoices(status=status),
        summary=services.billing_summary(),
        status=status,
    )


@bp.route("/billing/invoices/new", methods=["GET", "POST"])
def invoice_new():
    if request.method == "POST":
        try:
            invoice_id = services.create_invoice(request.form)
        except ValidationError as exc:
            return (
                render_template(
                    "billing/invoice_form.html",
                    form=request.form,
                    error=str(exc),
                    **_invoice_choices(),
                ),
                400,
            )
        flash("Invoice created.", "success")
        return redirect(url_for("main.invoice_detail", invoice_id=invoice_id))
    return render_template(
        "billing/invoice_form.html", form={}, error=None, **_invoice_choices()
    )


@bp.route("/billing/invoices/<int:invoice_id>")
def invoice_detail(invoice_id):
    invoice = services.get_invoice(invoice_id)
    if invoice is None:
        abort(404)
    return render_template(
        "billing/invoice_detail.html",
        invoice=invoice,
        payments=services.list_payments(invoice_id),
    )


@bp.route("/billing/invoices/<int:invoice_id>/payments", methods=["POST"])
def invoice_pay(invoice_id):
    if services.get_invoice(invoice_id) is None:
        abort(404)
    try:
        services.record_payment(invoice_id, request.form)
    except ValidationError as exc:
        flash(str(exc), "error")
    else:
        flash("Payment recorded.", "success")
    return redirect(url_for("main.invoice_detail", invoice_id=invoice_id))


# --------------------------------------------------------------------------
# JSON API (used by integrations and API tests)
# --------------------------------------------------------------------------

@api_bp.errorhandler(ValidationError)
def _api_validation_error(exc):
    return jsonify(error=str(exc)), 400


@api_bp.get("/health")
def api_health():
    return jsonify(status="ok")


@api_bp.get("/patients")
def api_list_patients():
    search = request.args.get("q", "").strip()
    return jsonify([dict(p) for p in services.list_patients(search)])


@api_bp.post("/patients")
def api_create_patient():
    patient_id = services.create_patient(request.get_json(silent=True) or {})
    return jsonify(dict(services.get_patient(patient_id))), 201


@api_bp.get("/patients/<int:patient_id>")
def api_get_patient(patient_id):
    patient = services.get_patient(patient_id)
    if patient is None:
        return jsonify(error="Patient not found."), 404
    return jsonify(dict(patient))


@api_bp.get("/doctors")
def api_list_doctors():
    active_only = request.args.get("active") == "1"
    return jsonify([dict(d) for d in services.list_doctors(active_only=active_only)])


@api_bp.get("/doctors/<int:doctor_id>/schedule")
def api_doctor_schedule(doctor_id):
    if services.get_doctor(doctor_id) is None:
        return jsonify(error="Doctor not found."), 404
    return jsonify([dict(b) for b in services.list_schedule(doctor_id)])


@api_bp.get("/slots")
def api_slots():
    day = _parse_day(request.args.get("date"))
    if day is None:
        return jsonify(error="Please give a date as YYYY-MM-DD."), 400
    doctor_id = request.args.get("doctor_id", type=int)
    department_id = request.args.get("department_id", type=int)
    if not doctor_id and not department_id:
        return jsonify(error="Give a doctor_id or department_id."), 400
    slots = services.available_slots(
        day, doctor_id=doctor_id, department_id=None if doctor_id else department_id
    )
    return jsonify(slots)


@api_bp.post("/invoices")
def api_create_invoice():
    invoice_id = services.create_invoice(request.get_json(silent=True) or {})
    return jsonify(services.get_invoice(invoice_id)), 201


@api_bp.get("/invoices/<int:invoice_id>")
def api_get_invoice(invoice_id):
    invoice = services.get_invoice(invoice_id)
    if invoice is None:
        return jsonify(error="Invoice not found."), 404
    return jsonify(invoice)


@api_bp.post("/invoices/<int:invoice_id>/payments")
def api_record_payment(invoice_id):
    if services.get_invoice(invoice_id) is None:
        return jsonify(error="Invoice not found."), 404
    payment_id = services.record_payment(invoice_id, request.get_json(silent=True) or {})
    return jsonify(payment_id=payment_id, invoice=services.get_invoice(invoice_id)), 201
