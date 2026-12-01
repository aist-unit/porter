from fastapi.testclient import TestClient

from app.db import REQUESTS
from app.main import create_app


def test_new_request_appears_on_the_list_and_its_page(client):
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

    listing = client.get("/")
    assert "Loose tile by the lift" in listing.text
    assert "1 open" in listing.text


def test_blank_title_is_rejected_and_nothing_is_saved(client):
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


def test_request_can_be_closed_and_reopened(client):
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
    url = created.headers["location"]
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
    response = client.get("/requests/9999")
    assert response.status_code == 404


def test_seeded_desk_lists_the_team_and_six_requests(tmp_path):
    app = create_app(tmp_path / "seeded.db", seed_requests=True)
    with TestClient(app) as client:
        page = client.get("/")
    assert page.status_code == 200
    assert "5 open · 6 on the desk" in page.text
    assert "Alex Morgan" in page.text
    assert "Priya Shah" in page.text
    assert "Sam Okonkwo" in page.text
    for title, _details, _who, _where, _status, _when in REQUESTS:
        assert title in page.text
