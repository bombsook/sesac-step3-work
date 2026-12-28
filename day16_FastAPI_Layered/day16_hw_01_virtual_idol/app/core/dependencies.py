import sqlite3
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings
from app.db.init_db import connect_db
from app.services import auth


def get_db() -> Iterator[sqlite3.Connection]:
    connection = connect_db(settings.db_path)
    try:
        yield connection
    finally:
        connection.close()


Database = Annotated[sqlite3.Connection, Depends(get_db)]



bearer = HTTPBearer(auto_error=False)


def get_current_user(db: Database, credential: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    try:
        if credential is None:
            raise PermissionError("로그인이 필요합니다")
        return auth.current_user(db, credential.credentials)
    except PermissionError as error:
        raise HTTPException(401, str(error), headers={"WWW-Authenticate": "Bearer"}) from error


CurrentUser = Annotated[dict, Depends(get_current_user)]


def require_manager(user: CurrentUser):
    if user["role"] != "manager":
        raise HTTPException(403, "매니저 권한이 필요합니다")
    return user
