"""The deployer's /github calls (app.py): who may ask, and what the audit log keeps."""

import json

import httpx
import pytest
from starlette.testclient import TestClient
from test_api import ADMIN, AUTH, FakeSource, Harness
from test_github_app import PEM, GitHub

from deployer.app import create_app
from deployer.audit import Audit
from deployer.deploy import Deployer
from deployer.github_app import WANTED, AppStore, GitHubApp, Reader
from deployer.source import GitHubSource

SLUG_SHAPE = "slug must match ^[a-z0-9][a-z0-9-]{1,30}$ and not end in `-`"
ADMIN_CALLS = [
    ("/github/connect", {"code": "thecode"}),
    ("/github/disconnect", None),
    ("/github/token", {"slug": "hello", "access": "write"}),
    ("/github/repo", {"slug": "hello", "description": ""}),
]


class GitHubHarness(Harness):
    """test_api's harness, with a GitHub App talking to a pretend GitHub."""

    def __init__(self, tmp, admin_secret=ADMIN["X-Deployer-Admin-Secret"], with_app=True):
        super().__init__(tmp, FakeSource(""), admin_secret=admin_secret)
        self.github = GitHub()
        client = httpx.Client(base_url="https://api.github.com", transport=httpx.MockTransport(self.github))
        self.app = GitHubApp("unlaunched", AppStore(tmp / "github" / "app.json"), client, self.github.now) if with_app else None
        deployer = Deployer(self.settings, FakeSource(""), self.docker, lambda slug, cookie="": None, self.variants)
        self.client = TestClient(create_app(deployer, Audit(self.audit_path), AUTH["X-Deployer-Secret"], admin_secret, github=self.app))

    def post(self, path, body=None, headers=ADMIN):
        return self.client.post(path, json=body, headers=headers) if body is not None else self.client.post(path, headers=headers)

    def log(self) -> str:
        return self.audit_path.read_text() if self.audit_path.exists() else ""


@pytest.fixture
def h(tmp_path):
    return GitHubHarness(tmp_path)


@pytest.fixture
def connected(h):
    assert h.post("/github/connect", {"code": "thecode"}).status_code == 200
    return h


@pytest.mark.parametrize("path, body", ADMIN_CALLS)
def test_the_plain_secret_cant_connect_mint_or_create(h, path, body):
    """The secret every worker holds opens none of these: only golem's admin secret does."""
    for headers in ({}, AUTH, {"X-Deployer-Admin-Secret": "wrong"}, {"X-Deployer-Admin-Secret": AUTH["X-Deployer-Secret"]}):
        r = h.post(path, body, headers)
        assert r.status_code == 401
        assert r.json() == {"ok": False, "reasons": ["missing or wrong X-Deployer-Admin-Secret"]}
    assert h.github.requests == []
    assert not h.app.connected


@pytest.mark.parametrize("path, body", ADMIN_CALLS)
def test_without_an_admin_secret_the_calls_are_off(tmp_path, path, body):
    h = GitHubHarness(tmp_path, admin_secret="")
    r = h.post(path, body, {"X-Deployer-Admin-Secret": ""})
    assert r.status_code == 403
    assert r.json()["reasons"] == [f"github-{path.rsplit('/', 1)[1]} is off: DEPLOYER_ADMIN_SECRET is not set"]
    assert h.github.requests == []


def test_local_mode_has_no_github(tmp_path):
    h = GitHubHarness(tmp_path, with_app=False)
    assert h.client.get("/github", headers=AUTH).json() == {"ok": True, "enabled": False, "connected": False}
    r = h.post("/github/token", {"slug": "hello", "access": "read"})
    assert r.status_code == 403 and r.json()["reasons"] == ["github-token is off: GitHub is off in local mode"]


def test_status_takes_the_plain_secret_and_holds_nothing_secret(connected):
    assert connected.client.get("/github").status_code == 401
    r = connected.client.get("/github", headers=AUTH)
    assert r.status_code == 200
    data = r.json()
    assert data["enabled"] and data["connected"] and data["installed"] and data["missing"] == []
    assert data["app"] == "golem-unlaunched-dev" and data["org"] == "unlaunched"
    assert "PRIVATE KEY" not in r.text and "ghs_" not in r.text


def test_status_can_be_asked_to_look_again(connected):
    asked = lambda: len(connected.github.sent("GET", "/orgs/unlaunched/installation"))  # noqa: E731
    before = asked()
    connected.client.get("/github", headers=AUTH)
    assert asked() == before
    connected.client.get("/github?fresh=1", headers=AUTH)
    assert asked() == before + 1


def test_connect_answers_with_the_status_and_logs_neither_code_nor_key(h):
    r = h.post("/github/connect", {"code": "thecode"})
    assert r.status_code == 200 and r.json()["connected"] is True
    assert "pem" not in r.json() and "PRIVATE KEY" not in r.text
    assert h.audit()[-1] == {**h.audit()[-1], "action": "github-connect", "outcome": "ok"}
    assert set(h.audit()[-1]) == {"ts", "action", "outcome"}
    assert "thecode" not in h.log() and PEM[:60] not in h.log()


