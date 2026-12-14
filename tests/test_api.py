"""Tests for the JSON API under /api."""

from helpers import DOCTOR, PATIENT, department_id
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
    assert body["full_name"] == PATIENT["full_name"]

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
    response = client.get("/api/patients/404")
    assert response.status_code == 404
    assert "error" in response.get_json()


def test_list_only_active_doctors(app, client):
    with app.app_context():
        dept = department_id("Cardiology")
        services.create_doctor({**DOCTOR, "department_id": dept})
        services.create_doctor({**DOCTOR, "full_name": "Dr. Retired", "department_id": dept, "active": ""})

    everyone = client.get("/api/doctors").get_json()
    active = client.get("/api/doctors?active=1").get_json()
    assert len(everyone) == 2
    assert [d["full_name"] for d in active] == ["Dr. Priya Sharma"]


def test_invoice_and_payment_lifecycle(client):
    patient_id = client.post("/api/patients", json=PATIENT).get_json()["id"]
    created = client.post(
        "/api/invoices",
        json={"patient_id": patient_id, "description": "MRI", "amount": 300},
    )
    assert created.status_code == 201
    invoice_id = created.get_json()["id"]

    payment = client.post(
        f"/api/invoices/{invoice_id}/payments",
        json={"amount": 100, "method": "Insurance", "reference": "CLM-1"},
    )
    assert payment.status_code == 201
    body = payment.get_json()
    assert body["invoice"]["balance"] == 200
    assert body["invoice"]["status"] == "partially_paid"

    too_much = client.post(
        f"/api/invoices/{invoice_id}/payments",
        json={"amount": 999, "method": "Cash"},
    )
    assert too_much.status_code == 400

    client.post(f"/api/invoices/{invoice_id}/payments", json={"amount": 200, "method": "Cash"})
    final = client.get(f"/api/invoices/{invoice_id}").get_json()
    assert final["status"] == "paid"
    assert final["balance"] == 0


def test_invoice_and_payment_on_missing_invoice(client):
    assert client.get("/api/invoices/77").status_code == 404
    assert client.post("/api/invoices/77/payments", json={"amount": 1, "method": "Cash"}).status_code == 404
