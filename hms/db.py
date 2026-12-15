"""SQLite connection handling and schema creation."""

import sqlite3

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS departments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS doctors (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name        TEXT NOT NULL,
    specialization   TEXT NOT NULL DEFAULT '',
    phone            TEXT NOT NULL DEFAULT '',
    email            TEXT NOT NULL DEFAULT '',
    consultation_fee REAL NOT NULL DEFAULT 0,
    active           INTEGER NOT NULL DEFAULT 1
);

-- A doctor can practise in several specialities (departments).
CREATE TABLE IF NOT EXISTS doctor_departments (
    doctor_id     INTEGER NOT NULL REFERENCES doctors(id),
    department_id INTEGER NOT NULL REFERENCES departments(id),
    PRIMARY KEY (doctor_id, department_id)
);

-- Weekly visiting hours. weekday: 0 = Monday ... 6 = Sunday.
CREATE TABLE IF NOT EXISTS doctor_schedules (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    doctor_id    INTEGER NOT NULL REFERENCES doctors(id),
    weekday      INTEGER NOT NULL,
    start_time   TEXT NOT NULL,
    end_time     TEXT NOT NULL,
    slot_minutes INTEGER NOT NULL DEFAULT 15,
    location     TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS patients (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    mrn           TEXT NOT NULL UNIQUE,
    full_name     TEXT NOT NULL,
    date_of_birth TEXT NOT NULL,
    gender        TEXT NOT NULL,
    phone         TEXT NOT NULL DEFAULT '',
    email         TEXT NOT NULL DEFAULT '',
    address       TEXT NOT NULL DEFAULT '',
    blood_group   TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS appointments (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id   INTEGER NOT NULL REFERENCES patients(id),
    doctor_id    INTEGER NOT NULL REFERENCES doctors(id),
    scheduled_at TEXT NOT NULL,
    reason       TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT 'scheduled'
);

CREATE TABLE IF NOT EXISTS invoices (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_no     TEXT NOT NULL UNIQUE,
    patient_id     INTEGER NOT NULL REFERENCES patients(id),
    appointment_id INTEGER REFERENCES appointments(id),
    description    TEXT NOT NULL,
    amount         REAL NOT NULL,
    created_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS payments (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL REFERENCES invoices(id),
    amount     REAL NOT NULL,
    method     TEXT NOT NULL,
    reference  TEXT NOT NULL DEFAULT '',
    paid_at    TEXT NOT NULL
);
"""

DEFAULT_DEPARTMENTS = [
    ("General Medicine", "Primary care and internal medicine"),
    ("Cardiology", "Heart and blood vessel care"),
    ("Orthopedics", "Bones, joints and musculoskeletal care"),
    ("Pediatrics", "Medical care for infants, children and teens"),
    ("Neurology", "Brain, spine and nervous system care"),
    ("Gynecology & Obstetrics", "Women's health and maternity care"),
    ("Dermatology", "Skin, hair and nail care"),
    ("Emergency Medicine", "24/7 emergency and trauma care"),
    ("Oncology", "Cancer diagnosis and treatment"),
    ("ENT", "Ear, nose and throat care"),
]


def get_db():
    """Return the request-scoped SQLite connection, opening it on first use."""
    if "db" not in g:
        conn = sqlite3.connect(current_app.config["DATABASE"])
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def _migrate_doctor_department_column(conn):
    """Older databases stored one speciality per doctor in doctors.department_id.

    Move each doctor's speciality into doctor_departments, then rebuild the
    doctors table without that column.
    """
    columns = [row["name"] for row in conn.execute("PRAGMA table_info(doctors)")]
    if "department_id" not in columns:
        return
    conn.execute(
        "INSERT OR IGNORE INTO doctor_departments (doctor_id, department_id) "
        "SELECT id, department_id FROM doctors"
    )
    conn.executescript(
        """
        CREATE TABLE doctors_new (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name        TEXT NOT NULL,
            specialization   TEXT NOT NULL DEFAULT '',
            phone            TEXT NOT NULL DEFAULT '',
            email            TEXT NOT NULL DEFAULT '',
            consultation_fee REAL NOT NULL DEFAULT 0,
            active           INTEGER NOT NULL DEFAULT 1
        );
        INSERT INTO doctors_new (id, full_name, specialization, phone, email,
                                 consultation_fee, active)
            SELECT id, full_name, specialization, phone, email,
                   consultation_fee, active FROM doctors;
        DROP TABLE doctors;
        ALTER TABLE doctors_new RENAME TO doctors;
        """
    )


def init_db():
    """Create tables, migrate older schemas, and seed departments on an empty database."""
    conn = get_db()
    conn.executescript(SCHEMA)
    conn.execute("PRAGMA foreign_keys = OFF")
    _migrate_doctor_department_column(conn)
    conn.execute("PRAGMA foreign_keys = ON")
    count = conn.execute("SELECT COUNT(*) FROM departments").fetchone()[0]
    if count == 0:
        conn.executemany(
            "INSERT INTO departments (name, description) VALUES (?, ?)",
            DEFAULT_DEPARTMENTS,
        )
    conn.commit()


def init_app(app):
    app.teardown_appcontext(close_db)
