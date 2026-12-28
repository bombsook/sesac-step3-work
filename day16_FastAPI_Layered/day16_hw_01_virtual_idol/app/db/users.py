def get_by_username(db, username):
    return db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()


def get_by_number(db, number):
    return db.execute("SELECT * FROM users WHERE user_number = ?", (number,)).fetchone()


def create(db, username, password_hash, nickname, role="fan"):
    with db:
        cursor = db.execute("INSERT INTO users(username,password_hash,nickname,role) VALUES(?,?,?,?)", (username,password_hash,nickname,role))
    return get_by_number(db, cursor.lastrowid)
