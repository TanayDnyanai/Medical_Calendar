"""Shared test fixtures.

The whole point of this service is that state lives in Postgres, so the test
suite must not need a database. Every test runs against an in-memory fake data
source that implements the same contract as the Neon adapter.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient

from backend import auth, config
from backend.app import app
from backend.datasource.base import DataSource
from backend.datasource.factory import reset_data_source, set_data_source
from backend.domain import (
    Appointment,
    AppointmentStatus,
    Doctor,
    Holiday,
    Patient,
    Schedule,
)

DOCTOR_ID = "7"
DOCTOR_MEDINEXA_ID = "42"
PATIENT_PHONE = "9876543210"
PATIENT_MEDINEXA_ID = "42"


class FakeDataSource(DataSource):
    """Minimal in-memory implementation of the data-source contract."""

    def __init__(self) -> None:
        self.doctors = [
            Doctor(
                id=DOCTOR_ID,
                full_name="Dr. Rajesh Sharma",
                specialization="General Medicine",
                schedules=[
                    Schedule(
                        weekday=weekday,
                        start_time=time(9, 0),
                        end_time=time(17, 0),
                        slot_minutes=config.SLOT_MINUTES,
                    )
                    for weekday in range(6)
                ],
            )
        ]
        self.appointments: list[Appointment] = []
        self.holidays: list[Holiday] = []
        self._next_id = 1

    # --- Reference data ---------------------------------------------------

    def get_doctors(self) -> list[Doctor]:
        return list(self.doctors)

    def get_doctor(self, doctor_id: str) -> Doctor | None:
        return next((d for d in self.doctors if d.id == str(doctor_id)), None)

    def get_clinic_info(self) -> dict:
        return {"name": "Test Clinic", "address": "Pune"}

    def get_doctor_id_by_medinexa_user_id(self, medinexa_user_id: str) -> str | None:
        return DOCTOR_ID if medinexa_user_id == DOCTOR_MEDINEXA_ID else None

    def get_patient_phone_by_medinexa_user_id(self, medinexa_user_id: str) -> str | None:
        return PATIENT_PHONE if medinexa_user_id == PATIENT_MEDINEXA_ID else None

    # --- Appointments -----------------------------------------------------

    def list_events(
        self, start: date, end: date, doctor_id: str | None = None
    ) -> list[Appointment]:
        return [
            appointment
            for appointment in self.appointments
            if start <= appointment.start.date() <= end
            and (doctor_id is None or appointment.doctor_id == str(doctor_id))
        ]

    def get_appointment(self, appointment_id: str) -> Appointment | None:
        return next(
            (a for a in self.appointments if a.id == str(appointment_id)), None
        )

    def get_day_grid(self, day: date, doctor_id: str | None = None) -> dict:
        return {
            "date": day.isoformat(),
            "weekday": day.weekday(),
            "is_holiday": any(h.covers(day) for h in self.holidays),
            "holidays": [h.to_dict() for h in self.holidays if h.covers(day)],
            "doctors": [],
        }

    def create_appointment(
        self,
        *,
        patient_name: str,
        patient_phone: str,
        doctor_id: str,
        day: date,
        start_time: str,
        patient_address: dict | None = None,
        reason: str | None = None,
        description: str | None = None,
        referred_by: str | None = None,
        emergency: bool = False,
        source: str = "calendar",
        actor: str = "receptionist",
    ) -> Appointment:
        doctor = self.get_doctor(doctor_id)
        start = datetime.combine(
            day, time.fromisoformat(start_time), tzinfo=config.CLINIC_TZ
        )
        appointment = Appointment(
            id=str(self._next_id),
            patient_id="1",
            patient_name=patient_name,
            patient_phone=patient_phone,
            doctor_id=str(doctor_id),
            doctor_name=doctor.full_name if doctor else "Doctor",
            start=start,
            end=start + timedelta(minutes=config.SLOT_MINUTES),
            status=AppointmentStatus.BOOKED,
            reason=reason,
            description=description,
            referred_by=referred_by,
            emergency=emergency,
            patient_address=patient_address,
        )
        self._next_id += 1
        self.appointments.append(appointment)
        return appointment

    def reschedule_appointment(
        self, appointment_id: str, *, day: date, start_time: str, actor: str = "receptionist"
    ) -> Appointment:
        appointment = self.get_appointment(appointment_id)
        assert appointment is not None
        appointment.start = datetime.combine(
            day, time.fromisoformat(start_time), tzinfo=config.CLINIC_TZ
        )
        appointment.end = appointment.start + timedelta(minutes=config.SLOT_MINUTES)
        return appointment

    def cancel_appointment(
        self, appointment_id: str, *, reason: str, actor: str = "receptionist"
    ) -> Appointment:
        appointment = self.get_appointment(appointment_id)
        assert appointment is not None
        appointment.status = AppointmentStatus.CANCELLED
        return appointment

    def mark_no_show(
        self, appointment_id: str, *, actor: str = "receptionist"
    ) -> Appointment:
        appointment = self.get_appointment(appointment_id)
        assert appointment is not None
        appointment.status = AppointmentStatus.NO_SHOW
        return appointment

    def check_in(self, appointment_id: str, *, actor: str = "receptionist") -> Appointment:
        appointment = self.get_appointment(appointment_id)
        assert appointment is not None
        appointment.status = AppointmentStatus.CHECKED_IN
        return appointment

    # --- Patients ---------------------------------------------------------

    def lookup_patient(self, phone: str) -> Patient | None:
        if phone != PATIENT_PHONE:
            return None
        return Patient(id="1", name="Test Patient", phone=PATIENT_PHONE)

    def list_patient_appointments(self, phone: str) -> list[Appointment]:
        return [a for a in self.appointments if a.patient_phone == phone]

    # --- Holidays ---------------------------------------------------------

    def list_holidays(self, start: date, end: date) -> list[Holiday]:
        return [
            holiday
            for holiday in self.holidays
            if start <= (holiday.end_date or holiday.date) and holiday.date <= end
        ]

    def get_holiday(self, holiday_id: str) -> Holiday | None:
        return next((h for h in self.holidays if h.id == str(holiday_id)), None)

    def create_holiday(
        self,
        *,
        day: date,
        name: str,
        scope: str = "CLINIC",
        doctor_id: str | None = None,
        end_date: date | None = None,
        holiday_type: str = "PUBLIC_HOLIDAY",
        actor: str = "admin",
    ) -> Holiday:
        holiday = Holiday(
            id=str(len(self.holidays) + 1),
            date=day,
            name=name,
            scope=scope,
            doctor_id=doctor_id,
            end_date=end_date,
            type=holiday_type,
        )
        self.holidays.append(holiday)
        return holiday

    def delete_holiday(self, holiday_id: str, *, actor: str = "admin") -> bool:
        before = len(self.holidays)
        self.holidays = [h for h in self.holidays if h.id != str(holiday_id)]
        return len(self.holidays) != before

    # --- Admin ------------------------------------------------------------

    def create_doctor(
        self, *, full_name: str, specialization: str, available_days: str, actor: str = "admin"
    ) -> Doctor:
        doctor = Doctor(
            id=str(self._next_id),
            full_name=full_name,
            specialization=specialization,
        )
        self._next_id += 1
        self.doctors.append(doctor)
        return doctor

    def update_doctor(
        self,
        doctor_id: str,
        *,
        specialization: str | None = None,
        available_days: str | None = None,
        actor: str = "admin",
    ) -> Doctor:
        doctor = self.get_doctor(doctor_id)
        assert doctor is not None
        if specialization is not None:
            doctor.specialization = specialization
        return doctor

    def delete_doctor(self, doctor_id: str, *, actor: str = "admin") -> bool:
        before = len(self.doctors)
        self.doctors = [d for d in self.doctors if d.id != str(doctor_id)]
        return len(self.doctors) != before

    def list_audit(self, limit: int = 100) -> list[dict]:
        return []


@pytest.fixture()
def source():
    data_source = FakeDataSource()
    set_data_source(data_source)
    yield data_source
    reset_data_source()


@pytest.fixture()
def client(source):
    with TestClient(app) as test_client:
        yield test_client


SECRET = "test-jwt-secret-that-is-long-enough-for-hs384-checks"


@pytest.fixture()
def jwt_settings(monkeypatch, source):
    monkeypatch.setattr(config, "AUTH_MODE", "jwt")
    monkeypatch.setattr(config, "JWT_SECRET", SECRET)
    monkeypatch.setattr(config, "JWT_ALGORITHM", "HS384")
    monkeypatch.setattr(config, "JWT_ISSUER", None)
    monkeypatch.setattr(config, "JWT_AUDIENCE", None)
    monkeypatch.setattr(auth, "get_data_source", lambda: source)
    yield
