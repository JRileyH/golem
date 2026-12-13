import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.models import notes


def test_lists_newest_first(db: Session) -> None:
    notes.create(db, notes.NewNote(text="first"))
    notes.create(db, notes.NewNote(text="second"))
    assert [n.text for n in notes.listed(db)] == ["second", "first"]


def test_a_new_note_is_trimmed_and_not_empty() -> None:
    assert notes.NewNote(text="  milk  ").text == "milk"
    with pytest.raises(ValidationError):
        notes.NewNote(text="   ")
