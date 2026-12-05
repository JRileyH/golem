"""HTTP API. Internal network only; every call but /healthz needs the shared secret.

/delete destroys data and /upgrade rebuilds golem from GitHub (upgrade.py), so they need a
second secret that only golem holds: workers call the API with the first one and never see
the admin secret. The same goes for everything under /github but the status: connecting the
box's GitHub App, and asking for a token or a repo made with it (github_app.py). And for
/images/keep, how many of a project's releases have their images kept (images.py).
"""

from __future__ import annotations

import asyncio
import hmac
from collections.abc import Callable

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from .audit import Audit
from .deploy import Deployer, DeployFailed
from .github_app import GitHubApp, NotConnected
from .source import GitHubError
from .upgrade import Upgrader
from .validate import Rejected

SECRET_HEADER = "X-Deployer-Secret"
ADMIN_SECRET_HEADER = "X-Deployer-Admin-Secret"


def create_app(
    deployer: Deployer,
    audit: Audit,
    secret: str,
    admin_secret: str = "",
    upgrader: Upgrader | None = None,
    github: GitHubApp | None = None,
) -> Starlette:
    # One change at a time: deploys, stops and deletes are serialized.
    lock = asyncio.Lock()

    async def handle(
        request: Request,
        action: str,
        op: Callable[[], dict],
        fields: dict,
        mutates: bool,
        auth: tuple[str, str] = (SECRET_HEADER, secret),
    ) -> JSONResponse:
        header, expected = auth
        if not hmac.compare_digest(request.headers.get(header, "").encode(), expected.encode()):
            audit.write(action, "unauthorized", **fields)
            return JSONResponse({"ok": False, "reasons": [f"missing or wrong {header}"]}, 401)
        try:
            if mutates:
                async with lock:
                    result = await run_in_threadpool(op)
            else:
                result = await run_in_threadpool(op)
        except Rejected as e:
            audit.write(action, "rejected", **fields, reasons=e.reasons)
            return JSONResponse({"ok": False, "reasons": e.reasons, **({"code": e.code} if e.code else {})}, 422)
        except DeployFailed as e:
            audit.write(action, "failed", **fields, error=e.message)
            return JSONResponse({"ok": False, "error": e.message, "logs": e.logs}, 502)
        except NotConnected as e:  # no App, or not installed: golem's to tell from GitHub failing
            audit.write(action, "failed", **fields, error=str(e))
            return JSONResponse({"ok": False, "error": str(e), "connected": False}, 409)
        except GitHubError as e:
            audit.write(action, "failed", **fields, error=str(e))
            return JSONResponse({"ok": False, "error": str(e)}, 502)
        except Exception as e:
            audit.write(action, "error", **fields, error=type(e).__name__)
            return JSONResponse({"ok": False, "error": f"internal error ({type(e).__name__})"}, 500)
        audit.write(action, "ok", **fields)
        return JSONResponse({"ok": True, **result})

    async def body(request: Request, keys: set[str]) -> dict:
        try:
            data = await request.json()
        except ValueError:
            data = None
        if not isinstance(data, dict) or set(data) != keys:
            raise Rejected([f"body must be a JSON object with exactly: {', '.join(sorted(keys))}"])
        return data

    async def deploy(request: Request) -> JSONResponse:
        try:
            data = await body(request, {"slug", "sha"})
        except Rejected as e:
            return await handle(request, "deploy", _raise(e), {}, mutates=True)
        fields = {"slug": _short(data["slug"]), "sha": _short(data["sha"])}
        return await handle(request, "deploy", lambda: deployer.deploy(data["slug"], data["sha"]), fields, mutates=True)

    async def validate(request: Request) -> JSONResponse:
        """A deploy's rules without the deploy: changes nothing, so it takes no lock."""
        try:
            data = await body(request, {"slug", "sha"})
        except Rejected as e:
            return await handle(request, "validate", _raise(e), {}, mutates=False)
        fields = {"slug": _short(data["slug"]), "sha": _short(data["sha"])}
        return await handle(request, "validate", lambda: deployer.validate(data["slug"], data["sha"]), fields, mutates=False)

    async def stop(request: Request) -> JSONResponse:
        try:
            data = await body(request, {"slug"})
        except Rejected as e:
            return await handle(request, "stop", _raise(e), {}, mutates=True)
        return await handle(request, "stop", lambda: deployer.stop(data["slug"]), {"slug": _short(data["slug"])}, mutates=True)

    async def delete(request: Request) -> JSONResponse:
        if not admin_secret:  # never compare against an empty secret
            audit.write("delete", "refused", reason="no admin secret")
            return JSONResponse({"ok": False, "reasons": ["deleting is off: DEPLOYER_ADMIN_SECRET is not set"]}, 403)
        auth = (ADMIN_SECRET_HEADER, admin_secret)
        try:
            data = await body(request, {"slug"})
        except Rejected as e:
            return await handle(request, "delete", _raise(e), {}, mutates=True, auth=auth)
        fields = {"slug": _short(data["slug"])}
        return await handle(request, "delete", lambda: deployer.delete(data["slug"]), fields, mutates=True, auth=auth)

    async def images(request: Request) -> JSONResponse:
        """How many of each project's releases have their images kept, and what the kept images weigh."""
        return await handle(request, "images", deployer.image_usage, {}, mutates=False)

    async def images_keep(request: Request) -> JSONResponse:
        """Set how many are kept. The Architect's to set, so the admin secret: a worker could
        otherwise fill the disk, or have every release but the live one dropped."""
        if not admin_secret:  # never compare against an empty secret
            audit.write("images-keep", "refused", reason="no admin secret")
            return JSONResponse({"ok": False, "reasons": ["images-keep is off: DEPLOYER_ADMIN_SECRET is not set"]}, 403)
        auth = (ADMIN_SECRET_HEADER, admin_secret)
        try:
            data = await body(request, {"keep"})
        except Rejected as e:
            return await handle(request, "images-keep", _raise(e), {}, mutates=True, auth=auth)
        fields = {"keep": _short(data["keep"] if isinstance(data["keep"], int) else str(data["keep"]))}
        return await handle(request, "images-keep", lambda: deployer.images.set_keep(data["keep"]), fields, mutates=True, auth=auth)

    async def variant(request: Request) -> JSONResponse:
        """A PR's commit as one of the project's variants, on a copy of its data (deploy.py)."""
        try:
            data = await body(request, {"slug", "variant", "sha"})
        except Rejected as e:
            return await handle(request, "variant", _raise(e), {}, mutates=True)
        fields = {"slug": _short(data["slug"]), "variant": _short(data["variant"]), "sha": _short(data["sha"])}
        op = lambda: deployer.deploy_variant(data["slug"], data["variant"], data["sha"])  # noqa: E731
        return await handle(request, "variant", op, fields, mutates=True)

    async def variant_stop(request: Request) -> JSONResponse:
        """A variant and its copies of the project's data, gone. Only ever copies: the first secret will do."""
        try:
            data = await body(request, {"slug", "variant"})
        except Rejected as e:
            return await handle(request, "variant-stop", _raise(e), {}, mutates=True)
        fields = {"slug": _short(data["slug"]), "variant": _short(data["variant"])}
        return await handle(request, "variant-stop", lambda: deployer.stop_variant(data["slug"], data["variant"]), fields, mutates=True)

    async def variants(request: Request) -> JSONResponse:
        return await handle(request, "variants", deployer.list_variants, {}, mutates=False)

    async def projects(request: Request) -> JSONResponse:
        return await handle(request, "projects", deployer.projects, {}, mutates=False)

    async def status(request: Request) -> JSONResponse:
        slug = request.query_params.get("slug")
        return await handle(request, "status", lambda: deployer.status(slug), {"slug": _short(slug)}, mutates=False)

    async def logs(request: Request) -> JSONResponse:
        q = request.query_params
        slug, service, tail = q.get("slug"), q.get("service"), q.get("tail")
        fields = {"slug": _short(slug), "service": _short(service)}
        return await handle(request, "logs", lambda: deployer.logs(slug, service, tail), fields, mutates=False)

    async def version(request: Request) -> JSONResponse:
        """golem's own version: what's running, what GitHub has on its channel (fetched if ?fetch=1), the last upgrade."""
        fetch = request.query_params.get("fetch") == "1"
        if upgrader is None:
            return await handle(request, "version", lambda: {"enabled": False, "reason": "no upgrader"}, {}, mutates=False)
        return await handle(request, "version", lambda: upgrader.version(fetch), {"fetch": fetch}, mutates=fetch)

    async def upgrade(request: Request) -> JSONResponse:
        if not admin_secret or upgrader is None:  # never compare against an empty secret
            audit.write("upgrade", "refused", reason="no admin secret")
            return JSONResponse({"ok": False, "reasons": ["upgrading is off: DEPLOYER_ADMIN_SECRET is not set"]}, 403)
        return await handle(request, "upgrade", upgrader.upgrade, {}, mutates=True, auth=(ADMIN_SECRET_HEADER, admin_secret))

    async def github_status(request: Request) -> JSONResponse:
        """Whether the box's App is connected and installed, and what it lacks. Nothing secret: the first secret will do."""
        if github is None:
            return await handle(request, "github", lambda: {"enabled": False, "connected": False}, {}, mutates=False)
        fresh = request.query_params.get("fresh") == "1"
        return await handle(request, "github", lambda: {"enabled": True, **github.status(fresh)}, {}, mutates=False)

    async def github_call(request: Request, action: str, keys: set[str], op: Callable[[dict], dict], logged: tuple[str, ...] = ()) -> JSONResponse:
        """One of the App's calls: the admin secret, an exact body, and an audit line that never
        holds the code, a token or the key (only the fields named in `logged`). None takes the
        deploy lock: a token must never wait behind a deploy, and the App has a lock of its own."""
        if not admin_secret or github is None:  # never compare against an empty secret
            reason = "GitHub is off in local mode" if github is None else "DEPLOYER_ADMIN_SECRET is not set"
            audit.write(action, "refused", reason=reason)
            return JSONResponse({"ok": False, "reasons": [f"{action} is off: {reason}"]}, 403)
        auth = (ADMIN_SECRET_HEADER, admin_secret)
        try:
            data = await body(request, keys) if keys else {}
        except Rejected as e:
            return await handle(request, action, _raise(e), {}, mutates=False, auth=auth)
        fields = {key: _short(data[key]) for key in logged}
        return await handle(request, action, lambda: op(data), fields, mutates=False, auth=auth)

    async def github_connect(request: Request) -> JSONResponse:
        return await github_call(request, "github-connect", {"code"}, lambda d: github.connect(d["code"]))

    async def github_disconnect(request: Request) -> JSONResponse:
        return await github_call(request, "github-disconnect", set(), lambda d: github.disconnect())

    async def github_token(request: Request) -> JSONResponse:
        op = lambda d: github.token(d["slug"], d["access"])  # noqa: E731
        return await github_call(request, "github-token", {"slug", "access"}, op, logged=("slug", "access"))

    async def github_repo(request: Request) -> JSONResponse:
        op = lambda d: github.create_repo(d["slug"], d["description"])  # noqa: E731
        return await github_call(request, "github-repo", {"slug", "description"}, op, logged=("slug",))

    async def healthz(request: Request) -> JSONResponse:
        return JSONResponse({"ok": True})

    return Starlette(
        routes=[
            Route("/deploy", deploy, methods=["POST"]),
            Route("/validate", validate, methods=["POST"]),
            Route("/stop", stop, methods=["POST"]),
            Route("/delete", delete, methods=["POST"]),
            Route("/projects", projects, methods=["GET"]),
            Route("/variant", variant, methods=["POST"]),
            Route("/variant/stop", variant_stop, methods=["POST"]),
            Route("/variants", variants, methods=["GET"]),
            Route("/status", status, methods=["GET"]),
            Route("/images", images, methods=["GET"]),
            Route("/images/keep", images_keep, methods=["POST"]),
            Route("/logs", logs, methods=["GET"]),
            Route("/version", version, methods=["GET"]),
            Route("/upgrade", upgrade, methods=["POST"]),
            Route("/github", github_status, methods=["GET"]),
            Route("/github/connect", github_connect, methods=["POST"]),
            Route("/github/disconnect", github_disconnect, methods=["POST"]),
            Route("/github/token", github_token, methods=["POST"]),
            Route("/github/repo", github_repo, methods=["POST"]),
            Route("/healthz", healthz, methods=["GET"]),
        ]
    )


def _raise(error: Exception) -> Callable[[], dict]:
    def op() -> dict:
        raise error

    return op


def _short(value: object) -> object:
    """Request values go into the audit log as given, but bounded."""
    if isinstance(value, str) and len(value) > 80:
        return value[:80] + "…"
    return value
