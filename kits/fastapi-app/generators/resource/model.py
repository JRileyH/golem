"""{{plural.title}}: what one is, what a new one must be, and every way the app reads and changes them."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.tables.{{plural.snake}} import {{name.pascal}}Row


class {{name.pascal}}(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    # KIT-TODO: the same fields as its table's columns.
    name: str
    created_at: datetime


class New{{name.pascal}}(BaseModel):
    """What a new or changed {{name.words}} must be: every way in checks the same."""

    model_config = ConfigDict(str_strip_whitespace=True)

    # KIT-TODO: the fields a person gives, each checked (min_length, max_length, ge, a pattern).
    name: str = Field(min_length=1, max_length=200)


def listed(session: Session) -> list[{{name.pascal}}]:
    newest = ({{name.pascal}}Row.created_at.desc(), {{name.pascal}}Row.id.desc())
    rows = session.scalars(select({{name.pascal}}Row).order_by(*newest))
    return [{{name.pascal}}.model_validate(row) for row in rows]


def get(session: Session, id_: int) -> {{name.pascal}} | None:
    row = session.get({{name.pascal}}Row, id_)
    return None if row is None else {{name.pascal}}.model_validate(row)


def create(session: Session, new: New{{name.pascal}}) -> {{name.pascal}}:
    row = {{name.pascal}}Row(**new.model_dump())
    session.add(row)
    session.commit()
    return {{name.pascal}}.model_validate(row)


def update(session: Session, id_: int, changed: New{{name.pascal}}) -> {{name.pascal}} | None:
    row = session.get({{name.pascal}}Row, id_)
    if row is None:
        return None
    for field, value in changed.model_dump().items():
        setattr(row, field, value)
    session.commit()
    return {{name.pascal}}.model_validate(row)


def delete(session: Session, id_: int) -> bool:
    row = session.get({{name.pascal}}Row, id_)
    if row is None:
        return False
    session.delete(row)
    session.commit()
    return True
