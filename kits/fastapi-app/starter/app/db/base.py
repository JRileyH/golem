"""Every table's base (a kit file). Tables are classes in app/db/tables/, one a file, named
`<Thing>Row`; models (app/models/) are the only code that uses them."""

import importlib
import pkgutil
from datetime import UTC, datetime
from typing import ClassVar

from sqlalchemy import DateTime, Dialect
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator[datetime]):
    """A moment, kept in UTC: what goes in must say its timezone, and what comes out does."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("a datetime without a timezone: use datetime.now(UTC)")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC)


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[type, type]] = {datetime: UTCDateTime}


def import_tables() -> None:
    """Every table in app/db/tables/, so the migrations see them all."""
    from app.db import tables

    for module in pkgutil.iter_modules(tables.__path__):
        importlib.import_module(f"{tables.__name__}.{module.name}")


def now() -> datetime:
    return datetime.now(UTC)