def test_a_token_is_answered_and_logged_by_repo_and_access_only(connected):
    r = connected.post("/github/token", {"slug": "hello", "access": "write"})
    assert r.status_code == 200
    assert r.json() == {"ok": True, "token": "ghs_minted1", "expires_at": int(connected.github.now()) + 3600}
    last = connected.audit()[-1]
    assert {k: v for k, v in last.items() if k != "ts"} == {"action": "github-token", "outcome": "ok", "slug": "hello", "access": "write"}
    assert "ghs_" not in connected.log()


@pytest.mark.parametrize(
    "body, reasons",
    [
        ({"slug": "golem", "access": "write"}, ["slug `golem` is reserved"]),
        ({"slug": "../etc", "access": "read"}, [SLUG_SHAPE]),
        ({"slug": "hello", "access": "admin"}, ["access must be one of: read, write"]),
        ({"slug": "hello"}, ["body must be a JSON object with exactly: access, slug"]),
        ({"slug": "hello", "access": "read", "permissions": {"administration": "write"}}, ["body must be a JSON object with exactly: access, slug"]),
    ],
)
def test_a_token_asked_for_wrongly_is_refused_with_its_reason(connected, body, reasons):
    r = connected.post("/github/token", body)
    assert r.status_code == 422 and r.json() == {"ok": False, "reasons": reasons}
    assert connected.github.sent("POST", "/app/installations/77/access_tokens") == []
    assert connected.audit()[-1]["outcome"] == "rejected"


def test_a_token_before_connecting_says_so_in_a_way_golem_can_tell(h):
    r = h.post("/github/token", {"slug": "hello", "access": "read"})
    assert r.status_code == 409
    assert r.json() == {"ok": False, "error": "GitHub isn't connected: Settings, Connect GitHub", "connected": False}


def test_a_deploy_before_github_is_connected_is_refused_with_where_to_connect(tmp_path):
    """The deployer starts with no GitHub credential at all: no App yet, and no token variable."""
    h = GitHubHarness(tmp_path)
    source = GitHubSource("unlaunched", Reader(h.app), httpx.Client(base_url="https://api.github.com", transport=httpx.MockTransport(h.github)))
    deployer = Deployer(h.settings, source, h.docker, lambda slug, cookie="": None, h.variants)
    client = TestClient(create_app(deployer, Audit(h.audit_path), AUTH["X-Deployer-Secret"], github=h.app))
    r = client.post("/deploy", json={"slug": "hello", "sha": "a" * 40}, headers=AUTH)
    assert r.status_code == 409
    assert r.json() == {"ok": False, "error": "GitHub isn't connected: Settings, Connect GitHub", "connected": False}
    assert h.github.requests == [] and h.docker.calls == []


def test_github_failing_is_a_502_with_its_words(connected):
    connected.github.answers[("POST", "/app/installations/77/access_tokens")] = httpx.Response(500, json={"message": "boom"})
    r = connected.post("/github/token", {"slug": "hello", "access": "read"})
    assert r.status_code == 502 and r.json() == {"ok": False, "error": "GitHub returned 500 making a token; boom"}


def test_a_repo_is_created_and_logged_by_slug(connected):
    r = connected.post("/github/repo", {"slug": "hello", "description": "A greeting"})
    assert r.status_code == 200
    assert r.json() == {"ok": True, "repo": "unlaunched/hello", "url": "https://github.com/unlaunched/hello"}
    last = connected.audit()[-1]
    assert {k: v for k, v in last.items() if k != "ts"} == {"action": "github-repo", "outcome": "ok", "slug": "hello"}
    assert "ghs_" not in connected.log()


def test_a_reserved_slug_gets_no_repo(connected):
    r = connected.post("/github/repo", {"slug": "deployer", "description": ""})
    assert r.status_code == 422 and r.json()["reasons"] == ["slug `deployer` is reserved"]
    assert connected.github.sent("POST", "/orgs/unlaunched/repos") == []


def test_disconnect_takes_no_body_and_forgets_the_app(connected, tmp_path):
    r = connected.post("/github/disconnect")
    assert r.status_code == 200 and r.json() == {"ok": True, "connected": False, "org": "unlaunched", "wanted": WANTED}
    assert not (tmp_path / "github" / "app.json").exists()
    assert connected.client.get("/github", headers=AUTH).json()["connected"] is False


def test_the_audit_log_never_holds_a_token_the_code_or_the_key(connected):
    connected.post("/github/token", {"slug": "hello", "access": "read"})
    connected.post("/github/token", {"slug": "hello", "access": "write"})
    connected.post("/github/repo", {"slug": "newone", "description": "x"})
    connected.post("/github/token", {"slug": "x" * 200, "access": "read"})
    connected.post("/github/disconnect")
    log = connected.log()
    assert len(log.splitlines()) >= 6
    for secret in ("ghs_", "thecode", "PRIVATE KEY", PEM[40:80]):
        assert secret not in log
    for line in log.splitlines():
        assert set(json.loads(line)) <= {"ts", "action", "outcome", "slug", "access", "reasons", "error", "reason"}
