from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Response
from pydantic import BaseModel

from app.core.dependencies import CurrentUser, Database
from app.services import memos

router = APIRouter(prefix="/me/memos", tags=["메모"])


class Memo(BaseModel):
    memo_number: int
    idol_number: int
    content: str


@router.get("", response_model=list[Memo])
def list_memos(db: Database, user: CurrentUser, idol_number: Annotated[int | None, Query(gt=0)] = None):
    return memos.list_owned(db, user["user_number"], idol_number)


@router.delete("/{memo_number}", status_code=204)
def delete_memo(memo_number: Annotated[int, Path(gt=0)], db: Database, user: CurrentUser):
    try:
        memos.delete(db, memo_number, user["user_number"])
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except PermissionError as error:
        raise HTTPException(403, str(error)) from error
    return Response(status_code=204)
