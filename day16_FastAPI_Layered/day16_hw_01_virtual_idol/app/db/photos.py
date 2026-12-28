import time
import uuid


def reserve(db, user_number, idol_number, day):
    with db:
        db.execute("BEGIN IMMEDIATE")
        # Abandoned reservations stop occupying quota after the generator timeout plus margin.
        db.execute("UPDATE photos SET status='failed' WHERE status='pending' AND created_at < ?", (time.time()-300,))
        count = db.execute("SELECT COUNT(*) FROM photos WHERE user_number=? AND day=? AND status IN ('pending','success')", (user_number,day)).fetchone()[0]
        if count >= 3:
            return None
        number = uuid.uuid4().hex
        db.execute("INSERT INTO photos VALUES(?,?,?,?,?,?,?,?)", (number,user_number,idol_number,day,"pending",None,time.time(),None))
    return number


def finish(db, number, url=None):
    with db:
        db.execute("UPDATE photos SET status=?,photo_url=? WHERE photo_number=?", ("success" if url else "failed",url,number))
