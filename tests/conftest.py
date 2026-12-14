import pytest

from helpers import DOCTOR, PATIENT, department_id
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
    return services.create_doctor({**DOCTOR, "department_id": department_id("Cardiology")})
