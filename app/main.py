"""HTTP pages for the facilities desk."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.db import (
    connect,
    create_request,
    get_request,
    init_db,
    list_requests,
    list_staff,
    set_assignee,
    set_status,
    add_request_note,
    list_request_notes,
)

BASE_DIR = Path(__file__).resolve().parent
STATUSES = {"open", "closed"}
LIMITS = {
    "title": 120,
    "details": 2000,
    "requester_name": 80,
    "location": 80,
}
FIELD_LABELS = {
    "title": "Title",
    "details": "Details",
    "requester_name": "Asked by",
    "location": "Location",
}


def create_app(
    db_path: str | Path | None = None,
    *,
    seed_requests: bool = True,
) -> FastAPI:
    if db_path is None:
        path = Path(os.environ.get("PORTER_DB", BASE_DIR.parent / "data" / "porter.db"))
    else:
        path = Path(db_path)
    init_db(path, seed_requests=seed_requests)

    app = FastAPI(title="Porter")
    app.state.db_path = path
    templates = Jinja2Templates(directory=BASE_DIR / "templates")
    templates.env.filters["format_when"] = _format_when
    app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

    def db():
        return connect(path)

    @app.get("/healthz")
    def healthz():
        """Report that the HTTP application is ready to serve requests."""
        return {"status": "ok"}

    @app.get("/")
    def home(request: Request):
        """Render requests with their owners and the facilities desk team."""
        with db() as conn:
            requests = list_requests(conn)
            staff = list_staff(conn)
        open_count = sum(1 for item in requests if item["status"] == "open")
        return templates.TemplateResponse(
            request,
            "list.html",
            {
                "requests": requests,
                "staff": staff,
                "open_count": open_count,
            },
        )

    @app.get("/requests/new")
    def new_request_form(request: Request):
        return templates.TemplateResponse(
            request,
            "new.html",
            {"errors": [], "form": _blank_form()},
        )

    @app.post("/requests")
    def post_request(
        request: Request,
        title: str = Form(""),
        details: str = Form(""),
        requester_name: str = Form(""),
        location: str = Form(""),
    ):
        form = {
            "title": title,
            "details": details,
            "requester_name": requester_name,
            "location": location,
        }
        cleaned, errors = _validate(form)
        if errors:
            return templates.TemplateResponse(
                request,
                "new.html",
                {"errors": errors, "form": form},
                status_code=400,
            )
        with db() as conn:
            request_id = create_request(conn, **cleaned)
        return RedirectResponse(f"/requests/{request_id}", status_code=303)

    @app.get("/requests/{request_id}")
    def request_detail(request: Request, request_id: int):
        """Render a request with its assignment controls and chronological notes."""
        with db() as conn:
            item = get_request(conn, request_id)
            if item is None:
                raise HTTPException(status_code=404, detail="That request is not on the desk.")
            item["notes"] = list_request_notes(conn, request_id)
            staff = list_staff(conn)
        return templates.TemplateResponse(
            request,
            "detail.html",
            {"item": item, "staff": staff, "errors": []},
        )

    @app.post("/requests/{request_id}/assignment")
    def request_assignment(request_id: int, assignee_id: str = Form("")):
        """Set or clear the assigned desk-team member for a request."""
        with db() as conn:
            item = get_request(conn, request_id)
            if item is None:
                raise HTTPException(status_code=404, detail="That request is not on the desk.")
            if assignee_id == "":
                selected_id = None
            else:
                try:
                    selected_id = int(assignee_id)
                except ValueError as exc:
                    raise HTTPException(status_code=400, detail="Choose a listed desk-team member.") from exc
                if selected_id not in {person["id"] for person in list_staff(conn)}:
                    raise HTTPException(status_code=400, detail="Choose a listed desk-team member.")
            set_assignee(conn, request_id, selected_id)
        return RedirectResponse(f"/requests/{request_id}", status_code=303)

    @app.post("/requests/{request_id}/notes")
    def request_note(
        request_id: int,
        author_name: str = Form(""),
        body: str = Form(""),
    ):
        """Validate and append an authored note to an existing request."""
        author = " ".join(author_name.split())
        note_body = body.strip()
        if not author or len(author) > 80:
            raise HTTPException(status_code=400, detail="Writer name is required and must be 80 characters or fewer.")
        if not note_body or len(note_body) > 2000:
            raise HTTPException(status_code=400, detail="Note text is required and must be 2000 characters or fewer.")
        with db() as conn:
            item = get_request(conn, request_id)
            if item is None:
                raise HTTPException(status_code=404, detail="That request is not on the desk.")
            add_request_note(conn, request_id, author, note_body)
        return RedirectResponse(f"/requests/{request_id}", status_code=303)

    @app.post("/requests/{request_id}/status")
    def request_status(request_id: int, status: str = Form("")):
        if status not in STATUSES:
            raise HTTPException(status_code=400, detail="Status must be open or closed.")
        with db() as conn:
            item = get_request(conn, request_id)
            if item is None:
                raise HTTPException(status_code=404, detail="That request is not on the desk.")
            set_status(conn, request_id, status)
        return RedirectResponse(f"/requests/{request_id}", status_code=303)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        accept = request.headers.get("accept", "")
        if exc.status_code == 404 and "text/html" in accept:
            return templates.TemplateResponse(
                request,
                "missing.html",
                {"detail": str(exc.detail)},
                status_code=404,
            )
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

    return app


def _blank_form() -> dict[str, str]:
    return {"title": "", "details": "", "requester_name": "", "location": ""}


def _validate(form: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    cleaned: dict[str, str] = {}
    errors: list[str] = []
    for key, label in FIELD_LABELS.items():
        raw = form.get(key, "")
        value = raw.strip() if key == "details" else " ".join(raw.split())
        if not value:
            errors.append(f"{label} is required.")
        elif len(value) > LIMITS[key]:
            errors.append(f"{label} must be {LIMITS[key]} characters or fewer.")
        cleaned[key] = value
    return cleaned, errors


def _format_when(value: str) -> str:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return value
    return parsed.strftime("%d %b %Y").lstrip("0")


app = create_app()
