from datetime import UTC, datetime, timedelta

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.db.tables.sessions import SessionRow
from app.models import sessions, users


def sam(db: Session) -> users.User:
    made = users.create(db, users.SignUp(email="sam@example.com", password="a long password"))
    assert made is not None
    return made


def test_a_session_is_its_user_until_it_ends(db: Session) -> None:
    user = sam(db)
    token = sessions.start(db, user.id)
    assert sessions.user(db, token) == user
    sessions.end(db, token)
    assert sessions.user(db, token) is None


def test_an_expired_session_is_no_one(db: Session) -> None:
    token = sessions.start(db, sam(db).id)
    db.execute(update(SessionRow).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()
    assert sessions.user(db, token) is None
