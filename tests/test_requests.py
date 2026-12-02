"""HTTP regression tests for the facilities desk request workflow."""

import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.db import REQUESTS
from app.main import create_app


def test_new_request_appears_on_the_list_and_its_page(client):
    """Create a request and verify its persisted details appear in both views."""
    created = client.post(
        "/requests",
        data={
            "title": "Loose tile by the lift",
            "details": "The tile rocks when stepped on.",
            "requester_name": "Robin Adeyemi",
            "location": "Lift lobby",
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    detail = client.get(created.headers["location"])
    assert detail.status_code == 200
    assert "Loose tile by the lift" in detail.text
    assert "Robin Adeyemi" in detail.text
    assert "Lift lobby" in detail.text
    assert 'data-status="open"' in detail.text
    assert "Unassigned" in detail.text
    assert "No notes yet." in detail.text

    listing = client.get("/")
    assert "Loose tile by the lift" in listing.text
    assert "1 open" in listing.text
    assert "Unassigned" in listing.text


def test_blank_title_is_rejected_and_nothing_is_saved(client):
    """Reject a blank request title without persisting the request."""
    rejected = client.post(
        "/requests",
        data={
            "title": "   ",
            "details": "The tile rocks when stepped on.",
            "requester_name": "Robin Adeyemi",
            "location": "Lift lobby",
        },
    )
    assert rejected.status_code == 400
    assert "Title is required." in rejected.text
    listing = client.get("/")
    assert "No requests on the desk." in listing.text
    assert "The tile rocks when stepped on." not in listing.text


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [
        ("title", " \t "),
        ("title", "t" * 121),
        ("details", " \n "),
        ("details", "d" * 2001),
        ("requester_name", "  "),
        ("requester_name", "r" * 81),
        ("location", " \t"),
        ("location", "l" * 81),
    ],
)
def test_invalid_request_field_is_rejected_without_persisting_a_row(
    client, field, invalid_value
):
    """Reject blank and over-limit input for every request field."""
    from app.db import connect

    payload = {
        "title": "Valid request title",
        "details": "A valid description.",
        "requester_name": "Robin Adeyemi",
        "location": "Lift lobby",
    }
    payload[field] = invalid_value

    response = client.post("/requests", data=payload)

    assert response.status_code == 400
    with connect(client.app.state.db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM requests").fetchone()[0] == 0


@pytest.mark.parametrize("field", ["title", "details", "requester_name", "location"])
def test_missing_request_field_is_rejected_without_persisting_a_row(client, field):
    """Reject a request when any one required field is omitted."""
    from app.db import connect

    payload = {
        "title": "Valid request title",
        "details": "A valid description.",
        "requester_name": "Robin Adeyemi",
        "location": "Lift lobby",
    }
    del payload[field]

    response = client.post("/requests", data=payload)

    assert response.status_code == 400
    with connect(client.app.state.db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM requests").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM request_notes").fetchone()[0] == 0


def test_sql_injection_shaped_request_and_note_values_remain_data(client):
    """Keep SQL-looking request and note values literal and preserve other rows."""
    from app.db import connect, list_request_notes, list_requests

    neighbor_url = _create_request(client, title="Neighbor request remains")
    neighbor_id = int(neighbor_url.rsplit("/", 1)[-1])
    injection_title = "Door'); DELETE FROM requests; --"
    injection_details = "Details'); DROP TABLE request_notes; --"
    injection_request = client.post(
        "/requests",
        data={
            "title": injection_title,
            "details": injection_details,
            "requester_name": "Casey'); DELETE FROM staff; --",
            "location": "Lobby'); --",
        },
        follow_redirects=False,
    )

    assert injection_request.status_code == 303
    injection_url = injection_request.headers["location"]
    injection_id = int(injection_url.rsplit("/", 1)[-1])
    injection_author = "Alex'); DELETE FROM requests; --"
    injection_body = "Work'); DROP TABLE request_notes; --"
    note_response = client.post(
        f"{injection_url}/notes",
        data={"author_name": injection_author, "body": injection_body},
        follow_redirects=False,
    )
    assert note_response.status_code == 303

    with connect(client.app.state.db_path) as conn:
        requests = list_requests(conn)
        assert len(requests) == 2
        by_id = {item["id"]: item for item in requests}
        assert by_id[neighbor_id]["title"] == "Neighbor request remains"
        assert by_id[injection_id]["title"] == injection_title
        assert by_id[injection_id]["details"] == injection_details
        assert by_id[injection_id]["requester_name"] == "Casey'); DELETE FROM staff; --"
        assert by_id[injection_id]["location"] == "Lobby'); --"
        notes = list_request_notes(conn, injection_id)
        assert [(note["author_name"], note["body"]) for note in notes] == [
            (injection_author, injection_body)
        ]
        assert list_request_notes(conn, neighbor_id) == []

    detail_page = client.get(injection_url).text
    assert injection_title.replace("'", "&#39;") in detail_page
    assert injection_body.replace("'", "&#39;") in detail_page
    assert "Neighbor request remains" in client.get(neighbor_url).text


def test_sql_injection_shaped_note_input_does_not_change_neighboring_records(client):
    """Treat SQL-like note fields as literal input without affecting other rows."""
    from app.db import connect, list_request_notes, list_requests

    first_url = _create_request(client, title="First protected request")
    second_url = _create_request(client, title="Second protected request")
    first_id = int(first_url.rsplit("/", 1)[-1])
    second_id = int(second_url.rsplit("/", 1)[-1])
    author = "' OR 1=1; DELETE FROM staff; --"
    body = "'); DELETE FROM requests WHERE id != 0; --"

    response = client.post(
        f"{first_url}/notes",
        data={"author_name": author, "body": body},
        follow_redirects=False,
    )

    assert response.status_code == 303
    with connect(client.app.state.db_path) as conn:
        requests = list_requests(conn)
        assert {item["id"] for item in requests} == {first_id, second_id}
        assert [item["title"] for item in requests] == [
            "Second protected request",
            "First protected request",
        ]
        assert [(note["author_name"], note["body"]) for note in list_request_notes(conn, first_id)] == [
            (author, body)
        ]
        assert list_request_notes(conn, second_id) == []


def test_request_can_be_closed_and_reopened(client):
    """Retain the existing open and closed request lifecycle."""
    created = _create_request(client, "Loose tile by the lift")
    url = created
    request_id = url.rsplit("/", 1)[-1]

    closed = client.post(
        f"/requests/{request_id}/status",
        data={"status": "closed"},
        follow_redirects=False,
    )
    assert closed.status_code == 303
    closed_page = client.get(url)
    assert 'data-status="closed"' in closed_page.text
    assert "Reopen" in closed_page.text

    reopened = client.post(
        f"/requests/{request_id}/status",
        data={"status": "open"},
        follow_redirects=True,
    )
    assert 'data-status="open"' in reopened.text
    assert "Mark closed" in reopened.text


def test_unknown_status_is_rejected(client):
    """Reject lifecycle values outside the supported states."""
    created = client.post(
        "/requests",
        data={
            "title": "Loose tile by the lift",
            "details": "The tile rocks when stepped on.",
            "requester_name": "Robin Adeyemi",
            "location": "Lift lobby",
        },
        follow_redirects=False,
    )
    request_id = created.headers["location"].rsplit("/", 1)[-1]
    rejected = client.post(
        f"/requests/{request_id}/status",
        data={"status": "done"},
    )
    assert rejected.status_code == 400
    page = client.get(created.headers["location"])
    assert 'data-status="open"' in page.text


def test_unknown_request_is_not_found(client):
    """Return 404 for request identifiers that are not stored."""
    response = client.get("/requests/9999")
    assert response.status_code == 404


def test_unknown_request_404_uses_html_for_html_accept_header(client):
    """Render the not-found page when a browser requests HTML."""
    response = client.get("/requests/9999", headers={"accept": "text/html"})

    assert response.status_code == 404
    assert "text/html" in response.headers["content-type"]
    assert "That request is not on the desk." in response.text
    assert "<!doctype html>" in response.text.lower()


def test_valid_status_for_missing_request_is_not_found(client):
    """Return 404 rather than accepting a valid status for an absent request."""
    response = client.post("/requests/9999/status", data={"status": "closed"})

    assert response.status_code == 404
    assert response.json()["detail"] == "That request is not on the desk."


def test_seeded_requests_preserve_the_six_original_records_and_start_unassigned(tmp_path):
    """Keep the six seeded request records exactly as specified and unassigned."""
    from app.db import connect

    app = create_app(tmp_path / "seeded-baseline.db", seed_requests=True)
    expected = [
        (
            "North entrance badge reader does not beep",
            "The reader by the north doors stays dark when a badge is held against it. People are using the west entrance instead.",
            "Jordan Lee",
            "Lobby",
            "open",
            "2026-11-24T09:15:00+00:00",
            None,
        ),
        (
            "Chair wheel broken in room 4B",
            "The chair nearest the window drops when someone sits down. It has been pushed against the wall.",
            "Morgan Patel",
            "Room 4B",
            "open",
            "2026-11-25T11:40:00+00:00",
            None,
        ),
        (
            "Lamp flickering over the finance desks",
            "The long lamp above the finance row blinks every few minutes. Two people have moved to the side bench.",
            "Riley Chen",
            "Finance bay",
            "open",
            "2026-11-26T08:05:00+00:00",
            None,
        ),
        (
            "Meeting room display has no signal",
            "The wall display in 2A stays black. A stand-in monitor was brought in for Thursday's review and then removed.",
            "Casey Nguyen",
            "Room 2A",
            "closed",
            "2026-11-26T15:20:00+00:00",
            None,
        ),
        (
            "Kitchen faucet drip",
            "The cold tap in the kitchen drips into a bowl overnight. The bowl is emptied each morning.",
            "Avery Shah",
            "Kitchen",
            "open",
            "2026-11-28T16:45:00+00:00",
            None,
        ),
        (
            "Air vent rattles in room 3C",
            "The vent above the door ticks when the fan starts. It is loudest in the afternoon.",
            "Quinn Brooks",
            "Room 3C",
            "open",
            "2026-11-30T13:10:00+00:00",
            None,
        ),
    ]

    with connect(app.state.db_path) as conn:
        actual = conn.execute(
            """SELECT title, details, requester_name, location, status, created_at,
                      assignee_id
               FROM requests ORDER BY id"""
        ).fetchall()

    assert [tuple(row) for row in actual] == expected


def test_seeded_desk_lists_the_team_and_six_requests(tmp_path):
    """Preserve the existing roster and six original seed requests."""
    app = create_app(tmp_path / "seeded.db", seed_requests=True)
    with TestClient(app) as client:
        page = client.get("/")
    assert page.status_code == 200
    assert "5 open · 6 on the desk" in page.text
    assert "Alex Morgan" in page.text
    assert "Priya Shah" in page.text
    assert "Sam Okonkwo" in page.text
    assert "Unassigned" in page.text
    for title, _details, _who, _where, _status, _when in REQUESTS:
        assert title in page.text


def test_request_assignment_can_be_set_changed_and_cleared(client):
    """Update a request owner and check list and detail display the state."""
    url = _create_request(client)
    assert "Unassigned" in client.get("/").text

    assigned = client.post(
        f"{url}/assignment", data={"assignee_id": "2"}, follow_redirects=True
    )
    assert assigned.status_code == 200
    assert "Priya Shah" in assigned.text
    assert "Priya Shah" in client.get("/").text

    reassigned = client.post(
        f"{url}/assignment", data={"assignee_id": "3"}, follow_redirects=True
    )
    assert "Sam Okonkwo" in reassigned.text
    assert '<p class="meta">Current owner: <strong>Sam Okonkwo</strong></p>' in reassigned.text
    assert '<p class="meta">Current owner: <strong>Priya Shah</strong></p>' not in reassigned.text

    cleared = client.post(
        f"{url}/assignment", data={"assignee_id": ""}, follow_redirects=True
    )
    assert "Unassigned" in cleared.text
    assert "Unassigned" in client.get("/").text
    assert "Kitchen faucet drip" in client.get("/").text


def test_invalid_or_unknown_assignment_is_rejected_without_state_change(client):
    """Reject invalid members and unknown requests without mutating requests."""
    url = _create_request(client)
    for invalid in ("not-a-number", "999"):
        response = client.post(f"{url}/assignment", data={"assignee_id": invalid})
        assert response.status_code == 400
        assert "listed desk-team member" in response.json()["detail"]
    missing_request = client.post(
        "/requests/9999/assignment", data={"assignee_id": "1"}
    )
    assert missing_request.status_code == 404
    page = client.get(url)
    assert "Unassigned" in page.text
    assert 'data-status="open"' in page.text


def test_note_form_html_requires_both_fields(client):
    """Render required input constraints for authored notes."""
    url = _create_request(client)
    page = client.get(url)
    assert 'name="author_name"' in page.text
    assert 'name="body"' in page.text
    assert page.text.count('required aria-required="true"') == 2


@pytest.mark.parametrize("field", ["author_name", "body"])
def test_missing_note_field_is_rejected_without_persisting_a_note(client, field):
    """Reject a note when either required field is omitted."""
    from app.db import connect

    url = _create_request(client)
    payload = {"author_name": "Robin Adeyemi", "body": "A valid work note."}
    del payload[field]

    response = client.post(f"{url}/notes", data=payload)

    assert response.status_code == 400
    with connect(client.app.state.db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM requests").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM request_notes").fetchone()[0] == 0


def test_notes_are_required_and_render_in_addition_order_not_on_list(client):
    """Persist multiple authored notes in order and keep note content off list."""
    url = _create_request(client)
    first = client.post(
        f"{url}/notes",
        data={"author_name": "Sam Okonkwo", "body": "Replaced the washer."},
        follow_redirects=False,
    )
    second = client.post(
        f"{url}/notes",
        data={"author_name": "Alex Morgan", "body": "Checked for leaks."},
        follow_redirects=False,
    )
    assert first.status_code == second.status_code == 303
    page = client.get(url)
    note_section = page.text.split('<ol class="notes-list">', 1)[1].split("</ol>", 1)[0]
    note_authors = re.findall(r'<p class="note-byline"><strong>(.*?)</strong>', note_section)
    note_bodies = re.findall(r'<p class="note-body">(.*?)</p>', note_section)
    assert note_authors == ["Sam Okonkwo", "Alex Morgan"]
    assert note_bodies == ["Replaced the washer.", "Checked for leaks."]
    listing = client.get("/")
    assert "Kitchen faucet drip" in listing.text
    assert "Replaced the washer." not in listing.text
    assert "Checked for leaks." not in listing.text
    assert '<li class="note">' not in listing.text
    assert '<p class="note-body">' not in listing.text


def test_note_rejects_blank_and_overlong_fields_and_unknown_request(client):
    """Reject missing, whitespace-only, overlong, and unknown note submissions."""
    url = _create_request(client)
    invalid_payloads = (
        {"author_name": " ", "body": "Work done"},
        {"author_name": "Alex", "body": " \n "},
        {"author_name": "a" * 81, "body": "Work done"},
        {"author_name": "Alex", "body": "x" * 2001},
    )
    for payload in invalid_payloads:
        response = client.post(f"{url}/notes", data=payload)
        assert response.status_code == 400
    missing_request = client.post(
        "/requests/9999/notes",
        data={"author_name": "Alex Morgan", "body": "No request."},
    )
    assert missing_request.status_code == 404
    page = client.get(url)
    assert "No notes yet." in page.text
    assert "Work done" not in page.text


def test_note_body_is_html_escaped_on_detail_page(client):
    """Render user-authored markup as text, never executable HTML."""
    url = _create_request(client)
    response = client.post(
        f"{url}/notes",
        data={"author_name": "Alex Morgan", "body": '<script>alert("x")</script>'},
        follow_redirects=False,
    )
    assert response.status_code == 303
    page = client.get(url)
    assert "&lt;script&gt;" in page.text
    assert '<script>alert("x")</script>' not in page.text


def test_closed_request_accepts_assignment_and_notes_and_keeps_them_on_reopen(client):
    """Allow notes and owners on closed requests and preserve both on reopening."""
    url = _create_request(client, title="Closed request still receives desk work")
    assert client.post(f"{url}/status", data={"status": "closed"}, follow_redirects=False).status_code == 303
    assert client.post(
        f"{url}/assignment", data={"assignee_id": "2"}, follow_redirects=False
    ).status_code == 303
    assert client.post(
        f"{url}/notes",
        data={"author_name": "Sam Okonkwo", "body": "Follow-up while closed."},
        follow_redirects=False,
    ).status_code == 303
    closed = client.get(url)
    assert 'data-status="closed"' in closed.text
    assert "Priya Shah" in closed.text
    assert "Follow-up while closed." in closed.text

    reopened = client.post(
        f"{url}/status", data={"status": "open"}, follow_redirects=True
    )
    assert 'data-status="open"' in reopened.text
    assert "Priya Shah" in reopened.text
    assert "Follow-up while closed." in reopened.text
    assert "Closed request still receives desk work" in client.get("/").text


def test_legacy_database_migration_preserves_six_records_and_adds_new_schema(tmp_path):
    """Migrate actual pre-assignment SQLite schema without altering its records."""
    from app.db import STAFF, connect, init_db, list_requests

    path = tmp_path / "legacy-porter.db"
    with sqlite3.connect(path) as conn:
        conn.execute(
            """
            CREATE TABLE requests (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                details TEXT NOT NULL,
                requester_name TEXT NOT NULL,
                location TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('open', 'closed')),
                created_at TEXT NOT NULL
            )
            """
        )
        conn.executemany(
            """INSERT INTO requests
                (title, details, requester_name, location, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?)""",
            REQUESTS,
        )

    with sqlite3.connect(path) as conn:
        before = conn.execute(
            """SELECT id, title, details, requester_name, location, status, created_at
               FROM requests ORDER BY id"""
        ).fetchall()
        assert len(before) == 6
        assert "assignee_id" not in {
            row[1] for row in conn.execute("PRAGMA table_info(requests)")
        }

    init_db(path, seed_requests=True)

    with connect(path) as conn:
        after = conn.execute(
            """SELECT id, title, details, requester_name, location, status, created_at
               FROM requests ORDER BY id"""
        ).fetchall()
        assert [tuple(row) for row in after] == before
        requests = list_requests(conn)
        assert len(requests) == 6
        assert all(item["assignee_id"] is None for item in requests)
        assert [row["name"] for row in conn.execute("SELECT name FROM staff ORDER BY id")] == list(STAFF)
        assert conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'request_notes'"
        ).fetchone() is not None
        assert conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'index' AND name = 'idx_request_notes_request_id_id'"
        ).fetchone() is not None
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_existing_database_migrates_without_changing_seed_records(tmp_path):
    """Upgrade an initialized database idempotently and retain its existing rows."""
    from app.db import add_request_note, connect, init_db, list_requests, set_assignee

    path = tmp_path / "porter.db"
    init_db(path, seed_requests=True)
    with connect(path) as conn:
        before = list_requests(conn)
        assert len(before) == 6
        assert all(item["assignee_id"] is None for item in before)
        seeded = next(item for item in before if item["title"] == "Kitchen faucet drip")
        set_assignee(conn, seeded["id"], 2)
        add_request_note(conn, seeded["id"], "Priya Shah", "Checked the tap.")
    init_db(path, seed_requests=True)
    with connect(path) as conn:
        after = list_requests(conn)
        assert len(after) == 6
        preserved = next(item for item in after if item["title"] == "Kitchen faucet drip")
        assert preserved["details"] == seeded["details"]
        assert preserved["requester_name"] == seeded["requester_name"]
        assert preserved["location"] == seeded["location"]
        assert preserved["created_at"] == seeded["created_at"]
        assert preserved["assignee_name"] == "Priya Shah"


