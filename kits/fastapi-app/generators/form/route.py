from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from app import web
from app.db.engine import DbSession

router = APIRouter(include_in_schema=False)  # pages, not the API


class {{name.pascal}}Form(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    # KIT-TODO: the form's fields, each checked (min_length, max_length, ge, a pattern).
    name: str = Field(min_length=1, max_length=200)


@router.get("/{{name}}", name="{{name.snake}}")
def show(request: Request) -> HTMLResponse:
    return web.render(request, "{{name.snake}}/index.html", {"form": {}, "errors": {}})


@router.post("/{{name}}", name="{{name.snake}}_send")
def send(request: Request, session: DbSession, form: web.FormFields) -> Response:
    sent, errors = web.check({{name.pascal}}Form, form)
    if sent is None:
        context = {"form": form, "errors": errors}
        page, part = "{{name.snake}}/index.html", "{{name.snake}}/_form.html"
        return web.render(request, page, context, part=part, status=422)
    # KIT-TODO: what sending it does, through a model: things.create(session, sent).
    if web.is_htmx(request):
        context = {"form": {}, "errors": {}, "done": True}
        return web.render(request, "{{name.snake}}/_form.html", context)
    return web.redirect(request, "{{name.snake}}")
