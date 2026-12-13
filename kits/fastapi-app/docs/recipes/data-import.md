# Importing an old app's data

When a project moves to this kit from another app (a switch of kits), its data comes along
once: on the new app's first start, from where the old one kept it, which is left as it was.
The import is a migration, so it runs exactly once, before the app serves anything, and
the database records that it ran.

The first start runs every migration at once, on an empty database: no one has signed up
yet. So the import brings the people across first, then their things, each with its owner.
Nothing is dropped because its owner isn't there.

## The old shape, read in the domain

A pydantic model of the old shape, and readers; tested on their own. They're frozen once
they've run on the live data, like the migration that uses them.

```python
"""The old app's data, as it kept it: its accounts in accounts.json, and one JSON file per gadget
in gadgets/, each naming its owner by email. Read once, by the import migration; frozen, like the
shape it reads."""

import json
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, Field


class OldAccount(BaseModel):
    email: str = Field(min_length=3)
    password_hash: str | None = None  # the old app's own kind of hash, if it had passwords


class OldGadget(BaseModel):
    title: str = Field(min_length=1)
    owner: str
    added: datetime | None = None


def accounts(folder: Path) -> list[OldAccount]:
    """Every account the old app had; none if it kept none."""
    path = folder / "accounts.json"
    return (
        [OldAccount.model_validate(a) for a in json.loads(path.read_text())]
        if path.exists()
        else []
    )


def gadgets(folder: Path) -> list[OldGadget]:
    """Every gadget file under `folder`, oldest first; none if there's no such folder."""
    found = [
        OldGadget.model_validate(json.loads(p.read_text()))
        for p in sorted(folder.glob("gadgets/*.json"))
    ]
    return sorted(found, key=lambda g: g.added or datetime.min.replace(tzinfo=UTC))
```

## Where the old data is

A setting, `old_data_path: Path = Path("/app/old-data")`, and in `deploy/compose.yml` the old
app's volume, under its old name, mounted there read-only:

```yaml
services:
  web:
    volumes:
      - data:/app/data
      - library:/app/old-data:ro
volumes:
  data: {}
  library: {}
```

## The migration

`bin/db-migration import the old <things>` makes an empty one after the tables'; fill it in.
It names the tables it writes with `sa.table()`, as they are at that migration (never the
app's table classes, which will change after it). It does nothing where there's no old data:
the tests' databases and a new install.

```python
"""import the old gadgets: once, from the old app's files, when there are any"""

from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

from app.domain.imports import old_gadgets
from app.settings import settings

revision = "d3cc67e75873"
down_revision = "51e47e811c95"
branch_labels = None
depends_on = None

# The tables as they are at this migration, not as the app's classes have them later.
users = sa.table(
    "users",
    sa.column("id", sa.Integer),
    sa.column("email", sa.String),
    sa.column("password_hash", sa.String),
    sa.column("created_at", sa.DateTime),
)
gadgets = sa.table(
    "gadgets",
    sa.column("name", sa.String),
    sa.column("owner_id", sa.Integer),
    sa.column("created_at", sa.DateTime),
)
UNUSABLE = "!"  # a hash no password matches: see the data-import recipe, "Their passwords"


def _utc(moment: datetime | None) -> datetime:
    return (moment or datetime.now(UTC)).astimezone(UTC).replace(tzinfo=None)


def upgrade() -> None:
    folder = settings().old_data_path
    accounts, things = old_gadgets.accounts(folder), old_gadgets.gadgets(folder)
    if not accounts and not things:  # a database the old app never had (the tests', a new install)
        return
    # Everyone first, so every thing has its owner: the app's first start runs every migration
    # at once, before anyone could sign up.
    hashes = {a.email.strip().lower(): a.password_hash for a in accounts}
    for g in things:
        hashes.setdefault(g.owner.strip().lower(), None)
    op.bulk_insert(
        users,
        [
            {
                "email": email,
                "password_hash": f"old${h}" if h else UNUSABLE,
                "created_at": _utc(None),
            }
            for email, h in hashes.items()
        ],
    )
    connection = op.get_bind()
    owners = {email: id_ for id_, email in connection.execute(sa.select(users.c.id, users.c.email))}
    op.bulk_insert(
        gadgets,
        [
            {
                "name": g.title,
                "owner_id": owners[g.owner.strip().lower()],
                "created_at": _utc(g.added),
            }
            for g in things
        ],
    )


def downgrade() -> None:
    pass  # the old files are where they were
```

If a clash with main moves it (`bin/db-remake`), it moves as it is: nothing is made again.

## Their passwords

The old app's password hashes come across as they were, marked `old$`, which the kit's
`passwords.matches` matches to no password; someone the old data names without an account
gets `!`, which matches none either. Neither can sign in yet, and sign-up refuses their
email, so no one else can take their account. Decide in the switch's spec how they get in:

- **The old app had passwords:** add its kind of hash to `app/auth/passwords.py`'s
  `matches` (the `old$` ones checked its way), and in `users.find`, on a match, save the
  password again with `passwords.hashed`, so each moves to scrypt as they sign in.
- **It had none, or kept them so they can't be checked:** they need a way to prove who
  they are, such as a link sent by email. That's a feature of its own, in the spec.

## Tests

The readers on sample files, and the migration as the first start runs it, all at once on an
empty database:

```python
import json
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.engine import engine_at, migrate
from app.db.tables.gadgets import GadgetRow
from app.db.tables.users import UserRow
from app.domain.imports import old_gadgets
from app.settings import settings


def old_app(folder: Path) -> Path:
    (folder / "gadgets").mkdir(parents=True)
    (folder / "accounts.json").write_text(
        json.dumps([{"email": "Sam@example.com", "password_hash": "x1"}])
    )
    things = [
        ("Lamp", "Sam@example.com", "2026-01-02T10:00:00Z"),
        ("Kettle", "kim@example.com", None),
    ]
    for n, (title, owner, added) in enumerate(things):
        data = {"title": title, "owner": owner, "added": added}
        (folder / "gadgets" / f"{n}.json").write_text(json.dumps(data))
    return folder


def test_reads_the_old_shape(tmp_path: Path) -> None:
    folder = old_app(tmp_path)
    assert [g.title for g in old_gadgets.gadgets(folder)] == ["Kettle", "Lamp"]
    assert [a.email for a in old_gadgets.accounts(folder)] == ["Sam@example.com"]
    assert old_gadgets.gadgets(tmp_path / "nowhere") == []
    assert old_gadgets.accounts(tmp_path / "nowhere") == []


def test_the_first_start_takes_everything_in_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings(), "old_data_path", old_app(tmp_path / "old"))
    path = tmp_path / "app.db"
    migrate(path)  # as the app's first start does: every migration at once, on an empty database
    with Session(engine_at(path)) as db:
        people = dict(db.execute(select(UserRow.email, UserRow.password_hash)).all())
        assert people == {"sam@example.com": "old$x1", "kim@example.com": "!"}
        owned = db.execute(select(GadgetRow.name, UserRow.email).join(UserRow)).all()
        assert sorted(owned) == [("Kettle", "kim@example.com"), ("Lamp", "sam@example.com")]
    migrate(path)  # and never again
    with Session(engine_at(path)) as db:
        assert len(db.scalars(select(GadgetRow.id)).all()) == 2
```

Then try it on a copy of the live data before it ships: the preview of a switch has it.
