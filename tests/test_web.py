"""HTTP tests for the server-rendered pages (Flask test client, no browser)."""

import pytest

from helpers import DOCTOR, FULL_WEEK, FUTURE, FUTURE_DAY, PATIENT
from hms import services

PAGES = [
    "/",
    "/patients",
    "/patients/new",
    "/doctors",
    "/doctors/new",
    "/schedule",
    "/departments",
    "/appointments",
    "/appointments/new",
    "/billing",
    "/billing/invoices/new",
]


@pytest.fixture
def dept(app):
    """Speciality name -> id, looked up inside an application context."""
    with app.app_context():
        return {d["name"]: d["id"] for d in services.list_departments()}


@pytest.fixture
def doctor_on_web(client, dept):
    """Create a cardiologist through the form, then give her the full-week schedule."""
    response = client.post(
        "/doctors/new",
        data={**DOCTOR, "department_ids": [str(dept['Cardiology'])]},
        follow_redirects=True,
    )
    assert b"Doctor added." in response.data
    for block in FULL_WEEK:
        client.post(
            "/doctors/1/schedule",
            data={**block, "slot_minutes": str(block["slot_minutes"])},
        )
    return 1


@pytest.mark.parametrize("url", PAGES)
def test_pages_render(client, url):
    assert client.get(url).status_code == 200


def test_register_patient_redirects_to_detail(client):
    response = client.post("/patients/new", data=PATIENT, follow_redirects=True)
    assert b"Patient registered." in response.data
    assert b"MRN-000001" in response.data


def test_invalid_patient_form_shows_error_and_keeps_values(client):
    response = client.post("/patients/new", data={**PATIENT, "full_name": ""})
    assert response.status_code == 400
    assert b"Full name is required." in response.data
    assert b'value="555-0101"' in response.data


def test_patient_search(client):
    client.post("/patients/new", data=PATIENT)
    client.post("/patients/new", data={**PATIENT, "full_name": "Other Person", "phone": "555-3333"})
    response = client.get("/patients?q=Ravi")
    assert b"Ravi Kumar" in response.data
    assert b"Other Person" not in response.data


def test_unknown_records_are_404(client):
    assert client.get("/patients/999").status_code == 404
    assert client.get("/doctors/999/edit").status_code == 404
    assert client.get("/doctors/999/schedule").status_code == 404
    assert client.get("/billing/invoices/999").status_code == 404


def test_add_doctor_with_several_specialities(client, dept):
    response = client.post(
        "/doctors/new",
        data={
            **DOCTOR,
            "full_name": "Dr. Dual Role",
            "department_ids": [str(dept['Cardiology']), str(dept['ENT'])],
        },
        follow_redirects=True,
    )
    assert b"Doctor added." in response.data
    assert b"Cardiology, ENT" in response.data


def test_doctor_form_requires_a_speciality(client):
    response = client.post("/doctors/new", data={**DOCTOR})
    assert response.status_code == 400
    assert b"Select at least one speciality." in response.data


def test_edit_doctor_specialities(client, doctor_on_web, dept):
    response = client.post(
        "/doctors/1/edit",
        data={**DOCTOR, "department_ids": [str(dept['Neurology'])]},
        follow_redirects=True,
    )
    assert b"Doctor details updated." in response.data
    assert b"Neurology" in response.data


def test_schedule_page_adds_and_removes_blocks(client, doctor_on_web):
    response = client.post(
        "/doctors/1/schedule",
        data={"weekday": "2", "start_time": "17:00", "end_time": "18:00", "slot_minutes": "20", "location": "Evening OPD"},
        follow_redirects=True,
    )
    assert b"Visiting hours added." in response.data
    assert b"Evening OPD" in response.data

    overlap = client.post(
        "/doctors/1/schedule",
        data={"weekday": "2", "start_time": "17:30", "end_time": "18:30", "slot_minutes": "20"},
    )
    assert overlap.status_code == 400
    assert b"overlaps" in overlap.data

    with client.application.app_context():
        block_id = next(b["id"] for b in services.list_schedule(1) if b["start_time"] == "17:00")
    removed = client.post(f"/doctors/1/schedule/{block_id}/delete", follow_redirects=True)
    assert b"Visiting hours removed." in removed.data
    assert b"Evening OPD" not in removed.data


def test_visitation_schedule_lists_doctors_by_day(client, doctor_on_web, dept):
    client.post(
        "/doctors/1/schedule",
        data={"weekday": "6", "start_time": "08:00", "end_time": "09:00", "slot_minutes": "15", "location": "Sunday Clinic"},
    )
    page = client.get("/schedule").data
    assert b"Sunday Clinic" in page
    assert b"Dr. Priya Sharma" in page

    filtered = client.get(f"/schedule?department_id={dept['Neurology']}").data
    assert b"Dr. Priya Sharma" not in filtered


