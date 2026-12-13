from sqlalchemy.orm import Session

from app.models import users

SAM = users.SignUp(email="Sam@Example.com", password="a long password")


def test_signs_up_once_per_email(db: Session) -> None:
    made = users.create(db, SAM)
    assert made is not None
    assert made.email == "sam@example.com"
    assert users.create(db, SAM) is None


def test_finds_someone_by_their_email_and_password(db: Session) -> None:
    made = users.create(db, SAM)
    found = users.find(db, users.SignIn(email="SAM@example.com", password="a long password"))
    assert found == made
    assert users.find(db, users.SignIn(email="sam@example.com", password="wrong")) is None


def test_a_password_is_as_typed_and_an_email_isnt(db: Session) -> None:
    users.create(db, users.SignUp(email=" Kim@Example.com ", password=" spaced out "))
    assert (
        users.find(db, users.SignIn(email="kim@example.com", password=" spaced out ")) is not None
    )
    assert users.find(db, users.SignIn(email="kim@example.com", password="spaced out")) is None


def test_an_account_waits_after_too_many_wrong_passwords(db: Session) -> None:
    users.create(db, SAM)
    wrong = users.SignIn(email="sam@example.com", password="not it")
    for _ in range(users.TRIES):
        assert not users.waiting(db, "sam@example.com")
        assert users.find(db, wrong) is None
    assert users.waiting(db, "SAM@example.com")
