import sqlite3

from app.db import idols


def with_image_url(idol: dict) -> dict:
    result = dict(idol)
    result["image_url"] = "/profiles/" + result.pop("image")
    return result


def list_idols(connection: sqlite3.Connection) -> list[dict]:
    return [with_image_url(item) for item in idols.list_idols(connection)]


def get_idol(connection: sqlite3.Connection, idol_number: int) -> dict:
    result = idols.get_idol(connection, idol_number)
    if result is None:
        raise LookupError("해당 아이돌이 없습니다")
    return with_image_url(result)
