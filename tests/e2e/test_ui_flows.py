"""End-to-end browser tests: the flows a receptionist, scheduler or billing clerk uses."""

import re
from datetime import date

import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.e2e

# 2031-03-10 is a Monday; the schedule below uses that weekday.
BOOKING_DAY = "2031-03-10"
MONDAY = date.fromisoformat(BOOKING_DAY).weekday()


def register_patient(page, base_url, name, phone):
    page.goto(f"{base_url}/patients/new")
    page.get_by_label("Full name").fill(name)
    page.get_by_label("Date of birth").fill("1990-05-17")
    page.get_by_label("Gender").select_option("Female")
    page.get_by_label("Phone").fill(phone)
    page.get_by_role("button", name="Save patient").click()
    expect(page.get_by_text("Patient registered.")).to_be_visible()
    return page.url.rstrip("/").split("/")[-1]


def add_doctor(page, base_url, name, specialities):
    page.goto(f"{base_url}/doctors/new")
    page.get_by_label("Full name").fill(name)
    for speciality in specialities:
        page.get_by_label(speciality, exact=True).check()
    page.get_by_label("Consultation fee").fill("750")
    page.get_by_role("button", name="Save doctor").click()
    expect(page.get_by_text("Doctor added.")).to_be_visible()
    page.goto(f"{base_url}/doctors")
    row = page.get_by_role("row", name=re.compile(name))
    row.get_by_role("link", name="Edit").click()
    return page.url.rstrip("/").split("/")[-2]


def add_visiting_block(page, base_url, doctor_id, weekday, start, end, slot):
    page.goto(f"{base_url}/doctors/{doctor_id}/schedule")
    page.locator("select[name=weekday]").select_option(str(weekday))
    page.locator("input[name=start_time]").fill(start)
    page.locator("input[name=end_time]").fill(end)
    page.locator("input[name=slot_minutes]").fill(str(slot))
    page.locator("input[name=location]").fill("Cardiac OPD")
    page.get_by_role("button", name="Add visiting hours").click()
    expect(page.get_by_text("Visiting hours added.")).to_be_visible()


def test_dashboard_and_navigation(page, app_url):
    page.goto(app_url + "/")
    expect(page.get_by_role("heading", name="Dashboard")).to_be_visible()

    nav = page.locator("nav")
    for label in ["Patients", "Doctors", "Doctor schedules", "Departments", "Appointments", "Billing"]:
        expect(nav.get_by_role("link", name=label, exact=True)).to_be_visible()

    nav.get_by_role("link", name="Doctor schedules", exact=True).click()
    expect(page.get_by_role("heading", name="Doctor schedules")).to_be_visible()


def test_patient_form_shows_validation_message(page, app_url):
    page.goto(app_url + "/patients/new")
    page.get_by_role("button", name="Save patient").click()
    expect(page.get_by_role("alert")).to_contain_text("Full name is required.")


def test_register_patient_then_search(page, app_url):
    register_patient(page, app_url, "E2E Patient Alpha", "555-7001")
    expect(page.get_by_role("heading", name="E2E Patient Alpha")).to_be_visible()

    page.goto(app_url + "/patients")
    page.get_by_label("Search patients").fill("Alpha")
    page.get_by_role("button", name="Search").click()
    expect(page.get_by_role("link", name="E2E Patient Alpha")).to_be_visible()


