def list_owned(db, user_number, idol_number=None):
    query = "SELECT memo_number,idol_number,content FROM memos WHERE user_number = ?"
    values = [user_number]
    if idol_number is not None:
        query += " AND idol_number = ?"
        values.append(idol_number)
    return [dict(row) for row in db.execute(query + " ORDER BY memo_number", values)]


def get(db, number):
    return db.execute("SELECT * FROM memos WHERE memo_number = ?", (number,)).fetchone()


def delete_owned(db, number, user_number):
    with db:
        db.execute("DELETE FROM memos WHERE memo_number = ? AND user_number = ?", (number,user_number))


def save(db, user_number, idol_number, content):
    with db:
        if not db.execute("SELECT 1 FROM memos WHERE user_number=? AND idol_number=? AND content=?",
                          (user_number,idol_number,content)).fetchone():
            db.execute("INSERT INTO memos(user_number,idol_number,content) VALUES(?,?,?)",
                       (user_number,idol_number,content))
