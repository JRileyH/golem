"""Who's signed in, for routes: `user: CurrentUser` (None if no one), or `user: SignedIn`, which
sends anyone else to sign in. Either keeps them in request.state.user, for the layout."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response

from app import web
from app.db.engine import DbSession
from app.models import sessions, users


def cookie(request: Request) -> str:
    """The session cookie's name. Over https it's `__Host-`: only this site can set it, so a
    site beside it (another app on the same domain) can't sign someone in as someone else."""
    return "__Host-session" if request.url.scheme == "https" else "session"


def current_user(request: Request, session: DbSession) -> users.User | None:
    token = request.cookies.get(cookie(request))
    user = None if token is None else sessions.user(session, token)
    request.state.user = user
    return user


CurrentUser = Annotated[users.User | None, Depends(current_user)]


def signed_in(request: Request, user: CurrentUser) -> users.User:
    if user is None:
        signin = request.app.url_path_for("signin")
        if web.is_htmx(request):  # htmx would put the sign-in page in the part: go there instead
            raise HTTPException(status_code=401, headers={"HX-Redirect": signin})
        raise HTTPException(status_code=303, headers={"Location": signin})
    return user


SignedIn = Annotated[users.User, Depends(signed_in)]


def keep(request: Request, response: Response, token: str) -> None:
    """Sets the session's cookie: only for this site, never read by scripts."""
    response.set_cookie(
        cookie(request),
        token,
        max_age=int(sessions.LASTS.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
    )


def forget(request: Request, response: Response) -> None:
    response.delete_cookie(
        cookie(request), httponly=True, samesite="lax", secure=request.url.scheme == "https"
    )
