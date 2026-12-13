from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app import web
from app.db.engine import DbSession

router = APIRouter(include_in_schema=False)  # pages, not the API


@router.get("/{{name}}", name="{{name.snake}}")
def {{name.snake}}(request: Request, session: DbSession) -> HTMLResponse:
    # KIT-TODO: what the page shows, loaded through a model: things.listed(session).
    context: dict[str, object] = {}
    return web.render(request, "{{name.snake}}/index.html", context)
