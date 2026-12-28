import sqlite3


def list_schedules(connection: sqlite3.Connection, idol_number: int | None,
                   start: str | None, end: str | None) -> list[dict]:
    conditions = []
    values = []
    if idol_number is not None:
        conditions.append("idol_number = ?")
        values.append(idol_number)
    if start is not None:
        conditions.extend(["starts_at >= ?", "starts_at < ?"])
        values.extend([start, end])
    query = "SELECT * FROM schedules"
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY starts_at, schedule_number"
    return [dict(row) for row in connection.execute(query, values)]


def create(db, data):
    with db:
        cursor = db.execute("INSERT INTO schedules(idol_number,title,kind,starts_at) VALUES(:idol_number,:title,:kind,:starts_at)", data)
    return {"schedule_number": cursor.lastrowid, **data}


def upcoming(db, idol_number, now):
    # Stored schedule times are local Korean time, without a timezone suffix.
    return [dict(row) for row in db.execute(
        "SELECT * FROM schedules WHERE idol_number=? AND starts_at>=? ORDER BY starts_at,schedule_number",
        (idol_number,now[:19]))]
