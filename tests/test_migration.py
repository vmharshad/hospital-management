"""An existing database from the single-speciality version must upgrade cleanly."""

import sqlite3

from hms import create_app, services

OLD_SCHEMA = """
CREATE TABLE departments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT ''
);
INSERT INTO departments (name, description) VALUES ('Cardiology', 'Heart'), ('ENT', 'Ears');
CREATE TABLE doctors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    department_id INTEGER NOT NULL REFERENCES departments(id),
    specialization TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    consultation_fee REAL NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1
);
INSERT INTO doctors (full_name, department_id, specialization, consultation_fee, active)
    VALUES ('Dr. Old Cardio', 1, 'Heart', 700, 1), ('Dr. Old Ent', 2, 'Ears', 300, 0);
CREATE TABLE patients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mrn TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    date_of_birth TEXT NOT NULL,
    gender TEXT NOT NULL,
    phone TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '',
    blood_group TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE appointments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patients(id),
    doctor_id INTEGER NOT NULL REFERENCES doctors(id),
    scheduled_at TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'scheduled'
);
INSERT INTO patients (mrn, full_name, date_of_birth, gender, created_at)
    VALUES ('MRN-000001', 'Old Patient', '1970-01-01', 'Female', '2025-01-01T00:00:00');
INSERT INTO appointments (patient_id, doctor_id, scheduled_at, reason)
    VALUES (1, 1, '2031-03-10T10:00', 'Old booking');
"""


def test_old_database_is_migrated_without_losing_data(tmp_path):
    db_file = tmp_path / "old.db"
    raw = sqlite3.connect(db_file)
    raw.executescript(OLD_SCHEMA)
    raw.commit()
    raw.close()

    app = create_app({"DATABASE": str(db_file)})
    with app.app_context():
        doctors = {d["full_name"]: d for d in services.list_doctors()}
        assert set(doctors) == {"Dr. Old Cardio", "Dr. Old Ent"}
        assert doctors["Dr. Old Cardio"]["department_names"] == "Cardiology"
        assert doctors["Dr. Old Ent"]["active"] == 0
        assert doctors["Dr. Old Ent"]["department_names"] == "ENT"

        # The old booking survives and still shows its speciality.
        appointment = services.list_appointments(patient_id=1)[0]
        assert appointment["reason"] == "Old booking"
        assert appointment["department_names"] == "Cardiology"

    # Running the app again on the upgraded file is a no-op.
    again = create_app({"DATABASE": str(db_file)})
    with again.app_context():
        assert len(services.list_doctors()) == 2

    conn = sqlite3.connect(db_file)
    columns = [row[1] for row in conn.execute("PRAGMA table_info(doctors)")]
    conn.close()
    assert "department_id" not in columns
