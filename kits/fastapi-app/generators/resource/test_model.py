import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.models import {{plural.snake}}

# KIT-TODO: what a {{name.words}} needs, beside its name.
GIVEN = {"name": "First"}


def make(db: Session, **changes: str) -> {{plural.snake}}.{{name.pascal}}:
    return {{plural.snake}}.create(db, {{plural.snake}}.New{{name.pascal}}(**{**GIVEN, **changes}))


def test_lists_newest_first(db: Session) -> None:
    make(db, name="First")
    make(db, name="Second")
    assert [x.name for x in {{plural.snake}}.listed(db)] == ["Second", "First"]


def test_gets_one(db: Session) -> None:
    made = make(db)
    assert {{plural.snake}}.get(db, made.id) == made
    assert {{plural.snake}}.get(db, made.id + 1) is None


def test_changes_one(db: Session) -> None:
    made = make(db)
    changed = {{plural.snake}}.New{{name.pascal}}(**{**GIVEN, "name": "Changed"})
    assert ({{plural.snake}}.update(db, made.id, changed) or made).name == "Changed"


def test_deletes_one(db: Session) -> None:
    made = make(db)
    assert {{plural.snake}}.delete(db, made.id)
    assert {{plural.snake}}.get(db, made.id) is None


def test_refuses_an_empty_name() -> None:
    with pytest.raises(ValidationError):
        {{plural.snake}}.New{{name.pascal}}(**{**GIVEN, "name": "  "})
