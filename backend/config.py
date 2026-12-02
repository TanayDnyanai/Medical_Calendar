"""Configuration for the standalone DnyanAI Clinic Calendar service.

The calendar is stateless (volatile): no sessions are kept server-side.
Every request is authorised by verifying a JWT from the host HMS app, and
all state lives in Neon / Lakebase Postgres.

Only Neon is supported here. Set ``DATABASE_URL`` (pooled) and
``DATABASE_URL_UNPOOLED`` (direct, used for schema setup).
"""

from __future__ import annotations

import os
from datetime import time, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent  # calendar-service/

try:  # .env files are optional, never required in production
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env", override=False)
except Exception:  # pragma: no cover - dotenv is a soft dependency
    pass


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int(value: str | None, default: int) -> int:
    try:
        return int(value) if value is not None else default
    except (TypeError, ValueError):
        return default


# --- Storage -------------------------------------------------------------

# Kept for diagnostics; this service is Neon-only.
DATA_SOURCE = "neon"

# Pooled URL serves app traffic; the direct URL is used for DDL/schema setup.
NEON_DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
NEON_DATABASE_URL_UNPOOLED = os.getenv("DATABASE_URL_UNPOOLED", "").strip()

# --- Scheduling ----------------------------------------------------------

SLOT_MINUTES = _int(os.getenv("CLINIC_SLOT_MINUTES"), 30)

# Morning and afternoon consultation windows (end is exclusive of the next
# slot start, i.e. 09:00-13:00 yields the 12:30 slot).
CLINIC_SESSIONS: tuple[tuple[time, time], ...] = (
    (time(9, 0), time(13, 0)),
    (time(14, 0), time(17, 0)),
)

# Monday=0 ... Sunday=6. Clinics run Monday to Saturday by default.
CLINIC_OPEN_WEEKDAYS: tuple[int, ...] = (0, 1, 2, 3, 4, 5)

_OFFSET_MINUTES = _int(os.getenv("CLINIC_TIMEZONE_OFFSET_MINUTES"), 330)
CLINIC_TZ = timezone(timedelta(minutes=_OFFSET_MINUTES), "IST")
CLINIC_TIMEZONE_LABEL = "Asia/Kolkata"

# --- Feature flags -------------------------------------------------------

ALLOW_PATIENT_BOOKING = _bool(os.getenv("ALLOW_PATIENT_BOOKING"), True)
ALLOW_DOCTOR_STATUS_UPDATES = _bool(os.getenv("ALLOW_DOCTOR_STATUS_UPDATES"), True)

# --- Server --------------------------------------------------------------

APP_HOST = os.getenv("APP_HOST", "0.0.0.0")
APP_PORT = _int(os.getenv("APP_PORT"), 8100)

# Explicit allowlist only. The embed iframe calls the same origin, so the
# HMS origin must be listed if it calls the API directly.
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "").split(",")
    if origin.strip()
]

# --- Authentication ------------------------------------------------------

# "jwt" (default) verifies a host-issued JWT on every request and ignores
# browser-supplied role headers. "demo" is for local development only.
AUTH_MODE = os.getenv("AUTH_MODE", "jwt").strip().lower()
JWT_SECRET = os.getenv("JWT_SECRET", "").strip()
JWT_ISSUER = os.getenv("JWT_ISSUER", "").strip() or None
JWT_AUDIENCE = os.getenv("JWT_AUDIENCE", "").strip() or None
_JWT_ALGORITHMS = {"HS256", "HS384", "HS512"}
JWT_ALGORITHM = (os.getenv("JWT_ALGORITHM", "HS384").strip() or "HS384").upper()
if JWT_ALGORITHM not in _JWT_ALGORITHMS:
    # Never allow "none" or an asymmetric algorithm to slip in by config.
    JWT_ALGORITHM = "HS384"

# The HMS origin allowed to post the auth token into the embed iframe.
MEDINEXA_ORIGIN = os.getenv("MEDINEXA_ORIGIN", "").strip() or None

ROLES = ("patient", "receptionist", "doctor", "admin")
STAFF_ROLES = ("receptionist", "admin")

DOCTOR_COLORS = (
    "#1a73e8",
    "#d93025",
    "#188038",
    "#f9ab00",
    "#9334e6",
    "#e8710a",
    "#12a4af",
    "#c5221f",
    "#7cb342",
    "#5f6368",
    "#a142f4",
    "#f29900",
)

__all__ = [
    "BASE_DIR",
    "DATA_SOURCE",
    "NEON_DATABASE_URL",
    "NEON_DATABASE_URL_UNPOOLED",
    "SLOT_MINUTES",
    "CLINIC_SESSIONS",
    "CLINIC_OPEN_WEEKDAYS",
    "CLINIC_TZ",
    "CLINIC_TIMEZONE_LABEL",
    "ALLOW_PATIENT_BOOKING",
    "ALLOW_DOCTOR_STATUS_UPDATES",
    "APP_HOST",
    "APP_PORT",
    "CORS_ORIGINS",
    "AUTH_MODE",
    "JWT_SECRET",
    "JWT_ISSUER",
    "JWT_AUDIENCE",
    "JWT_ALGORITHM",
    "MEDINEXA_ORIGIN",
    "ROLES",
    "STAFF_ROLES",
    "DOCTOR_COLORS",
]
