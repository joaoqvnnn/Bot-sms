import sqlite3
from pathlib import Path

from .config import DB_PATH


def connect():

    Path(DB_PATH).parent.mkdir(
        parents=True,
        exist_ok=True
    )

    db = sqlite3.connect(DB_PATH)

    db.row_factory = sqlite3.Row

    return db


def init_db():

    with connect() as db:

        db.execute("""
            CREATE TABLE IF NOT EXISTS users (

                telegram_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,

                created_at TEXT
                DEFAULT CURRENT_TIMESTAMP
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS purchases (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                telegram_id INTEGER NOT NULL,

                client_reference TEXT UNIQUE NOT NULL,

                provider_number_id TEXT,

                response_json TEXT,

                created_at TEXT
                DEFAULT CURRENT_TIMESTAMP
            )
        """)


def save_user(user):

    with connect() as db:

        db.execute("""
            INSERT INTO users (
                telegram_id,
                username,
                first_name
            )

            VALUES (?, ?, ?)

            ON CONFLICT(telegram_id)

            DO UPDATE SET

                username = excluded.username,
                first_name = excluded.first_name

        """, (
            user["id"],
            user.get("username"),
            user.get("first_name")
        ))


def save_purchase(
    telegram_id,
    reference,
    provider_id,
    response_json
):

    with connect() as db:

        db.execute("""
            INSERT OR IGNORE INTO purchases (

                telegram_id,
                client_reference,
                provider_number_id,
                response_json

            )

            VALUES (?, ?, ?, ?)

        """, (
            telegram_id,
            reference,
            provider_id,
            response_json
        ))


def purchases_for(telegram_id):

    with connect() as db:

        return db.execute("""
            SELECT *

            FROM purchases

            WHERE telegram_id = ?

            ORDER BY id DESC

            LIMIT 20

        """, (telegram_id,)).fetchall()
