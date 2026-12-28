def history(db, user_number, idol_number, limit=None):
    query = "SELECT role,content,photo_url FROM messages WHERE user_number=? AND idol_number=? ORDER BY message_number"
    values = [user_number, idol_number]
    if limit is not None:
        query = "SELECT role,content,photo_url FROM (SELECT * FROM messages WHERE user_number=? AND idol_number=? ORDER BY message_number DESC LIMIT ?) ORDER BY message_number"
        values.append(limit)
    return [dict(row) for row in db.execute(query, values)]


def save_exchange(db, user_number, idol_number, message, reply, photo_url):
    with db:
        db.executemany("INSERT INTO messages(user_number,idol_number,role,content,photo_url) VALUES(?,?,?,?,?)", [
            (user_number,idol_number,"user",message,None),
            (user_number,idol_number,"assistant",reply,photo_url),
        ])
