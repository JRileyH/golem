"""Accounts: who someone is, what signing up needs, and finding them by their email and password."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import passwords
from app.db.tables.users import UserRow

EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
TRIES = 10  # wrong passwords in a row before an account waits
WAIT = timedelta(minutes=15)

# An email as people type it: spaces around it and capitals don't make it another one.
Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=320)]


class User(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    created_at: datetime


class SignUp(BaseModel):
    email: Email = Field(pattern=EMAIL)
    password: str = Field(min_length=10, max_length=200)  # as typed: spaces are part of it


class SignIn(BaseModel):
    email: Email = Field(min_length=1)
    password: str = Field(min_length=1, max_length=200)


def create(session: Session, sign_up: SignUp) -> User | None:
    """The new account, or None if there's one with that email already."""
    if session.scalar(select(UserRow.id).where(UserRow.email == sign_up.email)) is not None:
        return None
    row = UserRow(email=sign_up.email, password_hash=passwords.hashed(sign_up.password))
    session.add(row)
    session.commit()
    return User.model_validate(row)


def waiting(session: Session, email: str) -> bool:
    """Whether the account has had TRIES wrong passwords in a row, and must wait before more."""
    until = session.scalar(select(UserRow.locked_until).where(UserRow.email == email.lower()))
    return until is not None and until > datetime.now(UTC)


def find(session: Session, sign_in: SignIn) -> User | None:
    """The account with that email and password, or None. A wrong password counts toward the
    account's TRIES; an email no one has takes as long to answer as one someone has."""
    row = session.scalar(select(UserRow).where(UserRow.email == sign_in.email))
    if row is None:
        passwords.waste_time(sign_in.password)
        return None
    if not passwords.matches(sign_in.password, row.password_hash):
        row.failed_signins += 1
        if row.failed_signins >= TRIES:
            row.failed_signins, row.locked_until = 0, datetime.now(UTC) + WAIT
        session.commit()
        return None
    if row.failed_signins:
        row.failed_signins = 0
        session.commit()
    return User.model_validate(row)


def get(session: Session, user_id: int) -> User | None:
    row = session.get(UserRow, user_id)
    return None if row is None else User.model_validate(row)
