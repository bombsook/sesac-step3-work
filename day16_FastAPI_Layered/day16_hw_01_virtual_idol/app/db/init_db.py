import json
import sqlite3
from pathlib import Path

from app.core.config import settings


def connect_db(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_db() -> None:
    connection = connect_db(settings.db_path)
    try:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("""CREATE TABLE IF NOT EXISTS idols (
                idol_number INTEGER PRIMARY KEY, name TEXT NOT NULL,
                image TEXT NOT NULL, age INTEGER NOT NULL,
                personality TEXT NOT NULL, speaking_style TEXT NOT NULL,
                world TEXT NOT NULL, look TEXT NOT NULL,
                likes TEXT NOT NULL, catchphrase TEXT NOT NULL)""")
            connection.execute("""CREATE TABLE IF NOT EXISTS schedules (
                schedule_number INTEGER PRIMARY KEY,
                idol_number INTEGER NOT NULL REFERENCES idols(idol_number),
                title TEXT NOT NULL, kind TEXT NOT NULL, starts_at TEXT NOT NULL,
                UNIQUE(idol_number, starts_at))""")
            connection.execute("CREATE TABLE IF NOT EXISTS initialization (version INTEGER PRIMARY KEY)")
            connection.execute("""CREATE TABLE IF NOT EXISTS users (
                user_number INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL, nickname TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('fan','manager')))""")
            connection.execute("""CREATE TABLE IF NOT EXISTS tokens (
                token_hash TEXT PRIMARY KEY, user_number INTEGER NOT NULL REFERENCES users(user_number),
                expires_at REAL NOT NULL)""")
            connection.execute("""CREATE TABLE IF NOT EXISTS memos (
                memo_number INTEGER PRIMARY KEY, user_number INTEGER NOT NULL REFERENCES users(user_number),
                idol_number INTEGER NOT NULL REFERENCES idols(idol_number), content TEXT NOT NULL)""")
            connection.execute("""CREATE TABLE IF NOT EXISTS messages (
                message_number INTEGER PRIMARY KEY,
                user_number INTEGER NOT NULL REFERENCES users(user_number),
                idol_number INTEGER NOT NULL REFERENCES idols(idol_number),
                role TEXT NOT NULL, content TEXT NOT NULL, photo_url TEXT)""")
            connection.execute("""CREATE TABLE IF NOT EXISTS photos (
                photo_number TEXT PRIMARY KEY,
                user_number INTEGER NOT NULL REFERENCES users(user_number),
                idol_number INTEGER NOT NULL REFERENCES idols(idol_number),
                day TEXT NOT NULL, status TEXT NOT NULL, photo_url TEXT,
                created_at REAL NOT NULL, error TEXT)""")
            if not connection.execute("SELECT 1 FROM users WHERE username = 'manager'").fetchone():
                from app.core.security import hash_password
                connection.execute("INSERT INTO users(username,password_hash,nickname,role) VALUES(?,?,?,?)",
                                   ("manager", hash_password("manager1234"), "매니저", "manager"))
            if connection.execute("SELECT 1 FROM initialization WHERE version = 1").fetchone():
                return
            data_dir = settings.base_dir / "data"
            idols = json.loads((data_dir / "idols.json").read_text(encoding="utf-8"))
            schedules = json.loads((data_dir / "schedules.json").read_text(encoding="utf-8"))
            for idol in idols:
                values = {**idol, "likes": json.dumps(idol["likes"], ensure_ascii=False)}
                connection.execute("""INSERT INTO idols VALUES (
                    :idol_number, :name, :image, :age, :personality,
                    :speaking_style, :world, :look, :likes, :catchphrase)""", values)
            connection.executemany("""INSERT INTO schedules VALUES (
                :schedule_number, :idol_number, :title, :kind, :starts_at)""", schedules)
            connection.execute("INSERT INTO initialization VALUES (1)")
    finally:
        connection.close()
