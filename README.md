# MediCare HMS — Hospital Management System

A basic multi-speciality hospital management web app written in Python (Flask + SQLite).
It runs on your own computer, with no external services.

## Features (baseline)

| Area | What it does |
| --- | --- |
| Dashboard | Counts for patients, doctors, today's and scheduled appointments, billing totals, upcoming appointments |
| Patients | Register, edit, search by name / MRN / phone; auto-generated MRN; visit and bill history |
| Doctors | Add, edit, activate/deactivate; filter by department; consultation fee |
| Departments | 10 seeded specialities (Cardiology, Orthopedics, Pediatrics, Neurology, ...) plus add-your-own |
| Appointments | Book with a doctor (future slots only, no double-booking, inactive doctors blocked); complete or cancel |
| Billing | Create invoices (fee auto-filled from the appointment's doctor), record partial or full payments (Cash / Card / UPI / Insurance), outstanding balance tracking |
| JSON API | `/api/health`, `/api/patients`, `/api/doctors`, `/api/invoices`, and payment recording |

## Run it

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium   # only needed for the browser tests
python run.py --demo                    # optional demo data
```

Then open <http://127.0.0.1:5000>.

Options:

- `--port 8000` to change the port
- `--db /path/to/hospital.db` to choose the database file (default: `instance/hospital.db`)
- `--demo` to load demo doctors, patients, an appointment and invoices (skipped if patients already exist)

## Test it

```bash
pytest -m "not e2e"    # unit + HTTP + API tests (fast)
pytest -m e2e         # Playwright browser tests in headless Chromium
pytest                 # everything
```

| Suite | File | Covers |
| --- | --- | --- |
| Service rules | `tests/test_services.py` | validation, MRN, double booking, inactive doctors, payment rules |
| HTTP pages | `tests/test_web.py` | every page renders, form errors, redirects, 404s |
| JSON API | `tests/test_api.py` | endpoints, status codes, invoice/payment lifecycle |
| Browser flows | `tests/e2e/test_ui_flows.py` | register patient, search, add doctor, book, bill, pay, overpayment refused |

## Project layout

```
run.py                 # start the server (--demo, --port, --db)
hms/
  __init__.py          # app factory
  db.py                # SQLite schema, connection handling, seed departments
  services.py          # business rules (no HTTP here)
  views.py             # routes: HTML pages (bp) and JSON API (api_bp)
  seed.py              # demo data
  templates/           # Jinja2 pages, one folder per module
  static/style.css
tests/                 # pytest suites; e2e/ holds Playwright tests
```

## Design notes for customising

- **Business rules live in `hms/services.py`.** Change a rule there and the web pages and API both follow.
- **Schema changes** go in `SCHEMA` in `hms/db.py`. The app uses `CREATE TABLE IF NOT EXISTS`, so for existing databases you will need a migration step.
- **Money** is stored as REAL and rounded to 2 decimals. If you need multi-currency or tax handling, that is the first thing to revisit.
- **Authentication is not included yet.** Anyone who can reach the port can use the app. It binds to `127.0.0.1` by default, so only this computer can reach it.
- Set `HMS_SECRET_KEY` in the environment before any non-local use.

## Not in this baseline (candidates for next steps)

- User login with roles (admin, reception, doctor, billing)
- Clinical records: diagnoses, prescriptions, lab orders, admissions and beds
- Insurance claims, receipts as PDF, tax rules
- Doctor weekly schedules and slot-based availability (today a booking is any future date and time)
- Audit log and backups