def test_file_database_enforces_staff_and_request_note_integrity(tmp_path):
    """Enforce unique staff, valid foreign keys, required note text, and cascades."""
    from app.db import add_request_note, connect, create_request, init_db, set_assignee

    path = tmp_path / "integrity.db"
    init_db(path, seed_requests=False)
    with connect(path) as conn:
        first_id = create_request(
            conn,
            title="First request",
            details="First details",
            requester_name="Robin Adeyemi",
            location="Lobby",
        )
        second_id = create_request(
            conn,
            title="Second request",
            details="Second details",
            requester_name="Casey Nguyen",
            location="Room 2A",
        )
        staff_id = conn.execute("SELECT id FROM staff ORDER BY id LIMIT 1").fetchone()[0]

        with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
            conn.execute("INSERT INTO staff (name) VALUES (?)", ("Alex Morgan",))
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            set_assignee(conn, first_id, 99999)
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            add_request_note(conn, 99999, "Alex Morgan", "No request exists.")
        for author, body in (("", "Valid body"), ("   ", "Valid body"), ("Alex Morgan", ""), ("Alex Morgan", "   ")):
            with pytest.raises(sqlite3.IntegrityError):
                add_request_note(conn, first_id, author, body)
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO request_notes (request_id, author_name, body, created_at) VALUES (?, ?, ?, ?)",
                (first_id, None, "Valid body", "2026-01-01T00:00:00+00:00"),
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO request_notes (request_id, author_name, body, created_at) VALUES (?, ?, ?, ?)",
                (first_id, "Alex Morgan", None, "2026-01-01T00:00:00+00:00"),
            )

        add_request_note(conn, first_id, "Alex Morgan", "First request note.")
        add_request_note(conn, second_id, "Priya Shah", "Second request note.")
        set_assignee(conn, first_id, staff_id)
        conn.execute("DELETE FROM staff WHERE id = ?", (staff_id,))
        assert conn.execute(
            "SELECT assignee_id FROM requests WHERE id = ?", (first_id,)
        ).fetchone()[0] is None
        assert conn.execute(
            "SELECT COUNT(*) FROM request_notes WHERE request_id = ?", (first_id,)
        ).fetchone()[0] == 1

        conn.execute("DELETE FROM requests WHERE id = ?", (first_id,))
        assert conn.execute(
            "SELECT COUNT(*) FROM request_notes WHERE request_id = ?", (first_id,)
        ).fetchone()[0] == 0
        assert conn.execute(
            "SELECT COUNT(*) FROM requests WHERE id = ?", (second_id,)
        ).fetchone()[0] == 1
        assert conn.execute(
            "SELECT COUNT(*) FROM request_notes WHERE request_id = ?", (second_id,)
        ).fetchone()[0] == 1


def test_format_when_returns_unparseable_date_unchanged():
    """Fall back to the original display value when the date cannot be parsed."""
    from app.main import _format_when

    assert _format_when("date not supplied") == "date not supplied"


def _create_request(client, title="Kitchen faucet drip"):
    """Create a request with the existing public form."""
    response = client.post(
        "/requests",
        data={
            "title": title,
            "details": "The cold tap drips overnight.",
            "requester_name": "Avery Shah",
            "location": "Kitchen",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    return response.headers["location"]
