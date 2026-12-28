from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.core.dependencies import Database
from app.services import schedules

router = APIRouter(prefix="/schedules", tags=["일정"])


class Schedule(BaseModel):
    schedule_number: int
    idol_number: int
    title: str
    kind: str
    starts_at: str


@router.get("", response_model=list[Schedule])
def list_schedules(
    db: Database,
    idol_number: Annotated[int | None, Query(gt=0)] = None,
    month: Annotated[str | None, Query(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")] = None,
):
    return schedules.list_schedules(db, idol_number, month)
