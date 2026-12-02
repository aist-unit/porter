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
    created_at TEXT NOT NULL,
    assignee_id INTEGER REFERENCES staff(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS request_notes (
    id INTEGER PRIMARY KEY,
    request_id INTEGER NOT NULL REFERENCES requests(id) ON DELETE CASCADE,
    author_name TEXT NOT NULL CHECK (length(trim(author_name)) > 0),
    body TEXT NOT NULL CHECK (length(trim(body)) > 0),
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_request_notes_request_id_id
    ON request_notes(request_id, id);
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
    """Open a SQLite connection with row access and foreign keys enabled.

    Args:
        path: Database file location.

    Returns:
        An open database connection.
    """
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path: Path, *, seed_requests: bool = True) -> None:
    """Create the schema and add the original seed data when appropriate.

    Args:
        path: Database file location.
        seed_requests: Whether to seed the six original requests into an empty table.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as conn:
        conn.executescript(SCHEMA)
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(requests)")}
        if "assignee_id" not in columns:
            conn.execute("ALTER TABLE requests ADD COLUMN assignee_id INTEGER REFERENCES staff(id) ON DELETE SET NULL")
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
        SELECT requests.id, title, details, requester_name, location, status,
               created_at, assignee_id, staff.name AS assignee_name
        FROM requests
        LEFT JOIN staff ON staff.id = requests.assignee_id
        ORDER BY created_at DESC, requests.id DESC
        """
    ).fetchall()
    return [dict(row) for row in rows]


def get_request(conn: sqlite3.Connection, request_id: int) -> dict | None:
    row = conn.execute(
        """
        SELECT requests.id, title, details, requester_name, location, status,
               created_at, assignee_id, staff.name AS assignee_name
        FROM requests
        LEFT JOIN staff ON staff.id = requests.assignee_id
        WHERE requests.id = ?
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


def set_assignee(conn: sqlite3.Connection, request_id: int, staff_id: int | None) -> None:
    """Assign an existing request to a team member or leave it unassigned.

    Args:
        conn: Open database connection.
        request_id: Request receiving the assignment.
        staff_id: Eligible staff identifier, or None to clear assignment.
    """
    conn.execute(
        "UPDATE requests SET assignee_id = ? WHERE id = ?",
        (staff_id, request_id),
    )


def add_request_note(
    conn: sqlite3.Connection,
    request_id: int,
    author_name: str,
    body: str,
) -> int:
    """Append an authored note to a request.

    Args:
        conn: Open database connection.
        request_id: Request receiving the note.
        author_name: Person credited with writing the note.
        body: Note text.

    Returns:
        Identifier of the inserted note.
    """
    cursor = conn.execute(
        """
        INSERT INTO request_notes (request_id, author_name, body, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (request_id, author_name, body, utc_now()),
    )
    return int(cursor.lastrowid)


def list_request_notes(conn: sqlite3.Connection, request_id: int) -> list[dict]:
    """Return a request's notes in the order they were added.

    Args:
        conn: Open database connection.
        request_id: Request whose notes should be returned.

    Returns:
        Notes ordered oldest first by their stable insertion identifiers.
    """
    rows = conn.execute(
        """
        SELECT id, author_name, body, created_at
        FROM request_notes
        WHERE request_id = ?
        ORDER BY id ASC
        """,
        (request_id,),
    ).fetchall()
    return [dict(row) for row in rows]
