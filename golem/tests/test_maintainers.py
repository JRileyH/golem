"""A box that isn't a golem dev's (GOLEM_DEV false): no triage and no fixes to golem, since its
maintainers make those; reports go to them as GitHub issues the Architect submits, if they like."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
from conftest import Golem
from starlette.testclient import TestClient
from test_web import act, sign_in

from golem import reportspage, triage
from golem.config import Settings
from golem.control import ControlError
from golem.store import INTERNAL, TRIAGE
from golem.web import create_app


@pytest.fixture
def box(tmp_path):
    """Anyone else's golem, on the stable channel, cloned from golem's own repo."""
    golem = Golem(tmp_path, dev=False, source="JRileyH/golem")
    golem.deployer.versions = [{"enabled": True, "branch": "stable", "dev": False, "behind": 0, "fixes": {}}]
    asyncio.run(golem.scheduler.upgrades.check())
    golem.store.add_project("trees", "Trees", "Flashcards")
    return golem


def client(golem) -> TestClient:
    c = TestClient(create_app(golem.settings, golem.store, golem.scheduler), base_url="https://golem.unlaunched.dev")
    sign_in(c)
    return c


def link(html: str) -> str:
    start = html.index("https://github.com/JRileyH/golem/issues/new?")
    return html[start : html.index("'", start)].replace("&amp;", "&")


def issue(url: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


def test_golem_dev_and_its_source_come_from_the_environment():
    env = {"BASE_DOMAIN": "example.com", "GITHUB_ORG": "me", "GOLEM_WEB_PASSWORD": "pw"}
    assert (Settings.from_env(env).dev, Settings.from_env(env).source) == (False, "")
    s = Settings.from_env({**env, "GOLEM_DEV": "true", "GOLEM_SOURCE": "someone/golem-fork"})
    assert (s.dev, s.source) == (True, "someone/golem-fork")
    assert Settings.from_env({**env, "GOLEM_SOURCE": "not a repo"}).source == ""


def test_triage_never_runs_and_cant_be_turned_on(box):
    for i in range(triage.BATCH):
        box.store.add_report("instructions", "costly", f"skills/deploy.md is wrong {i}", "lost 20 turns", job_id=7, slug="trees")
    box.store.put("triage", triage.ON)  # say, from when this box was a dev's
    assert triage.due(box.store, datetime.now(UTC) + triage.WAIT)
    assert box.scheduler.triage_reports() is None and not box.store.jobs_from(TRIAGE)
    with pytest.raises(ControlError, match="golem's maintainers"):
        box.control.set_triage(True)


def test_reports_have_send_to_maintainers_and_no_triage_or_fixes(box):
    r = box.store.add_report("environment", "blocked", "couldn't test in a browser: chromium is missing", "npx playwright: not found",
                             job_id=7, slug="trees", label="build", model="opus", version="abc1234def")  # fmt: skip
    box.store.internal_project()
    job = box.store.add_job(INTERNAL, "change", "Triage golem's reports up to #1", "triage", start=TRIAGE)
    [fix] = box.store.add_triaged(job.id, 0, [("Put chromium in the image", "Change: do.", "environment", [r.id])], {})
    c = client(box)
    html = c.get("/reports").text
    assert "Send to maintainers" in html and "Triage" not in html and "Put chromium in the image" not in html
    assert "filled-in issue on <a href='https://github.com/JRileyH/golem/issues'>JRileyH/golem</a>" in html
    sent = issue(link(html))
    assert sent["title"] == "[environment] Worker: couldn't test in a browser: chromium is missing"
    body = sent["body"]
    assert "**Impact:** blocked" in body and "**Running:** golem abc1234 on stable" in body and "step build, model opus" in body
    assert "npx playwright: not found" in body and "trees" not in body and "job 7" not in body  # nothing that's only this box's
    assert c.get(f"/reports/proposals/{fix.id}").status_code == 404  # fixes are the maintainers' to make
    assert "Put chromium in the image" not in c.get("/").text  # nor on Now, under Needs you
    assert "maintainers" in unquote(act(c, action="triage", value="on")) and box.store.get("triage") is None  # still off
    dev = Golem(box.settings.state_dir.parent / "dev", dev=True)  # a golem dev's box shows them
    dev.store.add_report("bug", "costly", "x", "y")
    assert "Triage" in client(dev).get("/reports").text and "Send to maintainers" not in client(dev).get("/reports").text


def test_a_long_detail_is_clipped_to_fit_a_link_keeping_its_start_and_end(box):
    detail = "the start of it\n" + "x" * 20_000 + "\nthe error at the end"
    r = box.store.add_report("bug", "costly", "merge failed", detail, job_id=7, slug="trees")
    url = reportspage.send_url(r, "JRileyH/golem", "edge")
    body = issue(url)["body"]
    assert len(url) <= reportspage.ISSUE_URL_MAX
    assert "the start of it" in body and "the error at the end" in body and "\n…\n" in body
    assert unquote(url).startswith("https://github.com/JRileyH/golem/issues/new?")


def test_without_golems_source_the_page_says_how_to_get_it(tmp_path):
    golem = Golem(tmp_path, dev=False, source="")
    golem.store.add_report("bug", "costly", "merge failed", "it failed", job_id=7, slug="trees")
    html = client(golem).get("/reports").text
    assert "Send to maintainers" not in html and "run <code>bin/bootstrap.sh</code>" in html
