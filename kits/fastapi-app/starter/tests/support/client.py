"""The tests' database and client (a kit file): each test gets its own database, migrated as
the live one is, and `client` is the app on it.

    def test_adds_a_note(client: TestClient) -> None: ...   # the app, through HTTP
    def test_lists_newest_first(db: Session) -> None: ...   # a model, on a session
"""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.engine import engine_at, get_session, migrate, sessions
from app.main import app


@pytest.fixture(scope="session")
def _migrated(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("migrated") / "app.db"
    migrate(path)
    return path


@pytest.fixture
def engine(_migrated: Path, tmp_path: Path) -> Iterator[Engine]:
    path = tmp_path / "app.db"
    # SQLite's own copy: the migrated database's last writes may still be in its WAL file.
    with closing(sqlite3.connect(_migrated)) as source, closing(sqlite3.connect(path)) as copy:
        source.backup(copy)
    engine = engine_at(path)
    yield engine
    engine.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    yield from sessions(engine)


@pytest.fixture
def client(engine: Engine) -> Iterator[TestClient]:
    def on_this_database() -> Iterator[Session]:
        yield from sessions(engine)

    app.dependency_overrides[get_session] = on_this_database
    try:
        yield TestClient(app, raise_server_exceptions=False)
    finally:
        app.dependency_overrides.clear()
