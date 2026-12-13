from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse

from app import web
from app.db.engine import DbSession
from app.models import notes

router = APIRouter(include_in_schema=False)  # pages, not the API


@router.get("/notes", name="notes")
def index(request: Request, session: DbSession) -> HTMLResponse:
    return web.render(request, "notes/index.html", {"notes": notes.listed(session)})


@router.post("/notes", name="add_note")
def add(request: Request, session: DbSession, form: web.FormFields) -> Response:
    new, errors = web.check(notes.NewNote, form)
    if new is None:
        context = {"notes": notes.listed(session), "form": form, "errors": errors}
        return web.render(
            request, "notes/index.html", context, part="notes/_notes.html", status=422
        )
    notes.create(session, new)
    if web.is_htmx(request):
        return web.render(request, "notes/_notes.html", {"notes": notes.listed(session)})
    return web.redirect(request, "notes")
