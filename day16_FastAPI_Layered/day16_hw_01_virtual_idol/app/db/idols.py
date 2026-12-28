import json
import sqlite3


def list_idols(connection: sqlite3.Connection) -> list[dict]:
    return [dict(row) for row in connection.execute(
        "SELECT idol_number, name, image FROM idols ORDER BY idol_number"
    )]


def get_idol(connection: sqlite3.Connection, idol_number: int) -> dict | None:
    row = connection.execute(
        "SELECT * FROM idols WHERE idol_number = ?", (idol_number,)
    ).fetchone()
    if row is None:
        return None
    result = dict(row)
    result["likes"] = json.loads(result["likes"])
    return result
