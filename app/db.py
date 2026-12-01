"""SQLite storage for the facilities desk."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS staff (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    details TEXT NOT NULL,
    requester_name TEXT NOT NULL,
    location TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('open', 'closed')),
    created_at TEXT NOT NULL
);
"""

STAFF = (
    "Alex Morgan",
    "Priya Shah",
    "Sam Okonkwo",
)

REQUESTS = (
    (
        "North entrance badge reader does not beep",
        "The reader by the north doors stays dark when a badge is held against it. People are using the west entrance instead.",
        "Jordan Lee",
        "Lobby",
        "open",
        "2026-11-24T09:15:00+00:00",
    ),
    (
        "Chair wheel broken in room 4B",
        "The chair nearest the window drops when someone sits down. It has been pushed against the wall.",
        "Morgan Patel",
        "Room 4B",
        "open",
        "2026-11-25T11:40:00+00:00",
    ),
    (
        "Lamp flickering over the finance desks",
        "The long lamp above the finance row blinks every few minutes. Two people have moved to the side bench.",
        "Riley Chen",
        "Finance bay",
        "open",
        "2026-11-26T08:05:00+00:00",
    ),
    (
        "Meeting room display has no signal",
        "The wall display in 2A stays black. A stand-in monitor was brought in for Thursday's review and then removed.",
        "Casey Nguyen",
        "Room 2A",
        "closed",
        "2026-11-26T15:20:00+00:00",
    ),
    (
        "Kitchen faucet drip",
        "The cold tap in the kitchen drips into a bowl overnight. The bowl is emptied each morning.",
        "Avery Shah",
        "Kitchen",
        "open",
        "2026-11-28T16:45:00+00:00",
    ),
    (
        "Air vent rattles in room 3C",
        "The vent above the door ticks when the fan starts. It is loudest in the afternoon.",
        "Quinn Brooks",
        "Room 3C",
        "open",
        "2026-11-30T13:10:00+00:00",
    ),
)


def connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path: Path, *, seed_requests: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as conn:
        conn.executescript(SCHEMA)
        if conn.execute("SELECT COUNT(*) AS n FROM staff").fetchone()["n"] == 0:
            conn.executemany(
                "INSERT INTO staff (name) VALUES (?)",
                [(name,) for name in STAFF],
            )
        if seed_requests and conn.execute("SELECT COUNT(*) AS n FROM requests").fetchone()["n"] == 0:
            conn.executemany(
                """
                INSERT INTO requests
                    (title, details, requester_name, location, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                REQUESTS,
            )


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def list_staff(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT id, name FROM staff ORDER BY id").fetchall()
    return [dict(row) for row in rows]


def list_requests(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT id, title, details, requester_name, location, status, created_at
        FROM requests
        ORDER BY created_at DESC, id DESC
        """
    ).fetchall()
    return [dict(row) for row in rows]


def get_request(conn: sqlite3.Connection, request_id: int) -> dict | None:
    row = conn.execute(
        """
        SELECT id, title, details, requester_name, location, status, created_at
        FROM requests
        WHERE id = ?
        """,
        (request_id,),
    ).fetchone()
    return dict(row) if row else None


def create_request(
    conn: sqlite3.Connection,
    *,
    title: str,
    details: str,
    requester_name: str,
    location: str,
) -> int:
    cursor = conn.execute(
        """
        INSERT INTO requests
            (title, details, requester_name, location, status, created_at)
        VALUES (?, ?, ?, ?, 'open', ?)
        """,
        (title, details, requester_name, location, utc_now()),
    )
    return int(cursor.lastrowid)


def set_status(conn: sqlite3.Connection, request_id: int, status: str) -> None:
    conn.execute(
        "UPDATE requests SET status = ? WHERE id = ?",
        (status, request_id),
    )
