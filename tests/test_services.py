"""Unit tests for the business rules in hms.services."""

from datetime import date, timedelta

import pytest

from helpers import DOCTOR, FULL_WEEK, FUTURE, FUTURE_DAY, PATIENT, doctor_data, speciality_ids
from hms import services
from hms.services import ValidationError


def book(patient_id, doctor_id, when=FUTURE, reason="Checkup"):
    return services.create_appointment(
        {"patient_id": patient_id, "doctor_id": doctor_id, "scheduled_at": when, "reason": reason}
    )


def block(weekday=0, start="09:00", end="10:00", slot=20, location="Room 1"):
    return {"weekday": weekday, "start_time": start, "end_time": end, "slot_minutes": slot, "location": location}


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
    assert services.update_patient(9999, dict(PATIENT)) is False


def test_search_patients_by_name_mrn_or_phone(ctx):
    alice = services.create_patient({**PATIENT, "full_name": "Alice Zhang", "phone": "555-1111"})
    bob = services.create_patient({**PATIENT, "full_name": "Bob Stone", "phone": "555-2222"})
    assert [p["id"] for p in services.list_patients("Alice")] == [alice]
    assert [p["id"] for p in services.list_patients("555-2222")] == [bob]
    assert [p["id"] for p in services.list_patients(services.get_patient(alice)["mrn"])] == [alice]
    assert len(services.list_patients()) == 2


# -------------------------------------------------------- doctors & specialities

def test_doctor_can_have_several_specialities(ctx):
    doctor = services.create_doctor(doctor_data("Cardiology", "General Medicine"))
    assert services.get_doctor(doctor)["department_names"] == "Cardiology, General Medicine"
    assert sorted(services.doctor_department_ids(doctor)) == sorted(
        speciality_ids("Cardiology", "General Medicine")
    )


def test_doctor_must_have_at_least_one_speciality(ctx):
    with pytest.raises(ValidationError, match="at least one speciality"):
        services.create_doctor({**DOCTOR, "department_ids": []})


def test_doctor_with_unknown_speciality_rejected(ctx):
    with pytest.raises(ValidationError, match="valid specialities"):
        services.create_doctor({**DOCTOR, "department_ids": [9999]})


def test_negative_consultation_fee_rejected(ctx):
    with pytest.raises(ValidationError, match="Consultation fee must be zero or more"):
        services.create_doctor(doctor_data("Cardiology", consultation_fee="-5"))


def test_specialities_can_be_reassigned(ctx):
    doctor = services.create_doctor(doctor_data("Cardiology"))
    services.update_doctor(doctor, doctor_data("Neurology", "ENT"))
    assert sorted(services.doctor_department_ids(doctor)) == sorted(speciality_ids("Neurology", "ENT"))
    assert services.list_doctors(department_id=speciality_ids("Cardiology")[0]) == []


def test_filter_doctors_includes_every_speciality(ctx):
    both = services.create_doctor(doctor_data("Cardiology", "General Medicine"))
    services.create_doctor(doctor_data("Neurology"))
    ids = [d["id"] for d in services.list_doctors(department_id=speciality_ids("General Medicine")[0])]
    assert ids == [both]


def test_update_doctor_can_deactivate(ctx, doctor_id):
    assert services.update_doctor(doctor_id, doctor_data("Cardiology", active=""))
    assert services.get_doctor(doctor_id)["active"] == 0
    assert services.list_doctors(active_only=True) == []


# ------------------------------------------------------------ visiting schedule

def test_add_and_list_visiting_blocks_in_order(ctx, doctor_id):
    services.add_schedule_block(doctor_id, block(weekday=2, start="14:00", end="15:00"))
    rows = services.list_schedule(doctor_id)
    # FULL_WEEK already holds 7 blocks; the new one sorts after Wednesday's morning block.
    wednesday = [(r["start_time"], r["end_time"]) for r in rows if r["weekday"] == 2]
    assert wednesday == [("09:00", "13:00"), ("14:00", "15:00")]


def test_schedule_validation(ctx, doctor_id):
    cases = [
        (block(weekday=7), "valid weekday"),
        (block(start="25:00"), "Start time must be a time"),
        (block(start="10:00", end="09:00"), "End time must be after the start time"),
        (block(slot=2), "between 5 and 240"),
        (block(start="09:00", end="09:10", slot=30), "shorter than one appointment slot"),
    ]
    for data, message in cases:
        with pytest.raises(ValidationError, match=message):
            services.add_schedule_block(doctor_id, data)


