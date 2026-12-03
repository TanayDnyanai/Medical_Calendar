"""JWT verification and role-mapping tests.

These run without a database: the shared ``source`` fixture supplies the
MediNexa-id -> calendar-id mappings that real deployments read from Postgres.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import HTTPException

from backend import auth

from .conftest import PATIENT_PHONE, SECRET


def make_token(
    *,
    secret: str = SECRET,
    algorithm: str = "HS384",
    role: str = "DOCTOR",
    user_id: str = "42",
    expires_in: int = 300,
    **extra,
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": "dr.raj",
        "role": role,
        "userId": user_id,
        "fullName": "Dr. Rajesh Sharma",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
    }
    payload.update(extra)
    return jwt.encode(payload, secret, algorithm=algorithm)


def test_decode_accepts_hs384(jwt_settings):
    payload = auth.decode_token(make_token())
    assert payload["role"] == "DOCTOR"
    assert payload["userId"] == "42"


def test_decode_rejects_wrong_algorithm(jwt_settings):
    token = make_token(algorithm="HS256")
    with pytest.raises(HTTPException) as exc:
        auth.decode_token(token)
    assert exc.value.status_code == 401


def test_decode_rejects_wrong_secret(jwt_settings):
    token = make_token(secret="a-different-secret-that-is-long-enough-for-checks")
    with pytest.raises(HTTPException) as exc:
        auth.decode_token(token)
    assert exc.value.status_code == 401


def test_decode_rejects_expired_token(jwt_settings):
    token = make_token(expires_in=-60)
    with pytest.raises(HTTPException) as exc:
        auth.decode_token(token)
    assert exc.value.status_code == 401


def test_decode_requires_role_and_user_claims(jwt_settings):
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"exp": int((now + timedelta(seconds=300)).timestamp())},
        SECRET,
        algorithm="HS384",
    )
    with pytest.raises(HTTPException) as exc:
        auth.decode_token(token)
    assert exc.value.status_code == 401


def test_actor_maps_doctor(jwt_settings):
    payload = auth.decode_token(make_token())
    actor = auth.actor_from_payload(payload)
    assert actor.role == "doctor"
    assert actor.doctor_id == "7"
    assert actor.medinexa_user_id == "42"
    assert actor.is_staff is False


def test_actor_maps_patient(jwt_settings):
    payload = auth.decode_token(make_token(role="PATIENT"))
    actor = auth.actor_from_payload(payload)
    assert actor.role == "patient"
    assert actor.patient_phone == PATIENT_PHONE


def test_actor_maps_staff_roles(jwt_settings):
    for raw, expected in (
        ("RECEPTIONIST", "receptionist"),
        ("ADMIN", "admin"),
    ):
        payload = auth.decode_token(make_token(role=raw))
        actor = auth.actor_from_payload(payload)
        assert actor.role == expected
        assert actor.is_staff is True


def test_actor_rejects_unsupported_role(jwt_settings):
    payload = auth.decode_token(make_token(role="NURSE"))
    with pytest.raises(HTTPException) as exc:
        auth.actor_from_payload(payload)
    assert exc.value.status_code == 403


def test_actor_rejects_unmapped_doctor(jwt_settings):
    payload = auth.decode_token(make_token(user_id="unmapped"))
    with pytest.raises(HTTPException) as exc:
        auth.actor_from_payload(payload)
    assert exc.value.status_code == 403


def test_actor_rejects_unmapped_patient(jwt_settings):
    payload = auth.decode_token(make_token(role="PATIENT", user_id="unmapped"))
    with pytest.raises(HTTPException) as exc:
        auth.actor_from_payload(payload)
    assert exc.value.status_code == 403


def test_bearer_token_rejects_malformed_headers(jwt_settings):
    for header in (None, "", "Token abc", "Bearer", "Bearer   "):
        with pytest.raises(HTTPException) as exc:
            auth.bearer_token(header)
        assert exc.value.status_code == 401


def test_me_requires_token(client, jwt_settings):
    response = client.get("/api/me")
    assert response.status_code == 401


def test_me_returns_verified_role(client, jwt_settings):
    response = client.get(
        "/api/me",
        headers={"Authorization": f"Bearer {make_token()}"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["role"] == "doctor"
    assert body["doctorId"] == "7"
    assert body["authMode"] == "jwt"


def test_me_ignores_browser_role_headers(client, jwt_settings):
    """A patient token plus a forged X-Role header must stay a patient."""
    response = client.get(
        "/api/me",
        headers={
            "Authorization": f"Bearer {make_token(role='PATIENT')}",
            "X-Role": "admin",
            "X-Doctor-Id": "7",
        },
    )
    assert response.status_code == 200
    assert response.json()["role"] == "patient"
