import re
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.schedules import Schedule
from app.core.dependencies import Database, require_manager
from app.services import schedules

router = APIRouter(prefix="/manager", tags=["매니저"], dependencies=[Depends(require_manager)])


class NewSchedule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    idol_number: int = Field(gt=0)
    title: str
    kind: str
    starts_at: str

    @field_validator("title", "kind")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("빈 값을 입력할 수 없습니다")
        return value

    @field_validator("starts_at")
    @classmethod
    def valid_time(cls, value):
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}", value):
            raise ValueError("한국 시각 YYYY-MM-DDTHH:mm 형식이 필요합니다")
        datetime.fromisoformat(value)
        return value


@router.post("/schedules", status_code=201, response_model=Schedule)
def create_schedule(data: NewSchedule, db: Database):
    try:
        return schedules.create(db, data.model_dump())
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except FileExistsError as error:
        raise HTTPException(409, str(error)) from error
