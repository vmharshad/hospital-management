"""HTTP tests for the server-rendered pages (Flask test client, no browser)."""

import pytest

from helpers import DOCTOR, FUTURE, PATIENT
from hms import services


PAGES = [
    "/",
    "/patients",
    "/patients/new",
    "/doctors",
    "/doctors/new",
    "/departments",
    "/appointments",
    "/appointments/new",
    "/billing",
    "/billing/invoices/new",
]


@pytest.fixture
def dept_ids(app):
    with app.app_context():
        return {d["name"]: d["id"] for d in services.list_departments()}


@pytest.mark.parametrize("url", PAGES)
def test_pages_render(client, url):
    response = client.get(url)
    assert response.status_code == 200


def test_register_patient_redirects_to_detail(client):
    response = client.post("/patients/new", data=PATIENT, follow_redirects=True)
    assert response.status_code == 200
    assert b"Patient registered." in response.data
    assert b"Ravi Kumar" in response.data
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


def test_edit_patient(client):
    client.post("/patients/new", data=PATIENT)
    response = client.post(
        "/patients/1/edit", data={**PATIENT, "phone": "555-4444"}, follow_redirects=True
    )
    assert b"Patient details updated." in response.data
    assert b"555-4444" in response.data


def test_unknown_patient_is_404(client):
    assert client.get("/patients/999").status_code == 404
    assert client.get("/billing/invoices/999").status_code == 404


def test_add_doctor_and_filter_by_department(client, dept_ids):
    response = client.post(
        "/doctors/new",
        data={
            **DOCTOR,
            "department_id": str(dept_ids["Neurology"]),
            "full_name": "Dr. Neuro Test",
        },
        follow_redirects=True,
    )
    assert b"Doctor added." in response.data
    filtered = client.get(f"/doctors?department_id={dept_ids['Neurology']}")
    assert b"Dr. Neuro Test" in filtered.data
    empty = client.get(f"/doctors?department_id={dept_ids['ENT']}")
    assert b"Dr. Neuro Test" not in empty.data


def test_add_department(client):
    response = client.post(
        "/departments", data={"name": "Radiology", "description": "Imaging"}, follow_redirects=True
    )
    assert b"Department added." in response.data
    duplicate = client.post("/departments", data={"name": "Radiology"}, follow_redirects=True)
    assert b"already exists" in duplicate.data


def test_book_appointment_and_double_booking_error(client, dept_ids):
    client.post("/patients/new", data=PATIENT)
    client.post("/doctors/new", data={**DOCTOR, "department_id": str(dept_ids["Cardiology"])})
    booking = {"patient_id": "1", "doctor_id": "1", "scheduled_at": FUTURE, "reason": "Checkup"}

    response = client.post("/appointments/new", data=booking, follow_redirects=True)
    assert b"Appointment booked." in response.data

    client.post("/patients/new", data={**PATIENT, "full_name": "Second"})
    clash = client.post("/appointments/new", data={**booking, "patient_id": "2"})
    assert clash.status_code == 400
    assert b"already has an appointment" in clash.data


def test_cancel_appointment_via_status_form(client, dept_ids):
    client.post("/patients/new", data=PATIENT)
    client.post("/doctors/new", data={**DOCTOR, "department_id": str(dept_ids["Cardiology"])})
    client.post(
        "/appointments/new",
        data={"patient_id": "1", "doctor_id": "1", "scheduled_at": FUTURE, "reason": ""},
    )
    response = client.post(
        "/appointments/1/status", data={"status": "cancelled"}, follow_redirects=True
    )
    assert b"Appointment marked cancelled." in response.data


def test_invoice_payment_flow_over_http(client):
    client.post("/patients/new", data=PATIENT)
    response = client.post(
        "/billing/invoices/new",
        data={"patient_id": "1", "description": "Lab panel", "amount": "120"},
        follow_redirects=True,
    )
    assert b"INV-000001" in response.data
    assert b"Unpaid" in response.data

    response = client.post(
        "/billing/invoices/1/payments",
        data={"amount": "500", "method": "Cash"},
        follow_redirects=True,
    )
    assert b"Payment exceeds the outstanding balance" in response.data

    response = client.post(
        "/billing/invoices/1/payments",
        data={"amount": "120", "method": "Cash", "reference": "R-1"},
        follow_redirects=True,
    )
    assert b"Payment recorded." in response.data
    assert b"Paid" in response.data
