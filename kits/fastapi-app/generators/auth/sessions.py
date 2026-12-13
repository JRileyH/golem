"""Signed-in browsers: a session starts at sign-in and ends at sign-out, or after LASTS."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.tables.sessions import SessionRow
from app.models import users

LASTS = timedelta(days=30)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start(session: Session, user_id: int) -> str:
    """A new session for the user: its token, for the cookie (only its hash is kept)."""
    token = secrets.token_urlsafe(32)
    expires = datetime.now(UTC) + LASTS
    session.execute(delete(SessionRow).where(SessionRow.expires_at <= datetime.now(UTC)))  # ended
    session.add(SessionRow(token_hash=_hash(token), user_id=user_id, expires_at=expires))
    session.commit()
    return token


def user(session: Session, token: str) -> users.User | None:
    """Who the token's session is for, if it's one that hasn't ended."""
    row = session.scalar(select(SessionRow).where(SessionRow.token_hash == _hash(token)))
    if row is None or row.expires_at <= datetime.now(UTC):
        return None
    return users.get(session, row.user_id)


def end(session: Session, token: str) -> None:
    session.execute(delete(SessionRow).where(SessionRow.token_hash == _hash(token)))
    session.commit()
