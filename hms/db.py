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
    department_id    INTEGER NOT NULL REFERENCES departments(id),
    specialization   TEXT NOT NULL DEFAULT '',
    phone            TEXT NOT NULL DEFAULT '',
    email            TEXT NOT NULL DEFAULT '',
    consultation_fee REAL NOT NULL DEFAULT 0,
    active           INTEGER NOT NULL DEFAULT 1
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


def init_db():
    """Create tables and seed the default departments on an empty database."""
    conn = get_db()
    conn.executescript(SCHEMA)
    count = conn.execute("SELECT COUNT(*) FROM departments").fetchone()[0]
    if count == 0:
        conn.executemany(
            "INSERT INTO departments (name, description) VALUES (?, ?)",
            DEFAULT_DEPARTMENTS,
        )
    conn.commit()


def init_app(app):
    app.teardown_appcontext(close_db)
