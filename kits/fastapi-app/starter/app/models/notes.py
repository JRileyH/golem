"""Notes: what one is, what a new one must be, and every way the app reads and changes them."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.tables.notes import NoteRow


class Note(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str
    created_at: datetime


class NewNote(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=500)


def listed(session: Session) -> list[Note]:
    rows = session.scalars(select(NoteRow).order_by(NoteRow.created_at.desc(), NoteRow.id.desc()))
    return [Note.model_validate(row) for row in rows]


def create(session: Session, new: NewNote) -> Note:
    row = NoteRow(text=new.text)
    session.add(row)
    session.commit()
    return Note.model_validate(row)
