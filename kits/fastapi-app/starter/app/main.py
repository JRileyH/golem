"""The app (a kit file): every router in app/routes/, every worker in app/workers/, the static
files, the checks every request passes, error pages, and the health check. Add pages as routers
in app/routes/ and long-running work as workers in app/workers/: they're found."""

import importlib
import logging
import pkgutil
import threading
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from app import routes, web, workers
from app.db.engine import migrate
from app.settings import SITE_NAME, settings

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
    migrate(settings().database_path)
    stop = threading.Event()
    threads = [
        threading.Thread(target=work, args=(stop,), name=name, daemon=True)
        for name, work in _workers()
    ]
    for thread in threads:
        thread.start()
    yield
    stop.set()
    for thread in threads:
        thread.join(timeout=10)


def _workers() -> list[tuple[str, Callable[[threading.Event], None]]]:
    """Each app/workers/<name>.py's `work(stop)`: run in a thread from the app's start until
    `stop` is set, as it stops."""
    found = []
    for module in pkgutil.iter_modules(workers.__path__):
        found.append(
            (module.name, importlib.import_module(f"{workers.__name__}.{module.name}").work)
        )
    return found


app = FastAPI(
    title=SITE_NAME,
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
)
app.add_middleware(web.LimitBody)
app.mount("/static", StaticFiles(directory=web.STATIC), name="static")
for found in pkgutil.iter_modules(routes.__path__):
    app.include_router(importlib.import_module(f"{routes.__name__}.{found.name}").router)


@app.middleware("http")
async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    if request.method not in web.SAFE_METHODS and not web.same_origin(request):
        return PlainTextResponse("A change from another site, refused.", status_code=403)
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    # Only this site may show its pages in a frame: no other site can put its buttons under yours.
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Content-Security-Policy", "frame-ancestors 'self'")
    return response


@app.api_route("/healthz", methods=["GET", "HEAD"], include_in_schema=False)
def healthz() -> dict[str, str]:
    return {"status": "ok"}


def _wants_page(request: Request) -> bool:
    return not request.url.path.startswith("/api/") and "text/html" in request.headers.get(
        "Accept", "text/html"
    )


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException) -> Response:
    if 300 <= exc.status_code < 400:  # a redirect raised from a dependency (to sign in, say)
        return Response(status_code=exc.status_code, headers=exc.headers)
    if not _wants_page(request):
        return JSONResponse(
            {"detail": exc.detail}, status_code=exc.status_code, headers=exc.headers
        )
    response = web.render(
        request,
        "errors/error.html",
        {"status": exc.status_code, "detail": exc.detail},
        status=exc.status_code,
    )
    response.headers.update(exc.headers or {})
    return response


@app.exception_handler(RequestValidationError)
async def bad_address(request: Request, exc: RequestValidationError) -> Response:
    """A page's address or query that isn't one it takes (/things/abc): a page, not JSON."""
    if not _wants_page(request):
        return await request_validation_exception_handler(request, exc)
    path = any(error["loc"][:1] == ("path",) for error in exc.errors())
    status, detail = (404, "There's no such page.") if path else (400, "That address isn't right.")
    return web.render(
        request, "errors/error.html", {"status": status, "detail": detail}, status=status
    )


@app.exception_handler(Exception)
async def server_error(request: Request, exc: Exception) -> Response:
    log.exception("%s %s failed", request.method, request.url.path, exc_info=exc)
    if not _wants_page(request):
        return JSONResponse({"detail": "Something went wrong on our side."}, status_code=500)
    return web.render(
        request,
        "errors/error.html",
        {"status": 500, "detail": "Something went wrong on our side."},
        status=500,
    )
