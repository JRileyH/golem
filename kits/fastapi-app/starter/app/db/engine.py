"""The database (a kit file): SQLite at DATABASE_PATH, one session per request, migrated as the
app starts. Routes take the session as `DbSession` and hand it to models."""

from collections.abc import Iterator
from functools import cache
from pathlib import Path
from typing import Annotated

from alembic import command
from alembic.config import Config
from fastapi import Depends
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.orm import Session
from sqlalchemy.pool import ConnectionPoolEntry

from app.settings import settings

ROOT = Path(__file__).resolve().parents[2]


@cache
def engine_at(path: Path) -> Engine:
    """The engine for the database file at `path`: WAL, foreign keys on, waits for a lock."""
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _pragmas(connection: DBAPIConnection, _: ConnectionPoolEntry) -> None:
        cursor = connection.cursor()
        for pragma in (
            "journal_mode=WAL",
            "foreign_keys=ON",
            "busy_timeout=5000",
            "synchronous=NORMAL",
        ):
            cursor.execute(f"PRAGMA {pragma}")
        cursor.close()

    return engine


def sessions(engine: Engine) -> Iterator[Session]:
    with Session(engine, expire_on_commit=False) as session:
        yield session


def get_session() -> Iterator[Session]:
    yield from sessions(engine_at(settings().database_path))


DbSession = Annotated[Session, Depends(get_session)]
Db = Session  # a session's type, for what takes one outside a request (a worker's handlers)


def new_session() -> Session:
    """A session outside a request (a worker's): `with new_session() as session: …`."""
    return Session(engine_at(settings().database_path), expire_on_commit=False)


def migrate(path: Path) -> None:
    """Runs every migration the database at `path` hasn't had."""
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_path"] = path
    command.upgrade(config, "head")
