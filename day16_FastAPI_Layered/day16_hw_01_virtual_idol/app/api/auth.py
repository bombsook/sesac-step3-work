from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, field_validator

from app.core.dependencies import CurrentUser, Database
from app.services import auth

router = APIRouter(prefix="/auth", tags=["회원"])


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str
    password: str

    @field_validator("username", "password")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("공백만 입력할 수 없습니다")
        return value


class Signup(Credentials):
    nickname: str

    @field_validator("nickname")
    @classmethod
    def nonblank_nickname(cls, value):
        if not value.strip():
            raise ValueError("닉네임이 필요합니다")
        return value


class UserInfo(BaseModel):
    nickname: str
    role: str


class Token(BaseModel):
    access_token: str
    token_type: str


@router.post("/signup", status_code=201, response_model=UserInfo)
def signup(data: Signup, db: Database):
    try:
        return dict(auth.signup(db, data))
    except FileExistsError as error:
        raise HTTPException(409, str(error)) from error


@router.post("/login", response_model=Token)
def login(data: Credentials, db: Database):
    try:
        return auth.login(db, data)
    except PermissionError as error:
        raise HTTPException(401, str(error), headers={"WWW-Authenticate": "Bearer"}) from error


@router.get("/me", response_model=UserInfo)
def me(user: CurrentUser):
    return dict(user)
