"""HTTP contract tests: role enforcement and patient self-scoping.

No database is touched; the in-memory ``source`` fixture backs the app.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from backend.services.calendar_service import today

from .conftest import PATIENT_PHONE
from .test_auth import make_token


def auth_headers(role: str, user_id: str = "42") -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(role=role, user_id=user_id)}"}


def patient_headers() -> dict[str, str]:
    return auth_headers("PATIENT")


def staff_headers(role: str = "RECEPTIONIST") -> dict[str, str]:
    return auth_headers(role)


def open_day() -> date:
    """A future Monday-Saturday date the fake doctor works."""
    cursor = today() + timedelta(days=2)
    for _ in range(30):
        if cursor.weekday() <= 5:
            return cursor
        cursor += timedelta(days=1)
    raise RuntimeError("no open day found")


def booking_payload(**overrides) -> dict:
    payload = {
        "doctor_id": "7",
        "date": open_day().isoformat(),
        "time": "09:00",
        "patient_name": "Test Patient",
        "patient_phone": "1111111111",
        "reason": "Fever",
    }
    payload.update(overrides)
    return payload


def test_meta_is_public(client):
    response = client.get("/api/meta")
    assert response.status_code == 200
    body = response.json()
    assert body["flags"]["auth_mode"] == "jwt"


def test_health_is_public(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_calendar_requires_token(client, jwt_settings):
    assert client.get("/api/calendar?from=2026-12-02&to=2026-12-02").status_code == 401
    response = client.get(
        "/api/calendar?from=2026-12-02&to=2026-12-02", headers=patient_headers()
    )
    assert response.status_code == 200


def test_day_grid_returns_doctors_and_holiday_shape(client, jwt_settings):
    response = client.get("/api/day-grid?date=2026-12-02", headers=patient_headers())
    assert response.status_code == 200
    body = response.json()
    assert "doctors" in body
    assert "is_holiday" in body


def test_patient_booking_uses_their_own_phone(client, jwt_settings):
    response = client.post(
        "/api/appointments",
        headers=patient_headers(),
        json=booking_payload(patient_phone="1111111111"),
    )
    assert response.status_code == 201, response.text
    # The token, not the request body, decides the patient identity.
    assert response.json()["patient_phone"] == PATIENT_PHONE


def test_staff_booking_keeps_entered_phone(client, jwt_settings):
    response = client.post(
        "/api/appointments",
        headers=staff_headers(),
        json=booking_payload(patient_phone="2222222222"),
    )
    assert response.status_code == 201, response.text
    assert response.json()["patient_phone"] == "2222222222"


def test_doctor_cannot_book(client, jwt_settings):
    response = client.post(
        "/api/appointments",
        headers=auth_headers("DOCTOR"),
        json=booking_payload(),
    )
    assert response.status_code == 403


def test_patient_cannot_read_another_patients_records(client, jwt_settings):
    response = client.get(
        "/api/patients/1111111111/appointments", headers=patient_headers()
    )
    # Scope violations are reported as 404 so phone numbers cannot be probed.
    assert response.status_code == 404


def test_patient_can_read_their_own_records(client, jwt_settings):
    response = client.get(
        f"/api/patients/{PATIENT_PHONE}/appointments", headers=patient_headers()
    )
    assert response.status_code == 200


@pytest.mark.parametrize("role", ["PATIENT", "RECEPTIONIST", "DOCTOR"])
def test_holidays_are_admin_only(client, jwt_settings, role):
    response = client.post(
        "/api/holidays",
        headers=auth_headers(role),
        json={"date": "2026-12-24", "name": "Test Holiday"},
    )
    assert response.status_code == 403


def test_admin_can_create_holiday(client, jwt_settings):
    response = client.post(
        "/api/holidays",
        headers=auth_headers("ADMIN"),
        json={"date": "2026-12-24", "name": "Test Holiday"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["name"] == "Test Holiday"


def test_embed_assets_are_served(client):
    page = client.get("/embed")
    assert page.status_code == 200
    assert 'id="embedCloseBtn"' in page.text

    widget = client.get("/embed/widget.js")
    assert widget.status_code == 200
    assert "javascript" in widget.headers["content-type"]
    assert 'data.type === "close"' in widget.text
    assert "instance.close()" in widget.text

    app_js = client.get("/static/js/app.js")
    assert app_js.status_code == 200
    assert 'notifyParent("close"' in app_js.text

    css = client.get("/static/css/app.css")
    assert css.status_code == 200
    assert ".embed-mode .embed-close" in css.text
