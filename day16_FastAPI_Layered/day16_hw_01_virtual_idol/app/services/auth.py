import sqlite3
import time

from app.core.security import create_token, hash_password, hash_token, verify_password
from app.db import tokens, users


def signup(db, data):
    try:
        return users.create(db, data.username, hash_password(data.password), data.nickname)
    except sqlite3.IntegrityError as error:
        if users.get_by_username(db, data.username) is not None:
            raise FileExistsError("이미 사용 중인 아이디입니다") from error
        raise


def login(db, data):
    user = users.get_by_username(db, data.username)
    if user is None or not verify_password(data.password, user["password_hash"]):
        raise PermissionError("아이디 또는 비밀번호가 일치하지 않습니다")
    token = create_token()
    tokens.create(db, hash_token(token), user["user_number"], time.time() + 3600)
    return {"access_token": token, "token_type": "bearer"}


def current_user(db, token):
    session = tokens.get(db, hash_token(token))
    if session is None or session["expires_at"] <= time.time():
        raise PermissionError("유효한 로그인 토큰이 필요합니다")
    user = users.get_by_number(db, session["user_number"])
    if user is None:
        raise PermissionError("유효한 로그인 토큰이 필요합니다")
    return user
