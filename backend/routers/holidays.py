"""Holiday and clinic-closure endpoints."""

from __future__ import annotations

from datetime import date as date_type

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..datasource.base import DataSource
from ..datasource.factory import get_data_source
from ..deps import Actor, get_actor, require_admin
from ..domain import HOLIDAY_TYPES

router = APIRouter(prefix="/api", tags=["holidays"])


class HolidayCreate(BaseModel):
    date: date_type
    name: str = Field(min_length=1, max_length=120)
    scope: str = Field(default="CLINIC", max_length=20)
    doctor_id: str | None = Field(default=None, max_length=80)
    end_date: date_type | None = None
    type: str = Field(default="PUBLIC_HOLIDAY", max_length=30)


@router.get("/holidays")
def list_holidays(
    start: date | None = None,
    end: date | None = None,
    actor: Actor = Depends(get_actor),
    source: DataSource = Depends(get_data_source),
) -> dict:
    start = start or date_type.today()
    end = end or date_type(start.year + 1, 12, 31)
    return {
        "holidays": [
            holiday.to_dict() for holiday in source.list_holidays(start, end)
        ]
    }


@router.post("/holidays", status_code=201)
def create_holiday(
    payload: HolidayCreate,
    actor: Actor = Depends(get_actor),
    source: DataSource = Depends(get_data_source),
) -> dict:
    require_admin(actor)
    scope = payload.scope.strip().upper()
    if scope not in ("CLINIC", "DOCTOR"):
        raise HTTPException(status_code=400, detail="scope must be CLINIC or DOCTOR.")
    if scope == "DOCTOR" and not payload.doctor_id:
        raise HTTPException(status_code=400, detail="doctor_id is required for DOCTOR scope.")
    if payload.type not in HOLIDAY_TYPES:
        raise HTTPException(
            status_code=400, detail=f"type must be one of {', '.join(HOLIDAY_TYPES)}."
        )
    if payload.end_date and payload.end_date < payload.date:
        raise HTTPException(status_code=400, detail="end_date must be on or after date.")

    holiday = source.create_holiday(
        day=payload.date,
        name=payload.name,
        scope=scope,
        doctor_id=payload.doctor_id,
        end_date=payload.end_date,
        holiday_type=payload.type,
        actor=actor.label,
    )
    return holiday.to_dict()


@router.delete("/holidays/{holiday_id}")
def delete_holiday(
    holiday_id: str,
    actor: Actor = Depends(get_actor),
    source: DataSource = Depends(get_data_source),
) -> dict:
    require_admin(actor)
    if not source.delete_holiday(holiday_id, actor=actor.label):
        raise HTTPException(status_code=404, detail="Holiday not found.")
    return {"deleted": True, "id": holiday_id}