def test_overlapping_visiting_block_rejected(ctx, doctor_id):
    # FULL_WEEK already covers Monday 09:00-13:00.
    with pytest.raises(ValidationError, match="overlaps"):
        services.add_schedule_block(doctor_id, block(weekday=0, start="12:00", end="14:00"))


def test_delete_only_removes_blocks_of_that_doctor(ctx, doctor_id):
    other = services.create_doctor(doctor_data("Neurology"))
    block_id = services.add_schedule_block(other, block())
    assert services.delete_schedule_block(doctor_id, block_id) is False
    assert services.delete_schedule_block(other, block_id) is True


def test_weekly_schedule_filters_by_speciality(ctx, doctor_id):
    services.create_doctor(doctor_data("Neurology"))
    cardio = services.weekly_schedule(department_id=speciality_ids("Cardiology")[0])
    assert {row["doctor_id"] for row in cardio} == {doctor_id}
    assert len(services.weekly_schedule()) == len(FULL_WEEK)


# ------------------------------------------------------------- slot generation

def test_available_slots_follow_block_and_slot_length(ctx):
    doctor = services.create_doctor(doctor_data("Cardiology"))
    services.add_schedule_block(doctor, block(weekday=0, start="09:00", end="10:00", slot=20))
    times = [s["time"] for s in services.available_slots(date(2031, 3, 10), doctor_id=doctor)]
    assert times == ["09:00", "09:20", "09:40"]


def test_available_slots_exclude_booked_times(ctx, patient_id, doctor_id):
    book(patient_id, doctor_id, when=FUTURE)  # 10:30 on Monday
    times = [s["time"] for s in services.available_slots(date(2031, 3, 10), doctor_id=doctor_id)]
    assert "10:30" not in times
    assert "10:00" in times and "11:00" in times


def test_available_slots_empty_on_a_day_without_visits(ctx, doctor_id):
    no_visits = services.create_doctor(doctor_data("Cardiology"))
    services.add_schedule_block(no_visits, block(weekday=4))  # Friday only
    assert services.available_slots(date(2031, 3, 10), doctor_id=no_visits) == []


def test_available_slots_exclude_past_times(ctx, doctor_id):
    assert services.available_slots(date(2020, 1, 6), doctor_id=doctor_id) == []


def test_available_slots_for_speciality_merge_doctors_by_time(ctx):
    first = services.create_doctor(doctor_data("Pediatrics", full_name="Dr. A"))
    second = services.create_doctor(doctor_data("Pediatrics", full_name="Dr. B"))
    services.add_schedule_block(first, block(weekday=0, start="09:00", end="10:00", slot=30))
    services.add_schedule_block(second, block(weekday=0, start="09:30", end="10:30", slot=30))
    slots = services.available_slots(
        date(2031, 3, 10), department_id=speciality_ids("Pediatrics")[0]
    )
    assert [(s["time"], s["doctor_name"]) for s in slots] == [
        ("09:00", "Dr. A"),
        ("09:30", "Dr. A"),
        ("09:30", "Dr. B"),
        ("10:00", "Dr. B"),
    ]


def test_inactive_doctors_have_no_slots(ctx, doctor_id):
    services.update_doctor(doctor_id, doctor_data("Cardiology", active=""))
    assert services.available_slots(date(2031, 3, 10), doctor_id=doctor_id) == []


# ---------------------------------------------------------------- appointments

def test_book_visiting_slot(ctx, patient_id, doctor_id):
    appointment_id = book(patient_id, doctor_id)
    appointment = services.get_appointment(appointment_id)
    assert appointment["status"] == "scheduled"
    assert appointment["patient_name"] == PATIENT["full_name"]
    assert appointment["department_names"] == "Cardiology"


def test_booking_outside_visiting_hours_rejected(ctx, patient_id, doctor_id):
    with pytest.raises(ValidationError, match="does not have a visiting slot"):
        book(patient_id, doctor_id, when="2031-03-10T08:00")


