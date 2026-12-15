"""Tests for the JSON API under /api."""

from helpers import FULL_WEEK, DOCTOR, PATIENT, speciality_ids
from hms import services


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_create_and_fetch_patient(client):
    created = client.post("/api/patients", json=PATIENT)
    assert created.status_code == 201
    body = created.get_json()
    assert body["mrn"].startswith("MRN-")

    fetched = client.get(f"/api/patients/{body['id']}")
    assert fetched.status_code == 200
    assert fetched.get_json()["mrn"] == body["mrn"]

    listed = client.get("/api/patients?q=Ravi").get_json()
    assert [p["id"] for p in listed] == [body["id"]]


def test_invalid_patient_json_returns_400(client):
    response = client.post("/api/patients", json={"gender": "Male"})
    assert response.status_code == 400
    assert response.get_json() == {"error": "Full name is required."}


def test_missing_patient_returns_404(client):
    assert client.get("/api/patients/404").status_code == 404


def _seed_cardiologist(app):
    with app.app_context():
        cardio = speciality_ids("Cardiology")[0]
        active = services.create_doctor(
            {**DOCTOR, "department_ids": [cardio, speciality_ids("General Medicine")[0]]}
        )
        for block in FULL_WEEK:
            services.add_schedule_block(active, block)
        services.create_doctor(
            {**DOCTOR, "full_name": "Dr. Retired", "department_ids": [cardio], "active": ""}
        )
        return active


def test_list_only_active_doctors_with_specialities(app, client):
    _seed_cardiologist(app)
    everyone = client.get("/api/doctors").get_json()
    active = client.get("/api/doctors?active=1").get_json()
    assert len(everyone) == 2
    assert [d["full_name"] for d in active] == ["Dr. Priya Sharma"]
    assert active[0]["department_names"] == "Cardiology, General Medicine"


def test_doctor_schedule_endpoint(app, client):
    doctor = _seed_cardiologist(app)
    blocks = client.get(f"/api/doctors/{doctor}/schedule").get_json()
    assert len(blocks) == 7
    assert blocks[0]["start_time"] == "09:00"
    assert client.get("/api/doctors/999/schedule").status_code == 404


def test_slots_endpoint_by_doctor_and_by_speciality(app, client):
    doctor = _seed_cardiologist(app)
    by_doctor = client.get(f"/api/slots?date=2031-03-10&doctor_id={doctor}").get_json()
    assert by_doctor[0]["time"] == "09:00"
    assert len(by_doctor) == 8  # 09:00 to 13:00 in 30-minute slots

    with app.app_context():
        cardio = speciality_ids("Cardiology")[0]
    by_speciality = client.get(f"/api/slots?date=2031-03-10&department_id={cardio}").get_json()
    assert len(by_speciality) == 8
    assert {s["doctor_name"] for s in by_speciality} == {"Dr. Priya Sharma"}


def test_slots_endpoint_validates_input(client):
    assert client.get("/api/slots?date=bad&doctor_id=1").status_code == 400
    assert client.get("/api/slots?date=2031-03-10").status_code == 400


def test_invoice_and_payment_lifecycle(client):
    patient_id = client.post("/api/patients", json=PATIENT).get_json()["id"]
    created = client.post(
        "/api/invoices", json={"patient_id": patient_id, "description": "MRI", "amount": 300}
    )
    assert created.status_code == 201
    invoice_id = created.get_json()["id"]

    payment = client.post(
        f"/api/invoices/{invoice_id}/payments",
        json={"amount": 100, "method": "Insurance", "reference": "CLM-1"},
    )
    assert payment.status_code == 201
    assert payment.get_json()["invoice"]["balance"] == 200
    assert payment.get_json()["invoice"]["status"] == "partially_paid"

    too_much = client.post(f"/api/invoices/{invoice_id}/payments", json={"amount": 999, "method": "Cash"})
    assert too_much.status_code == 400

    client.post(f"/api/invoices/{invoice_id}/payments", json={"amount": 200, "method": "Cash"})
    final = client.get(f"/api/invoices/{invoice_id}").get_json()
    assert final["status"] == "paid"
    assert final["balance"] == 0


def test_invoice_on_missing_record_is_404(client):
    assert client.get("/api/invoices/77").status_code == 404
    assert client.post("/api/invoices/77/payments", json={"amount": 1, "method": "Cash"}).status_code == 404
