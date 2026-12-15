"""Shared test data. Form values are strings, exactly as a browser sends them."""

from hms import services

PATIENT = {
    "full_name": "Ravi Kumar",
    "date_of_birth": "1985-04-12",
    "gender": "Male",
    "phone": "555-0101",
    "email": "ravi@example.com",
    "address": "12 Main Street",
    "blood_group": "O+",
}

DOCTOR = {
    "full_name": "Dr. Priya Sharma",
    "specialization": "Interventional cardiology",
    "phone": "555-0200",
    "email": "",
    "consultation_fee": "500",
    "active": "on",
}

# Visits every day, 09:00-13:00 in 30-minute slots.
FULL_WEEK = [
    {"weekday": day, "start_time": "09:00", "end_time": "13:00", "slot_minutes": 30, "location": "Ward A"}
    for day in range(7)
]

# A Monday (weekday 0). Far enough ahead that tests never hit the "past" rule.
FUTURE_DAY = "2031-03-10"
FUTURE = "2031-03-10T10:30"


def speciality_ids(*names):
    """Translate speciality names to ids using the seeded departments."""
    from hms.services import list_departments

    lookup = {d["name"]: d["id"] for d in list_departments()}
    return [lookup[name] for name in names]


def doctor_data(*specialities, **overrides):
    """Form-style data for a doctor practising in the named specialities."""
    return {**DOCTOR, "department_ids": speciality_ids(*specialities), **overrides}
