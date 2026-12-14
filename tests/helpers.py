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

# Far enough in the future that tests never hit the "must be in the future" rule.
FUTURE = "2031-03-10T10:30"


def department_id(name):
    return next(d["id"] for d in services.list_departments() if d["name"] == name)