def test_slot_search_shows_doctor_slots(client, doctor_on_web, dept):
    page = client.get(
        f"/appointments/new?search=1&patient_id=&department_id={dept['Cardiology']}&doctor_id=&date={FUTURE_DAY}"
    )
    assert page.status_code == 200
    assert b'value="1|2031-03-10T09:00"' in page.data
    assert b"Available slots on 2031-03-10" in page.data


def test_slot_search_needs_a_speciality_or_doctor(client):
    page = client.get("/appointments/new?search=1&date=2031-03-10")
    assert b"Choose a speciality or a doctor" in page.data


def test_book_a_slot_then_see_it_taken(client, doctor_on_web):
    client.post("/patients/new", data=PATIENT)
    booked = client.post(
        "/appointments/new",
        data={"patient_id": "1", "doctor_id": "", "department_id": "", "date": FUTURE_DAY,
              "reason": "Chest pain", "slot": f"1|{FUTURE}"},
        follow_redirects=True,
    )
    assert b"Appointment booked." in booked.data

    again = client.get(f"/appointments/new?search=1&patient_id=1&doctor_id=1&date={FUTURE_DAY}")
    assert b'value="1|2031-03-10T10:30"' not in again.data


def test_double_booking_via_stale_slot_is_refused(client, doctor_on_web):
    client.post("/patients/new", data=PATIENT)
    client.post("/patients/new", data={**PATIENT, "full_name": "Second"})
    slot = {"doctor_id": "", "department_id": "", "date": FUTURE_DAY, "reason": "", "slot": f"1|{FUTURE}"}
    client.post("/appointments/new", data={"patient_id": "1", **slot})
    clash = client.post("/appointments/new", data={"patient_id": "2", **slot})
    assert clash.status_code == 400
    assert b"just been booked" in clash.data


def test_booking_without_patient_is_refused(client, doctor_on_web):
    response = client.post(
        "/appointments/new",
        data={"patient_id": "", "date": FUTURE_DAY, "slot": f"1|{FUTURE}", "reason": ""},
    )
    assert response.status_code == 400
    assert b"Patient is required." in response.data


def test_cancel_appointment_via_status_form(client, doctor_on_web):
    client.post("/patients/new", data=PATIENT)
    client.post("/appointments/new", data={"patient_id": "1", "slot": f"1|{FUTURE}", "date": FUTURE_DAY})
    response = client.post("/appointments/1/status", data={"status": "cancelled"}, follow_redirects=True)
    assert b"Appointment marked cancelled." in response.data


def test_invoice_payment_flow_over_http(client):
    client.post("/patients/new", data=PATIENT)
    response = client.post(
        "/billing/invoices/new",
        data={"patient_id": "1", "description": "Lab panel", "amount": "120"},
        follow_redirects=True,
    )
    assert b"INV-000001" in response.data

    response = client.post(
        "/billing/invoices/1/payments", data={"amount": "500", "method": "Cash"}, follow_redirects=True
    )
    assert b"Payment exceeds the outstanding balance" in response.data

    response = client.post(
        "/billing/invoices/1/payments",
        data={"amount": "120", "method": "Cash", "reference": "R-1"},
        follow_redirects=True,
    )
    assert b"Payment recorded." in response.data


def test_schedule_overview_links_to_create_form(client):
    page = client.get("/schedule").data
    assert b"Add visiting hours" in page
    assert b'href="/schedule/new"' in page


def test_create_visiting_hours_from_overview(client, doctor_on_web):
    form = client.get("/schedule/new")
    assert form.status_code == 200
    assert b"Dr. Priya Sharma" in form.data

    created = client.post(
        "/schedule/new",
        data={"doctor_id": "1", "weekday": "4", "start_time": "16:00", "end_time": "17:00",
              "slot_minutes": "30", "location": "Friday Clinic"},
        follow_redirects=True,
    )
    assert b"Visiting hours added." in created.data
    assert b"Friday Clinic" in created.data


def test_create_visiting_hours_requires_doctor(client):
    response = client.post(
        "/schedule/new",
        data={"doctor_id": "", "weekday": "0", "start_time": "09:00", "end_time": "10:00", "slot_minutes": "30"},
    )
    assert response.status_code == 400
    assert b"Please choose a doctor." in response.data


def test_doctor_schedules_and_patient_booking_are_separate(client):
    schedules = client.get("/schedule").data
    assert b"Doctor schedules" in schedules
    assert b"Book appointment" not in schedules  # patient booking lives on its own page

    booking = client.get("/appointments/new").data
    assert b"Book patient appointment" in booking
    assert b"/schedule/new" not in booking  # doctors' hours are not edited from the booking page
