def create(db, digest, user_number, expires_at):
    with db:
        db.execute("INSERT INTO tokens VALUES(?,?,?)", (digest,user_number,expires_at))


def get(db, digest):
    return db.execute("SELECT * FROM tokens WHERE token_hash = ?", (digest,)).fetchone()
