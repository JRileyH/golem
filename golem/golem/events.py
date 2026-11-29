"""Telling open pages the moment something changed, so they refresh then (Server-Sent Events).

Every change golem makes goes through the store's one SQLite connection, and its count of rows
changed (total_changes) moves with every write, wherever in golem the write came from. So
nothing has to remember to say it changed something, and nothing can forget to. A page is drawn
at a version, this process's start and that count (`version`), and holds a stream open to
/events. The stream sends the version when it opens and again whenever it moves: it looks a few
times a second, at a number in memory, with no query. The page refreshes its parts when the
version isn't the one it has (pages.SCRIPT). Opened again after a drop or a restart, the stream
says at once whether anything changed meanwhile.

What changes without a write isn't announced: a running step's live tail (its log file grows)
and times that pass. The page's own timer is for those.
"""

from __future__ import annotations

import asyncio
import secrets
from collections.abc import AsyncIterator, Callable

from starlette.responses import Response, StreamingResponse

from .store import Store

TICK = 0.25  # seconds between looks at the version
HEARTBEAT = 15.0  # seconds a stream may be quiet before a comment line, so no proxy takes it for dead
RETRY_MS = 3000  # how long a browser waits to open a dropped stream again
MAX_STREAMS = 50  # open at once: past it a page gets a 503 and goes by its timer


class Events:
    def __init__(self, store: Store, tick: float = TICK, heartbeat: float = HEARTBEAT, limit: int = MAX_STREAMS):
        self.store = store
        self.boot = secrets.token_hex(4)  # a restart starts its count again: the version still moves
        self.tick, self.heartbeat, self.limit = tick, heartbeat, limit
        self.open = 0
        # Whether the server is shutting down (__main__ sets it): streams end then, or uvicorn would
        # wait on them, and every restart on Docker's kill.
        self.stopping: Callable[[], bool] = lambda: False

    def version(self) -> str:
        """Where the data is: a page drawn at one version is out of date at another."""
        return f"{self.boot}.{self.store.db.total_changes}"

    def response(self) -> Response:
        if self.open >= self.limit:
            return Response("Too many pages open. They refresh on their own meanwhile.", status_code=503)
        headers = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}  # no proxy may hold events back
        return StreamingResponse(self.stream(), media_type="text/event-stream", headers=headers)

    async def stream(self) -> AsyncIterator[str]:
        self.open += 1
        try:
            yield f"retry: {RETRY_MS}\n\n"
            sent, quiet = None, 0.0
            while not self.stopping():
                if (now := self.version()) != sent:
                    yield f"data: {now}\n\n"
                    sent, quiet = now, 0.0
                elif quiet >= self.heartbeat:
                    yield ": still here\n\n"
                    quiet = 0.0
                await asyncio.sleep(self.tick)
                quiet += self.tick
        finally:
            self.open -= 1
