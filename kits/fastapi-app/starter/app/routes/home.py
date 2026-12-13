from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app import web

router = APIRouter(include_in_schema=False)  # a page, not the API


@router.get("/", name="home")
def home(request: Request) -> HTMLResponse:
    return web.render(request, "home/index.html")
