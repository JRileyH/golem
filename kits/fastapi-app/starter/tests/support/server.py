"""The app running for the browser tests (a kit file): tests/e2e/ and tests/behavior/ go to
`site_url`, which is BASE_URL when it's set (a site already running, like the live one) and
otherwise the app started here, on a database of its own."""

import os
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="session")
def site_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    if given := os.environ.get("BASE_URL"):
        yield given.rstrip("/")
        return
    port = _free_port()
    env = {**os.environ, "DATABASE_PATH": str(tmp_path_factory.mktemp("server") / "app.db")}
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=ROOT,
        env=env,
    )
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(f"{url}/healthz", timeout=1)
                break
            except OSError:
                if server.poll() is not None:
                    raise RuntimeError(
                        "the app stopped as it started: its output is above"
                    ) from None
                time.sleep(0.1)
        else:
            raise RuntimeError("the app didn't answer /healthz within 10 seconds")
        yield url
    finally:
        server.terminate()
        server.wait(timeout=10)
