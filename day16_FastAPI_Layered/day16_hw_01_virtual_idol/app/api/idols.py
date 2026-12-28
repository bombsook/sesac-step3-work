from typing import Annotated

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel

from app.core.dependencies import Database
from app.services import idols

router = APIRouter(prefix="/idols", tags=["아이돌"])


class IdolSummary(BaseModel):
    idol_number: int
    name: str
    image_url: str


class IdolProfile(IdolSummary):
    age: int
    personality: str
    speaking_style: str
    world: str
    look: str
    likes: list[str]
    catchphrase: str


@router.get("", response_model=list[IdolSummary])
def list_idols(db: Database):
    return idols.list_idols(db)


@router.get("/{idol_number}", response_model=IdolProfile)
def get_idol(idol_number: Annotated[int, Path(gt=0)], db: Database):
    try:
        return idols.get_idol(db, idol_number)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
