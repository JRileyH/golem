from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse

from app import web
from app.auth.current import cookie, forget, keep
from app.db.engine import DbSession
from app.models import sessions, users

router = APIRouter(include_in_schema=False)  # pages, not the API

TAKEN = "There's an account with that email already: sign in instead."
NO_MATCH = "That email and password don't match an account."
WAIT = "Too many wrong passwords for that account: try again in a quarter of an hour."


@router.get("/signup", name="signup")
def signup_page(request: Request) -> HTMLResponse:
    return web.render(request, "accounts/signup.html", {"form": {}, "errors": {}})


@router.post("/signup", name="signup_send")
def signup(request: Request, session: DbSession, form: web.FormFields) -> Response:
    sign_up, errors = web.check(users.SignUp, form)
    user = None if sign_up is None else users.create(session, sign_up)
    if sign_up is not None and user is None:
        errors = {"email": TAKEN}
    if user is None:
        context = {"form": {"email": form.get("email", "")}, "errors": errors}
        return web.render(request, "accounts/signup.html", context, status=422)
    response = web.redirect(request, "home")
    keep(request, response, sessions.start(session, user.id))
    return response


@router.get("/signin", name="signin")
def signin_page(request: Request) -> HTMLResponse:
    return web.render(request, "accounts/signin.html", {"form": {}, "errors": {}})


@router.post("/signin", name="signin_send")
def signin(request: Request, session: DbSession, form: web.FormFields) -> Response:
    sign_in, errors = web.check(users.SignIn, form)
    if sign_in is not None and users.waiting(session, sign_in.email):
        context = {"form": {"email": sign_in.email}, "errors": {"form": WAIT}}
        return web.render(request, "accounts/signin.html", context, status=429)
    user = None if sign_in is None else users.find(session, sign_in)
    if user is None:
        context = {"form": {"email": form.get("email", "")}, "errors": errors or {"form": NO_MATCH}}
        return web.render(request, "accounts/signin.html", context, status=422)
    response = web.redirect(request, "home")
    keep(request, response, sessions.start(session, user.id))
    return response


@router.post("/signout", name="signout")
def signout(request: Request, session: DbSession) -> Response:
    if token := request.cookies.get(cookie(request)):
        sessions.end(session, token)
    response = web.redirect(request, "home")
    forget(request, response)
    return response