def test_booking_off_slot_boundary_rejected(ctx, patient_id, doctor_id):
    # Slots are 30 minutes from 09:00, so 10:15 is not a slot start.
    with pytest.raises(ValidationError, match="does not have a visiting slot"):
        book(patient_id, doctor_id, when="2031-03-10T10:15")


def test_booking_on_a_day_doctor_does_not_visit_rejected(ctx, patient_id):
    doctor = services.create_doctor(doctor_data("Cardiology"))
    services.add_schedule_block(doctor, block(weekday=4))  # Friday only
    with pytest.raises(ValidationError, match="does not have a visiting slot"):
        book(patient_id, doctor, when=FUTURE)  # Monday


def test_double_booking_rejected(ctx, patient_id, doctor_id):
    other = services.create_patient({**PATIENT, "full_name": "Second Patient"})
    book(patient_id, doctor_id)
    with pytest.raises(ValidationError, match="just been booked"):
        book(other, doctor_id)


def test_booked_slot_disappears_from_available_slots(ctx, patient_id, doctor_id):
    book(patient_id, doctor_id)
    slots = services.available_slots(date(2031, 3, 10), doctor_id=doctor_id)
    assert FUTURE not in [s["scheduled_at"] for s in slots]


def test_past_appointment_rejected(ctx, patient_id, doctor_id):
    with pytest.raises(ValidationError, match="in the future"):
        book(patient_id, doctor_id, when="2020-01-06T09:00")


def test_invalid_datetime_rejected(ctx, patient_id, doctor_id):
    with pytest.raises(ValidationError, match="valid date and time"):
        book(patient_id, doctor_id, when="tomorrow-ish")


def test_inactive_doctor_cannot_be_booked(ctx, patient_id, doctor_id):
    services.update_doctor(doctor_id, doctor_data("Cardiology", active=""))
    with pytest.raises(ValidationError, match="active doctor"):
        book(patient_id, doctor_id)


def test_appointment_status_lifecycle(ctx, patient_id, doctor_id):
    appointment_id = book(patient_id, doctor_id)
    assert services.set_appointment_status(appointment_id, "completed")
    assert services.list_appointments(status="completed")[0]["id"] == appointment_id
    assert services.list_appointments(status="scheduled") == []
    with pytest.raises(ValidationError, match="Invalid appointment status"):
        services.set_appointment_status(appointment_id, "lost")
    assert services.set_appointment_status(9999, "cancelled") is False


# ----------------------------------------------------------- billing / payments

def test_invoice_uses_doctor_fee_for_appointment(ctx, patient_id, doctor_id):
    appointment_id = book(patient_id, doctor_id)
    invoice_id = services.create_invoice(
        {"patient_id": patient_id, "appointment_id": appointment_id, "description": "Consultation"}
    )
    invoice = services.get_invoice(invoice_id)
    assert invoice["amount"] == 500
    assert invoice["invoice_no"] == f"INV-{invoice_id:06d}"
    assert invoice["status"] == "unpaid"


def test_invoice_appointment_must_belong_to_patient(ctx, patient_id, doctor_id):
    appointment_id = book(patient_id, doctor_id)
    other = services.create_patient({**PATIENT, "full_name": "Someone Else"})
    with pytest.raises(ValidationError, match="does not belong to this patient"):
        services.create_invoice(
            {"patient_id": other, "appointment_id": appointment_id, "description": "x", "amount": "10"}
        )


def test_invoice_amount_required_without_appointment(ctx, patient_id):
    with pytest.raises(ValidationError, match="Amount is required"):
        services.create_invoice({"patient_id": patient_id, "description": "Lab"})


def test_partial_then_full_payment(ctx, patient_id):
    invoice_id = services.create_invoice({"patient_id": patient_id, "description": "Lab", "amount": "200"})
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

    assert services.billing_summary() == {"billed": 300.0, "collected": 50.0, "outstanding": 250.0}
    assert [i["description"] for i in services.list_invoices(status="unpaid")] == ["b"]
    assert [i["description"] for i in services.list_invoices(status="partially_paid")] == ["a"]


def test_dashboard_stats(ctx, patient_id, doctor_id):
    book(patient_id, doctor_id)
    stats = services.dashboard_stats()
    assert stats["patients"] == 1
    assert stats["active_doctors"] == 1
    assert stats["appointments_scheduled"] == 1
    assert stats["appointments_today"] == 0
