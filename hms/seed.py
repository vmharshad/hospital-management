"""Optional demo data, loaded with `python run.py --demo`."""

from datetime import datetime, timedelta

from . import services

DEMO_DOCTORS = [
    ("Dr. Priya Sharma", "Cardiology", "Interventional cardiology", 800),
    ("Dr. Arjun Mehta", "Orthopedics", "Joint replacement", 700),
    ("Dr. Leela Iyer", "Pediatrics", "Neonatology", 500),
    ("Dr. Rahul Verma", "Neurology", "Stroke medicine", 900),
    ("Dr. Neha Kapoor", "Gynecology & Obstetrics", "Maternal care", 600),
    ("Dr. Sanjay Gupta", "General Medicine", "Internal medicine", 400),
]

DEMO_PATIENTS = [
    {
        "full_name": "Ravi Kumar",
        "date_of_birth": "1985-04-12",
        "gender": "Male",
        "phone": "555-0101",
        "email": "ravi.kumar@example.com",
        "address": "12 Main Street",
        "blood_group": "O+",
    },
    {
        "full_name": "Meera Nair",
        "date_of_birth": "1993-09-30",
        "gender": "Female",
        "phone": "555-0102",
        "email": "meera.nair@example.com",
        "address": "4 Lake View",
        "blood_group": "A-",
    },
    {
        "full_name": "Oliver Smith",
        "date_of_birth": "2016-01-08",
        "gender": "Male",
        "phone": "555-0103",
        "email": "",
        "address": "7 Park Lane",
        "blood_group": "B+",
    },
]


def seed_demo():
    """Add demo data. Does nothing if any patient already exists."""
    if services.list_patients():
        return False

    department_ids = {d["name"]: d["id"] for d in services.list_departments()}
    doctor_ids = [
        services.create_doctor(
            {
                "full_name": name,
                "department_id": department_ids[department],
                "specialization": specialization,
                "phone": "555-0200",
                "consultation_fee": fee,
                "active": "on",
            }
        )
        for name, department, specialization, fee in DEMO_DOCTORS
    ]
    patient_ids = [services.create_patient(p) for p in DEMO_PATIENTS]

    slot = (datetime.now() + timedelta(days=1)).replace(
        hour=10, minute=0, second=0, microsecond=0
    )
    appointment_id = services.create_appointment(
        {
            "patient_id": patient_ids[0],
            "doctor_id": doctor_ids[0],
            "scheduled_at": slot.isoformat(timespec="minutes"),
            "reason": "Chest discomfort on exertion",
        }
    )
    invoice_id = services.create_invoice(
        {
            "patient_id": patient_ids[0],
            "appointment_id": appointment_id,
            "description": "Cardiology consultation",
        }
    )
    services.record_payment(
        invoice_id, {"amount": "300", "method": "Card", "reference": "DEMO-0001"}
    )
    services.create_invoice(
        {"patient_id": patient_ids[1], "description": "Lab panel", "amount": "1250"}
    )
    return True
