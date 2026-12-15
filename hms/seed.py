"""Optional demo data, loaded with `python run.py --demo`."""

from datetime import datetime, timedelta

from . import services

# (name, specialities, title, fee, visiting blocks as (weekday, start, end, slot, location))
# weekday: 0 = Monday ... 6 = Sunday. Doctors are consultants who visit on set days.
DEMO_DOCTORS = [
    (
        "Dr. Priya Sharma",
        ["Cardiology", "General Medicine"],
        "Interventional cardiology",
        800,
        [(0, "09:00", "13:00", 20, "Cardiac OPD, Room 2"), (2, "09:00", "12:00", 20, "Cardiac OPD, Room 2")],
    ),
    (
        "Dr. Arjun Mehta",
        ["Orthopedics"],
        "Joint replacement",
        700,
        [(1, "14:00", "18:00", 30, "Ortho Clinic"), (4, "10:00", "13:00", 30, "Ortho Clinic")],
    ),
    (
        "Dr. Leela Iyer",
        ["Pediatrics"],
        "Neonatology",
        500,
        [(0, "10:00", "14:00", 15, "Child OPD"), (3, "10:00", "14:00", 15, "Child OPD")],
    ),
    (
        "Dr. Rahul Verma",
        ["Neurology", "Emergency Medicine"],
        "Stroke medicine",
        900,
        [(3, "09:00", "12:00", 30, "Neuro Wing, Room 1"), (4, "14:00", "17:00", 30, "Neuro Wing, Room 1")],
    ),
    (
        "Dr. Neha Kapoor",
        ["Gynecology & Obstetrics"],
        "Maternal care",
        600,
        [(1, "09:00", "12:00", 20, "Women's Clinic"), (5, "09:00", "11:00", 20, "Women's Clinic")],
    ),
    (
        "Dr. Sanjay Gupta",
        ["General Medicine"],
        "Internal medicine",
        400,
        [(0, "15:00", "18:00", 15, "Main OPD"), (1, "15:00", "18:00", 15, "Main OPD"), (2, "15:00", "18:00", 15, "Main OPD")],
    ),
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
    doctor_ids = []
    for name, specialities, title, fee, blocks in DEMO_DOCTORS:
        doctor_id = services.create_doctor(
            {
                "full_name": name,
                "department_ids": [department_ids[s] for s in specialities],
                "specialization": title,
                "phone": "555-0200",
                "consultation_fee": fee,
                "active": "on",
            }
        )
        for weekday, start, end, slot, location in blocks:
            services.add_schedule_block(
                doctor_id,
                {"weekday": weekday, "start_time": start, "end_time": end,
                 "slot_minutes": slot, "location": location},
            )
        doctor_ids.append(doctor_id)
    patient_ids = [services.create_patient(p) for p in DEMO_PATIENTS]

    # Book the first free slot Dr. Sharma has from tomorrow onwards, taken from her schedule.
    day = datetime.now().date() + timedelta(days=1)
    while True:
        candidates = services.available_slots(day, doctor_id=doctor_ids[0])
        if candidates:
            slot = candidates[0]["scheduled_at"]
            break
        day += timedelta(days=1)
    appointment_id = services.create_appointment(
        {
            "patient_id": patient_ids[0],
            "doctor_id": doctor_ids[0],
            "scheduled_at": slot,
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
