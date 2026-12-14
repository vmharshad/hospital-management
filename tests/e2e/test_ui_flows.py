"""End-to-end browser tests: the flows a receptionist or billing clerk actually uses."""

import re

import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.e2e


def register_patient(page, base_url, name, phone):
    page.goto(f"{base_url}/patients/new")
    page.get_by_label("Full name").fill(name)
    page.get_by_label("Date of birth").fill("1990-05-17")
    page.get_by_label("Gender").select_option("Female")
    page.get_by_label("Phone").fill(phone)
    page.get_by_role("button", name="Save patient").click()
    expect(page.get_by_text("Patient registered.")).to_be_visible()
    # Detail page URL is /patients/<id>; return that id for use in selects.
    return page.url.rstrip("/").split("/")[-1]


def test_dashboard_and_navigation(page, app_url):
    page.goto(app_url + "/")
    expect(page.get_by_role("heading", name="Dashboard")).to_be_visible()

    nav = page.locator("nav")
    for label in ["Patients", "Doctors", "Departments", "Appointments", "Billing"]:
        expect(nav.get_by_role("link", name=label, exact=True)).to_be_visible()

    nav.get_by_role("link", name="Doctors", exact=True).click()
    expect(page.get_by_role("heading", name="Doctors")).to_be_visible()


def test_register_patient_then_search(page, app_url):
    register_patient(page, app_url, "E2E Patient Alpha", "555-7001")
    expect(page.get_by_role("heading", name="E2E Patient Alpha")).to_be_visible()

    page.goto(app_url + "/patients")
    page.get_by_label("Search patients").fill("Alpha")
    page.get_by_role("button", name="Search").click()
    expect(page.get_by_role("link", name="E2E Patient Alpha")).to_be_visible()


def test_patient_form_shows_validation_message(page, app_url):
    page.goto(app_url + "/patients/new")
    page.get_by_role("button", name="Save patient").click()
    expect(page.get_by_role("alert")).to_contain_text("Full name is required.")


def test_doctor_appointment_and_billing_flow(page, app_url):
    # 1. Add a doctor in Cardiology.
    page.goto(app_url + "/doctors/new")
    page.get_by_label("Full name").fill("Dr. E2E Cardio")
    page.get_by_label("Department").select_option(label="Cardiology")
    page.get_by_label("Consultation fee").fill("750")
    page.get_by_role("button", name="Save doctor").click()
    expect(page.get_by_text("Doctor added.")).to_be_visible()

    # 2. Register a patient.
    patient_id = register_patient(page, app_url, "E2E Billing Patient", "555-7002")

    # 3. Book an appointment.
    page.goto(app_url + "/appointments/new")
    page.locator("select[name=patient_id]").select_option(patient_id)
    doctor_value = page.locator("select[name=doctor_id] option", has_text="Dr. E2E Cardio").get_attribute("value")
    page.get_by_label("Doctor").select_option(doctor_value)
    page.get_by_label("Date and time").fill("2031-03-10T10:30")
    page.get_by_label("Reason").fill("Routine heart check")
    page.get_by_role("button", name="Book appointment").click()
    expect(page.get_by_text("Appointment booked.")).to_be_visible()
    expect(page.get_by_text("Routine heart check")).to_be_visible()

    # 4. Create an invoice for the patient.
    page.goto(app_url + "/billing/invoices/new")
    page.locator("select[name=patient_id]").select_option(patient_id)
    page.get_by_label("Description").fill("Consultation and ECG")
    page.get_by_label("Amount").fill("1000")
    page.get_by_role("button", name="Create invoice").click()
    expect(page.get_by_text("Invoice created.")).to_be_visible()
    expect(page.get_by_role("heading", name=re.compile(r"^Invoice INV-"))).to_be_visible()
    expect(page.locator(".badge").first).to_have_text("Unpaid")

    # 5. Take a partial payment, then the balance.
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

    # 6. Overpaying a settled invoice is refused.
    page.get_by_label("Amount").fill("1")
    page.get_by_label("Method").select_option("Cash")
    page.get_by_role("button", name="Record payment").click()
    expect(page.get_by_text("already fully paid")).to_be_visible()

