# Background work

Work that shouldn't keep someone waiting, or that must happen even if the app restarts.

## Small and can be lost: BackgroundTasks

FastAPI runs it after the response is sent, in the same process. It gets no request and no
session: open one.

```python
from fastapi import BackgroundTasks

from app.db.engine import new_session


def welcome(user_id: int) -> None:
    with new_session() as session:
        ...  # through models


@router.post("/signup", name="signup_send")
def signup(request: Request, session: DbSession, form: web.FormFields, tasks: BackgroundTasks) -> Response:
    ...
    tasks.add_task(welcome, user.id)
```

It's lost if the app stops first. For anything that matters, a job.

## Durable: a jobs table and a worker

A worker (`app/workers/<name>.py`, its `work(stop)`) runs in a thread from the app's start
to its stop. A route queues a job; the worker does it, once, retrying a few times. A job the
app was in the middle of when it stopped (a deploy, a crash) is taken back when the worker
starts again, and tried again if it has tries left: a job must be safe to do twice.

```python
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, now


class JobRow(Base):
    """Work to do outside a request, done by app/workers/jobs.py: queued, then done or failed."""

    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(50))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    state: Mapped[str] = mapped_column(String(10), default="queued", index=True)
    tries: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None]
    run_after: Mapped[datetime] = mapped_column(default=now)
    created_at: Mapped[datetime] = mapped_column(default=now)
```

```python
"""Jobs: work queued in a request and done by the jobs worker, each once, retried a few times."""

from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.tables.jobs import JobRow

TRIES = 3


class Job(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    payload: dict[str, Any]
    state: str
    tries: int
    error: str | None


def queue(session: Session, kind: str, payload: dict[str, Any]) -> Job:
    row = JobRow(kind=kind, payload=payload)
    session.add(row)
    session.commit()
    return Job.model_validate(row)


def claim(session: Session) -> Job | None:
    """The oldest job that's due, marked running so no other worker takes it."""
    due = select(JobRow.id).where(JobRow.state == "queued", JobRow.run_after <= datetime.now(UTC))
    job_id = session.scalar(due.order_by(JobRow.id).limit(1))
    if job_id is None:
        return None
    taken = session.scalar(
        update(JobRow)
        .where(JobRow.id == job_id, JobRow.state == "queued")
        .values(state="running", tries=JobRow.tries + 1)
        .returning(JobRow.id)
    )
    session.commit()
    if taken is None:  # another worker took it first
        return claim(session)
    return Job.model_validate(session.get(JobRow, job_id))


def done(session: Session, job_id: int) -> None:
    session.execute(update(JobRow).where(JobRow.id == job_id).values(state="done", error=None))
    session.commit()


def failed(session: Session, job: Job, error: str) -> None:
    """Back in the queue for a later try, or failed for good after TRIES."""
    again = job.tries < TRIES
    later = datetime.now(UTC) + timedelta(minutes=job.tries**2)
    values = {"state": "queued" if again else "failed", "error": error[:2000], "run_after": later}
    session.execute(update(JobRow).where(JobRow.id == job.id).values(**values))
    session.commit()


def take_back(session: Session) -> int:
    """Jobs left running when the app last stopped (a deploy, a crash): back in the queue, or
    failed if that was their last try. Only for the worker's start, when it runs none."""
    left = (JobRow.state == "running",)
    again = session.execute(
        update(JobRow)
        .where(*left, JobRow.tries < TRIES)
        .values(state="queued")
        .returning(JobRow.id)
    ).all()
    session.execute(
        update(JobRow)
        .where(*left)
        .values(state="failed", error="Stopped while running, too often.")
    )
    session.commit()
    return len(again)


def get(session: Session, job_id: int) -> Job | None:
    row = session.get(JobRow, job_id)
    return None if row is None else Job.model_validate(row)
```

```python
"""The jobs worker: does each queued job (app/models/jobs.py) with its kind's handler."""

import logging
from collections.abc import Callable
from threading import Event
from typing import Any

from app.db.engine import Db, new_session
from app.models import gadgets, jobs

log = logging.getLogger(__name__)


def tally(session: Db, payload: dict[str, Any]) -> None:
    """An example handler: counts someone's gadgets (a real one sends an email, makes a PDF)."""
    count = len(gadgets.listed(session, int(payload["owner_id"]), size=1000).items)
    log.info("owner %s has %s gadgets", payload["owner_id"], count)


HANDLERS: dict[str, Callable[[Db, dict[str, Any]], None]] = {"tally": tally}


def run_due(session: Db) -> int:
    """Does every job that's due; how many it did."""
    count = 0
    while (job := jobs.claim(session)) is not None:
        count += 1
        try:
            HANDLERS[job.kind](session, job.payload)
        except Exception as e:
            log.exception("job %s (%s) failed", job.id, job.kind)
            session.rollback()
            jobs.failed(session, job, repr(e))
        else:
            jobs.done(session, job.id)
    return count


def work(stop: Event) -> None:
    with new_session() as session:
        if taken := jobs.take_back(session):
            log.info("%s job(s) left running when the app stopped are queued again", taken)
    while not stop.wait(2):
        try:
            with new_session() as session:
                run_due(session)
        except Exception:
            log.exception("the jobs worker's round failed; it carries on")
```

A route queues one: `jobs.queue(session, "tally", {"owner_id": user.id})`. Then
`bin/db-migration jobs`.

## Tests

A worker's test runs its round on the test's database, never its thread:

```python
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.models import jobs, users
from app.workers import jobs as worker


def test_does_each_due_job_once(db: Session, owner: users.User) -> None:
    job = jobs.queue(db, "tally", {"owner_id": owner.id})
    assert worker.run_due(db) == 1
    assert worker.run_due(db) == 0
    done = jobs.get(db, job.id)
    assert done is not None
    assert done.state == "done"


def test_a_failing_job_is_tried_again_later_then_fails(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(session: Session, payload: dict[str, Any]) -> None:
        raise RuntimeError("no")

    monkeypatch.setitem(worker.HANDLERS, "broken", broken)
    job = jobs.queue(db, "broken", {})
    assert worker.run_due(db) == 1
    again = jobs.get(db, job.id)
    assert again is not None
    assert (again.state, again.tries) == ("queued", 1)
    assert worker.run_due(db) == 0  # not due yet


def test_a_job_left_running_by_a_stop_is_taken_back(db: Session, owner: users.User) -> None:
    job = jobs.queue(db, "tally", {"owner_id": owner.id})
    assert jobs.claim(db) is not None  # then the app stopped, mid-job
    assert jobs.take_back(db) == 1
    assert worker.run_due(db) == 1
    done = jobs.get(db, job.id)
    assert done is not None
    assert (done.state, done.tries) == ("done", 2)
```
