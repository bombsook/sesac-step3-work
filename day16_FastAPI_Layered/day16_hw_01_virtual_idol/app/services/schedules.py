import sqlite3

from app.db import schedules


def list_schedules(connection: sqlite3.Connection, idol_number: int | None,
                   month: str | None) -> list[dict]:
    start = end = None
    if month is not None:
        year, number = map(int, month.split("-"))
        start = f"{year:04d}-{number:02d}-01T00:00"
        end = f"{year + (number == 12):04d}-{number % 12 + 1:02d}-01T00:00"
    return schedules.list_schedules(connection, idol_number, start, end)


def create(db, data):
    from app.db import idols
    if idols.get_idol(db, data["idol_number"]) is None:
        raise LookupError("해당 아이돌이 없습니다")
    try:
        return schedules.create(db, data)
    except sqlite3.IntegrityError as error:
        if "UNIQUE constraint failed" in str(error):
            raise FileExistsError("같은 아이돌의 같은 시각 일정이 있습니다") from error
        raise
