"""Pages (a kit file): Jinja templates in app/templates/, static files in app/static/, and the
helpers every route uses to answer a browser and htmx alike."""

import hashlib
from collections.abc import Mapping
from functools import cache
from pathlib import Path
from typing import Annotated, cast, get_origin
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from jinja2 import pass_context
from jinja2.runtime import Context
from pydantic import BaseModel, ValidationError
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.settings import SITE_NAME, settings

APP = Path(__file__).resolve().parent
STATIC = APP / "static"
templates = Jinja2Templates(directory=APP / "templates")
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


@cache
def _hashed(path: str) -> str:
    return hashlib.sha256((STATIC / path).read_bytes()).hexdigest()[:10]


def static(path: str) -> str:
    """A static file's address, with its content's hash: browsers keep it until it changes."""
    return f"/static/{path}?v={_hashed(path)}"


@pass_context
def path(context: Context, name: str, /, **params: object) -> str:
    """A route's address by its name (`path('notes')`): a name that isn't a route fails the page."""
    request: Request = context["request"]
    return str(request.app.url_path_for(name, **{k: str(v) for k, v in params.items()}))


# Jinja's globals are typed by its defaults; what a page may call is ours to add.
cast("dict[str, object]", templates.env.globals).update(
    static=static, path=path, site_name=SITE_NAME
)


def is_htmx(request: Request) -> bool:
    """An htmx request for part of a page: not a boosted link, nor going back to a page htmx no
    longer has, which both want the whole page."""
    headers = request.headers
    return (
        headers.get("HX-Request") == "true"
        and headers.get("HX-Boosted") != "true"
        and headers.get("HX-History-Restore-Request") != "true"
    )


def render(
    request: Request,
    template: str,
    context: Mapping[str, object] | None = None,
    *,
    part: str | None = None,
    status: int = 200,
) -> HTMLResponse:
    """The page `template`; for an htmx request, only `part` (a partial the page includes), with a
    200 so htmx swaps it in even when it shows a form's errors."""
    if part is not None and is_htmx(request):
        response = templates.TemplateResponse(request, part, dict(context or {}))
    else:
        response = templates.TemplateResponse(
            request, template, dict(context or {}), status_code=status
        )
    if part is not None:  # the same address answers with a page or a part: caches keep both
        response.headers["Vary"] = "HX-Request"
    return response


def redirect(request: Request, name: str, /, **params: object) -> RedirectResponse:
    """After a form is saved: on to the page named, as a GET."""
    return RedirectResponse(
        request.app.url_path_for(name, **{k: str(v) for k, v in params.items()}), status_code=303
    )


class Fields(dict[str, str]):
    """A posted form's text fields, by name (the last, for a name sent more than once); `lists`
    has every value of each, for checkboxes and multiple selects."""

    lists: dict[str, list[str]]


async def _form(request: Request) -> Fields:
    form = await request.form()
    fields = Fields((key, value) for key, value in form.items() if isinstance(value, str))
    fields.lists = {}
    for key, value in form.multi_items():
        if isinstance(value, str):
            fields.lists.setdefault(key, []).append(value)
    return fields


FormFields = Annotated[Fields, Depends(_form)]  # a posted form's text fields


def check[M: BaseModel](
    model: type[M], fields: Mapping[str, object]
) -> tuple[M | None, dict[str, str]]:
    """A form's fields as `model`, or the errors to show beside each field (by its name). A field
    the model has as a list gets every value sent for it, and none is an empty list."""
    data = dict(fields)
    lists: dict[str, list[str]] = getattr(fields, "lists", {})
    for name, field in model.model_fields.items():
        if get_origin(field.annotation) in (list, set, frozenset, tuple):
            data[name] = lists.get(name, [])
    try:
        return model.model_validate(data), {}
    except ValidationError as e:
        errors: dict[str, str] = {}
        for error in e.errors():
            errors.setdefault(".".join(str(p) for p in error["loc"]) or "form", error["msg"])
        return None, errors


def same_origin(request: Request) -> bool:
    """Whether a request that changes something came from this site's own pages: the browser
    says where it came from (Origin, or Sec-Fetch-Site), and with SameSite cookies this is the
    defence against cross-site forms. A request no browser sent (an API client, a test) says
    neither, and is let through: what it can do is up to its credentials."""
    origin = request.headers.get("Origin")
    if origin is not None:
        return origin != "null" and urlsplit(origin).netloc == request.headers.get("Host", "")
    return request.headers.get("Sec-Fetch-Site", "same-origin") in ("same-origin", "none")


class LimitBody:
    """Refuses a request whose body is over the settings' `max_body_mb`, before anything keeps
    it (an upload is otherwise written to disk whole before any route sees it)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        most = settings().max_body_mb * 1024 * 1024
        length = dict(scope["headers"]).get(b"content-length", b"")
        if length.isdigit() and int(length) > most:
            response = PlainTextResponse("That's more than this site takes.", status_code=413)
            await response(scope, receive, send)
            return
        seen = 0

        async def counted() -> Message:  # a body sent without its length, counted as it comes
            nonlocal seen
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > most:
                raise HTTPException(status_code=413, detail="That's more than this site takes.")
            return message

        await self.app(scope, counted, send)