def test_schedule_a_doctor_then_book_from_visiting_slots(page, app_url):
    # 1. A cardiologist who also practises general medicine.
    doctor_id = add_doctor(page, app_url, "Dr. E2E Cardio", ["Cardiology", "General Medicine"])

    # 2. Their weekly visiting hours: Monday 10:00-11:00 in 20-minute slots.
    add_visiting_block(page, app_url, doctor_id, MONDAY, "10:00", "11:00", 20)
    expect(page.get_by_role("cell", name="10:00")).to_be_visible()

    # 3. The visiting schedule overview shows the block.
    page.goto(app_url + "/schedule")
    expect(page.get_by_text("Dr. E2E Cardio")).to_be_visible()

    # 4. Register a patient and search for slots by speciality and date.
    patient_id = register_patient(page, app_url, "E2E Booking Patient", "555-7002")
    page.goto(app_url + "/appointments/new")
    page.locator("select[name=patient_id]").select_option(patient_id)
    page.locator("select[name=department_id]").select_option(label="Cardiology")
    page.locator("input[name=date]").fill(BOOKING_DAY)
    page.get_by_role("button", name="Show available slots").click()

    slots = page.get_by_role("button", name=re.compile(r"^10:\d\d"))
    expect(slots).to_have_count(3)  # 10:00, 10:20 and 10:40 in 20-minute slots

    # 5. Book the 10:20 slot.
    page.get_by_label("Reason for visit").fill("Routine heart check")
    page.get_by_role("button", name=re.compile(r"^10:20")).click()
    expect(page.get_by_text("Appointment booked.")).to_be_visible()
    expect(page.get_by_text("Routine heart check")).to_be_visible()

    # 6. The booked slot is no longer offered.
    page.goto(app_url + "/appointments/new")
    page.locator("select[name=patient_id]").select_option(patient_id)
    page.locator("select[name=doctor_id]").select_option(doctor_id)
    page.locator("input[name=date]").fill(BOOKING_DAY)
    page.get_by_role("button", name="Show available slots").click()
    expect(page.get_by_role("button", name=re.compile(r"^10:20"))).to_have_count(0)
    expect(page.get_by_role("button", name=re.compile(r"^10:\d\d"))).to_have_count(2)


def test_billing_flow(page, app_url):
    patient_id = register_patient(page, app_url, "E2E Billing Patient", "555-7003")

    page.goto(app_url + "/billing/invoices/new")
    page.locator("select[name=patient_id]").select_option(patient_id)
    page.get_by_label("Description").fill("Consultation and ECG")
    page.get_by_label("Amount").fill("1000")
    page.get_by_role("button", name="Create invoice").click()
    expect(page.get_by_text("Invoice created.")).to_be_visible()
    expect(page.get_by_role("heading", name=re.compile(r"^Invoice INV-"))).to_be_visible()
    expect(page.locator(".badge").first).to_have_text("Unpaid")

    page.get_by_label("Amount").fill("400")
    page.get_by_label("Method").select_option("Card")
    page.get_by_label("Reference").fill("CARD-123")
    page.get_by_role("button", name="Record payment").click()
    expect(page.get_by_text("Payment recorded.")).to_be_visible()
    expect(page.locator(".badge").first).to_have_text("Partially paid")

    page.get_by_label("Amount").fill("600")
    page.get_by_label("Method").select_option("UPI")
    page.get_by_role("button", name="Record payment").click()
    expect(page.get_by_text("Payment recorded.")).to_be_visible()
    expect(page.locator(".badge").first).to_have_text("Paid")

    page.get_by_label("Amount").fill("1")
    page.get_by_label("Method").select_option("Cash")
    page.get_by_role("button", name="Record payment").click()
    expect(page.get_by_text("already fully paid")).to_be_visible()


def test_create_doctor_schedule_without_any_patient(page, app_url):
    add_doctor(page, app_url, "Dr. E2E Visits", ["Neurology"])

    page.goto(app_url + "/schedule")
    page.get_by_role("link", name="Add visiting hours").click()
    expect(page.get_by_role("heading", name="Add doctor visiting hours")).to_be_visible()
    doctor_value = page.locator("select[name=doctor_id] option", has_text="Dr. E2E Visits").get_attribute("value")
    page.locator("select[name=doctor_id]").select_option(doctor_value)
    page.locator("select[name=weekday]").select_option(str(MONDAY))
    page.locator("input[name=start_time]").fill("08:00")
    page.locator("input[name=end_time]").fill("09:00")
    page.locator("input[name=slot_minutes]").fill("15")
    page.locator("input[name=location]").fill("Neuro Clinic 3")
    page.get_by_role("button", name="Add visiting hours").click()

    expect(page.get_by_text("Visiting hours added.")).to_be_visible()
    expect(page.get_by_text("Neuro Clinic 3")).to_be_visible()
    expect(page.get_by_text("Dr. E2E Visits")).to_be_visible()
