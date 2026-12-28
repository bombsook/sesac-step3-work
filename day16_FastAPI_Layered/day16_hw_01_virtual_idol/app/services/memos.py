from app.db import memos


def list_owned(db, user_number, idol_number):
    return memos.list_owned(db, user_number, idol_number)


def delete(db, number, user_number):
    memo = memos.get(db, number)
    if memo is None:
        raise LookupError("해당 메모가 없습니다")
    if memo["user_number"] != user_number:
        raise PermissionError("다른 회원의 메모는 지울 수 없습니다")
    memos.delete_owned(db, number, user_number)
