"""How Alembic reaches the database (a kit file): the app's, or the one `migrate` names."""

from pathlib import Path
from typing import Literal

from alembic import context
from alembic.autogenerate.api import AutogenContext

from app.db.base import Base, UTCDateTime, import_tables
from app.db.engine import engine_at
from app.settings import settings


def _render(kind: str, thing: object, _: AutogenContext) -> str | Literal[False]:
    """A migration writes a UTCDateTime as what SQLite keeps: a plain DateTime."""
    if kind == "type" and isinstance(thing, UTCDateTime):
        return "sa.DateTime()"
    return False


import_tables()
path = context.config.attributes.get("database_path") or settings().database_path
with engine_at(Path(path)).connect() as connection:
    # Batch mode: SQLite changes a table's columns by copying the table, which batch does.
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        render_as_batch=True,
        render_item=_render,
    )
    with context.begin_transaction():
        context.run_migrations()
