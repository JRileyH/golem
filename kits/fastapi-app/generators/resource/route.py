from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import HTMLResponse

from app import web
from app.db.engine import DbSession
from app.models import {{plural.snake}}

router = APIRouter(include_in_schema=False)  # pages, not the API

NOT_FOUND = "There's no {{name.words}} with that id."


@router.get("/{{plural}}", name="{{plural.snake}}")
def index(request: Request, session: DbSession) -> HTMLResponse:
    context = {"items": {{plural.snake}}.listed(session), "form": {}, "errors": {}}
    return web.render(request, "{{plural.snake}}/index.html", context)


@router.post("/{{plural}}", name="add_{{name.snake}}")
def add(request: Request, session: DbSession, form: web.FormFields) -> Response:
    new, errors = web.check({{plural.snake}}.New{{name.pascal}}, form)
    if new is None:
        context = {"items": {{plural.snake}}.listed(session), "form": form, "errors": errors}
        page, part = "{{plural.snake}}/index.html", "{{plural.snake}}/_list.html"
        return web.render(request, page, context, part=part, status=422)
    {{plural.snake}}.create(session, new)
    if web.is_htmx(request):
        context = {"items": {{plural.snake}}.listed(session), "form": {}, "errors": {}}
        return web.render(request, "{{plural.snake}}/_list.html", context)
    return web.redirect(request, "{{plural.snake}}")


@router.get("/{{plural}}/{item_id}", name="{{name.snake}}")
def show(request: Request, session: DbSession, item_id: int) -> HTMLResponse:
    item = {{plural.snake}}.get(session, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return web.render(request, "{{plural.snake}}/show.html", {"item": item})


@router.get("/{{plural}}/{item_id}/edit", name="edit_{{name.snake}}")
def edit(request: Request, session: DbSession, item_id: int) -> HTMLResponse:
    item = {{plural.snake}}.get(session, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    context = {"item": item, "form": item.model_dump(), "errors": {}}
    return web.render(request, "{{plural.snake}}/edit.html", context)


@router.post("/{{plural}}/{item_id}/edit", name="save_{{name.snake}}")
def save(request: Request, session: DbSession, item_id: int, form: web.FormFields) -> Response:
    item = {{plural.snake}}.get(session, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    changed, errors = web.check({{plural.snake}}.New{{name.pascal}}, form)
    if changed is None:
        context = {"item": item, "form": form, "errors": errors}
        return web.render(request, "{{plural.snake}}/edit.html", context, status=422)
    {{plural.snake}}.update(session, item_id, changed)
    return web.redirect(request, "{{name.snake}}", item_id=item_id)


@router.post("/{{plural}}/{item_id}/delete", name="delete_{{name.snake}}")
def delete(request: Request, session: DbSession, item_id: int) -> Response:
    if not {{plural.snake}}.delete(session, item_id):
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return web.redirect(request, "{{plural.snake}}")
