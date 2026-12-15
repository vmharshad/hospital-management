import pytest

from helpers import FULL_WEEK, PATIENT, doctor_data
from hms import create_app, services


@pytest.fixture
def app(tmp_path):
    """A fresh app with its own SQLite file for every test."""
    return create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.db")})


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def ctx(app):
    """Application context so service functions can be called directly."""
    with app.app_context():
        yield


@pytest.fixture
def patient_id(ctx):
    return services.create_patient(dict(PATIENT))


@pytest.fixture
def doctor_id(ctx):
    """A cardiologist who visits every day, 09:00-13:00 in 30-minute slots."""
    doctor = services.create_doctor(doctor_data("Cardiology"))
    for block in FULL_WEEK:
        services.add_schedule_block(doctor, block)
    return doctor
