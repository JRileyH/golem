"""The box's GitHub App (github_app.py): its signature, its one file, and exactly what each token carries."""

import base64
import json
import stat
from datetime import UTC, datetime

import httpx
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from deployer.github_app import ACCESS, MIN_LEFT, WANTED, AppStore, GitHubApp, NotConnected, Reader, app_jwt
from deployer.source import GitHubError, GitHubSource
from deployer.validate import Rejected

NOW = 1_800_000_000.0
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()).decode()
MADE = {
    "id": 4242,
    "slug": "golem-unlaunched-dev",
    "name": "golem unlaunched.dev",
    "html_url": "https://github.com/apps/golem-unlaunched-dev",
    "owner": {"login": "Unlaunched"},  # GitHub keeps an org's own capitals
    "pem": PEM,
    "client_secret": "never kept",
    "webhook_secret": None,
}
INSTALLATION = {
    "id": 77,
    "account": {"login": "unlaunched"},
    "repository_selection": "all",
    "permissions": {**WANTED, "metadata": "read"},
    "suspended_at": None,
}


def claims(jwt: str) -> dict:
    """A signed request's claims, once its signature has been checked against the test key."""
    signing, _, signature = jwt.rpartition(".")
    pad = lambda s: s + "=" * (-len(s) % 4)  # noqa: E731
    KEY.public_key().verify(base64.urlsafe_b64decode(pad(signature)), signing.encode(), padding.PKCS1v15(), hashes.SHA256())
    header, body = (json.loads(base64.urlsafe_b64decode(pad(part))) for part in signing.split("."))
    assert header == {"alg": "RS256", "typ": "JWT"}
    return body


class GitHub:
    """A pretend api.github.com: records every request, answers from what it's been told."""

    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.installation: dict | None = dict(INSTALLATION)
        self.minted = 0
        self.token_life = 3600
        self.clock = [NOW]
        self.answers: dict[tuple[str, str], httpx.Response] = {}  # (method, path) -> an answer, in place of the usual

    def now(self) -> float:
        return self.clock[0]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        key = (request.method, request.url.path)
        if key in self.answers:
            return self.answers[key]
        if key == ("POST", "/app-manifests/thecode/conversions"):
            return httpx.Response(201, json=MADE)
        if key == ("GET", "/orgs/unlaunched/installation"):
            return httpx.Response(200, json=self.installation) if self.installation else httpx.Response(404, json={"message": "Not Found"})
        if key == ("POST", "/app/installations/77/access_tokens"):
            self.minted += 1
            when = datetime.fromtimestamp(self.now() + self.token_life, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
            return httpx.Response(201, json={"token": f"ghs_minted{self.minted}", "expires_at": when})
        if key == ("POST", "/orgs/unlaunched/repos"):
            return httpx.Response(201, json={"html_url": "https://github.com/unlaunched/hello"})
        if key == ("DELETE", "/installation/token"):
            return httpx.Response(204)
        return httpx.Response(500, json={"message": f"unexpected {key}"})

    def sent(self, method: str, path: str) -> list[httpx.Request]:
        return [r for r in self.requests if (r.method, r.url.path) == (method, path)]


@pytest.fixture
def github():
    return GitHub()


@pytest.fixture
def app(tmp_path, github):
    client = httpx.Client(base_url="https://api.github.com", transport=httpx.MockTransport(github))
    return GitHubApp("unlaunched", AppStore(tmp_path / "github" / "app.json"), client, github.now)


@pytest.fixture
def connected(app):
    app.connect("thecode")
    return app


def body(request: httpx.Request) -> dict:
    return json.loads(request.content)


# --- The App's signature ---------------------------------------------------------------------


def test_the_signed_request_says_who_for_under_ten_minutes():
    c = claims(app_jwt(4242, PEM, NOW))
    assert c == {"iat": int(NOW) - 60, "exp": int(NOW) + 540, "iss": "4242"}
    assert c["exp"] - c["iat"] <= 600  # GitHub's limit


# --- Connecting ------------------------------------------------------------------------------


def test_connect_trades_the_code_for_the_app_and_keeps_it_in_one_private_file(app, github, tmp_path):
    status = app.connect("thecode")
    path = tmp_path / "github" / "app.json"
    assert [p.name for p in path.parent.iterdir()] == ["app.json"]
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    kept = json.loads(path.read_text())
    assert kept == {"id": 4242, "slug": "golem-unlaunched-dev", "name": "golem unlaunched.dev", "url": MADE["html_url"], "pem": PEM}
    # The exchange itself is unsigned: the code is the credential.
    assert "authorization" not in github.sent("POST", "/app-manifests/thecode/conversions")[0].headers
    assert status == {
        "connected": True,
        "org": "unlaunched",
        "app": "golem-unlaunched-dev",
        "name": "golem unlaunched.dev",
        "url": MADE["html_url"],
        "install_url": MADE["html_url"] + "/installations/new",
        "installed": True,
        "missing": [],
        "all_repos": True,
        "suspended": False,
    }
    assert "pem" not in json.dumps(status) and PEM not in json.dumps(status)


def test_a_private_file_left_by_a_crash_is_made_private_again(tmp_path):
    store = AppStore(tmp_path / "github" / "app.json")
    store.path.parent.mkdir()
    tmp = store.path.with_name("app.json.tmp")
    tmp.write_text("old")
    tmp.chmod(0o644)
    store.save({"id": 1})
    assert stat.S_IMODE(store.path.stat().st_mode) == 0o600


@pytest.mark.parametrize("code", ["", "../orgs/x", "a b", "a/b", "x" * 256, None, 7])
def test_a_code_that_isnt_one_never_reaches_github(app, github, code):
    with pytest.raises(Rejected) as e:
        app.connect(code)
    assert e.value.reasons == ["code must be the one-time code GitHub sent back"]
    assert github.requests == []


def test_a_used_or_unknown_code_says_to_start_again(app, github):
    github.answers[("POST", "/app-manifests/thecode/conversions")] = httpx.Response(404, json={"message": "Not Found"})
    with pytest.raises(Rejected) as e:
        app.connect("thecode")
    assert e.value.reasons == ["GitHub doesn't know that code: it works once, within an hour. Start again from Connect GitHub"]
    assert not app.connected


def test_an_app_made_under_another_account_is_refused_and_not_kept(app, github):
    github.answers[("POST", "/app-manifests/thecode/conversions")] = httpx.Response(201, json={**MADE, "owner": {"login": "someone"}})
    with pytest.raises(Rejected) as e:
        app.connect("thecode")
    assert e.value.reasons == ["that App belongs to `someone`, not `unlaunched` (GITHUB_ORG): delete it on GitHub and start again"]
    assert not app.connected


def test_connecting_twice_is_refused_and_the_first_app_stays(connected, github):
    with pytest.raises(Rejected) as e:
        connected.connect("thecode")
    assert e.value.reasons == ["GitHub is already connected as `golem-unlaunched-dev`: disconnect it first"]
    assert len(github.sent("POST", "/app-manifests/thecode/conversions")) == 1


def test_status_before_anything(app, github):
    assert app.status() == {"connected": False, "org": "unlaunched", "wanted": WANTED}
    assert github.requests == []


def test_status_finds_the_installation_with_the_apps_own_key(connected, github):
    connected.status(fresh=True)
    found = github.sent("GET", "/orgs/unlaunched/installation")[-1]
    assert claims(found.headers["authorization"].removeprefix("Bearer "))["iss"] == "4242"


def test_status_made_but_not_installed(app, github):
    github.installation = None
    status = app.connect("thecode")
    assert status["connected"] and status["installed"] is False
    assert status["missing"] == sorted(WANTED)
    assert status["install_url"] == "https://github.com/apps/golem-unlaunched-dev/installations/new"


def test_status_names_what_the_installation_lacks(connected, github):
    github.installation = {
        **INSTALLATION,
        "repository_selection": "selected",
        "suspended_at": "2026-12-01T00:00:00Z",
        "permissions": {"contents": "write", "issues": "read", "administration": "write", "workflows": "write", "metadata": "read"},
    }
    status = connected.status(fresh=True)
    assert status["missing"] == ["actions", "issues", "pull_requests"]  # issues: read where write was asked for
    assert status["all_repos"] is False and status["suspended"] is True


def test_status_asks_github_once_a_minute_unless_told_to(connected, github):
    asked = lambda: len(github.sent("GET", "/orgs/unlaunched/installation"))  # noqa: E731
    before = asked()
    connected.status()
    connected.status()
    assert asked() == before
    connected.status(fresh=True)
    assert asked() == before + 1
    github.clock[0] += 61
    connected.status()
    assert asked() == before + 2


def test_disconnect_forgets_the_app_and_its_tokens(connected, github, tmp_path):
    connected.token("hello", "read")
    assert connected.disconnect() == {"connected": False, "org": "unlaunched", "wanted": WANTED}
    assert not (tmp_path / "github" / "app.json").exists()
    assert connected.tokens == {}
    with pytest.raises(NotConnected) as e:
        connected.token("hello", "read")
    assert str(e.value) == "GitHub isn't connected: Settings, Connect GitHub"


# --- Tokens ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "access, permissions",
    [
        ("write", {"contents": "write", "pull_requests": "write", "issues": "write", "workflows": "write", "actions": "write"}),
        ("read", {"contents": "read", "pull_requests": "read", "issues": "read", "actions": "read"}),
    ],
)
def test_a_token_is_for_one_repo_with_exactly_its_uses_permissions(connected, github, access, permissions):
    made = connected.token("hello", access)
    assert made == {"token": "ghs_minted1", "expires_at": int(NOW) + 3600}
    request = github.sent("POST", "/app/installations/77/access_tokens")[0]
    assert body(request) == {"repositories": ["hello"], "permissions": permissions}
    assert claims(request.headers["authorization"].removeprefix("Bearer "))["iss"] == "4242"


def test_the_deployers_own_token_reads_contents_and_actions_of_one_repo(connected, github):
    assert connected.deploy_token("hello") == "ghs_minted1"
    assert body(github.sent("POST", "/app/installations/77/access_tokens")[0]) == {
        "repositories": ["hello"],
        "permissions": {"contents": "read", "actions": "read"},
    }


def test_no_token_that_leaves_holds_administration():
    assert all("administration" not in permissions for permissions in ACCESS.values())
    assert set(ACCESS) == {"read", "write"}


@pytest.mark.parametrize("access", ["admin", "deploy", "create", "", None, ["write"]])
def test_only_read_and_write_can_be_asked_for(connected, github, access):
    with pytest.raises(Rejected) as e:
        connected.token("hello", access)
    assert e.value.reasons == ["access must be one of: read, write"]
    assert github.sent("POST", "/app/installations/77/access_tokens") == []


@pytest.mark.parametrize(
    "slug, reason",
    [
        ("golem", "slug `golem` is reserved"),
        ("../x", "slug must match ^[a-z0-9][a-z0-9-]{1,30}$ and not end in `-`"),
        ("Hello", "slug must match ^[a-z0-9][a-z0-9-]{1,30}$ and not end in `-`"),
        (None, "slug must match ^[a-z0-9][a-z0-9-]{1,30}$ and not end in `-`"),
    ],
)
def test_a_slug_that_isnt_a_projects_gets_no_token_and_no_repo(connected, github, slug, reason):
    for ask in (lambda: connected.token(slug, "read"), lambda: connected.deploy_token(slug), lambda: connected.create_repo(slug)):
        with pytest.raises(Rejected) as e:
            ask()
        assert e.value.reasons == [reason]
    assert github.sent("POST", "/app/installations/77/access_tokens") == []


def test_a_token_is_kept_and_shared_until_it_has_under_thirty_minutes_left(connected, github):
    first = connected.token("hello", "read")
    github.clock[0] += 3600 - MIN_LEFT  # exactly thirty minutes left: still handed out
    assert connected.token("hello", "read") == first
    assert github.minted == 1
    github.clock[0] += 1
    second = connected.token("hello", "read")
    assert second["token"] == "ghs_minted2" and github.minted == 2
    assert second["expires_at"] - github.now() >= MIN_LEFT


def test_each_repo_and_each_use_has_its_own_token(connected):
    tokens = {
        connected.token("hello", "read")["token"],
        connected.token("hello", "write")["token"],
        connected.token("other", "read")["token"],
        connected.deploy_token("hello"),
    }
    assert len(tokens) == 4
    assert connected.token("hello", "read")["token"] != connected.token("other", "read")["token"]


def test_no_token_without_an_app(app, github):
    with pytest.raises(NotConnected) as e:
        app.token("hello", "write")
    assert str(e.value) == "GitHub isn't connected: Settings, Connect GitHub"
    assert github.requests == []


def test_no_token_until_the_app_is_installed(app, github):
    github.installation = None
    app.connect("thecode")
    with pytest.raises(NotConnected) as e:
        app.token("hello", "write")
    assert str(e.value) == "the GitHub App isn't installed on unlaunched: Settings, Install"


def test_an_app_uninstalled_since_is_noticed_at_the_next_token(connected, github):
    github.answers[("POST", "/app/installations/77/access_tokens")] = httpx.Response(404, json={"message": "Not Found"})
    with pytest.raises(NotConnected):
        connected.token("hello", "read")
    assert connected.seen is None  # the installation is looked for again next time


def test_githubs_refusal_of_a_token_names_the_repo_and_never_a_secret(connected, github):
    github.answers[("POST", "/app/installations/77/access_tokens")] = httpx.Response(
        422, json={"message": "There is at least one repository that does not exist or is not accessible"}
    )
    with pytest.raises(GitHubError) as e:
        connected.token("ghost", "read")
    assert str(e.value) == (
        "GitHub refused a token for unlaunched/ghost: There is at least one repository that does not exist or is not accessible "
        "(does the repo exist, and does the App hold these permissions?)"
    )


def test_a_deleted_app_says_to_connect_again(connected, github):
    github.answers[("POST", "/app/installations/77/access_tokens")] = httpx.Response(401, json={"message": "Bad credentials"})
    with pytest.raises(GitHubError) as e:
        connected.token("hello", "read")
    assert str(e.value) == (
        "GitHub returned 401 making a token; Bad credentials; "
        "GitHub no longer knows this App (was it deleted?): Settings, Disconnect, then connect again"
    )


# --- What the deployer itself reads GitHub with ------------------------------------------------


def test_the_deployer_reads_with_the_app_else_the_old_token_else_refuses(app):
    reader = Reader(app, "ghp_old")
    assert (reader.using, reader.name, reader.token("hello")) == ("token", "DEPLOYER_GITHUB_TOKEN", "ghp_old")
    app.connect("thecode")
    assert (reader.using, reader.name, reader.token("hello")) == ("app", "the box's GitHub App", "ghs_minted1")
    app.disconnect()
    assert (reader.using, reader.token("hello")) == ("token", "ghp_old")

    neither = Reader(app)
    assert neither.using == "none"
    with pytest.raises(NotConnected) as e:
        neither.token("hello")
    assert str(e.value) == "GitHub isn't connected: Settings, Connect GitHub"


def test_each_read_of_a_repo_carries_that_repos_own_token(connected, github):
    seen = []

    def repos(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, request.headers["authorization"]))
        return httpx.Response(200, text="services: {}\n")

    source = GitHubSource("unlaunched", Reader(connected, "ghp_old"), httpx.Client(base_url="https://api.github.com", transport=httpx.MockTransport(repos)))
    source.compose_file("hello", "a" * 40)
    source.compose_file("other", "a" * 40)
    source.compose_file("hello", "b" * 40)
    assert [auth for _, auth in seen] == ["Bearer ghs_minted1", "Bearer ghs_minted2", "Bearer ghs_minted1"]
    asked = [body(r) for r in github.sent("POST", "/app/installations/77/access_tokens")]
    assert asked == [{"repositories": [slug], "permissions": {"contents": "read", "actions": "read"}} for slug in ("hello", "other")]


def test_a_refused_read_names_the_credential_in_use(connected):
    refuse = httpx.MockTransport(lambda request: httpx.Response(403, json={"message": "Resource not accessible by integration"}))
    source = GitHubSource("unlaunched", Reader(connected), httpx.Client(base_url="https://api.github.com", transport=refuse))
    with pytest.raises(GitHubError) as e:
        source.failing_checks("hello", "a" * 40)
    assert str(e.value) == (
        "GitHub returned 403 reading workflow runs; Resource not accessible by integration; "
        "the box's GitHub App lacks a permission, or the rate limit was hit"
    )


# --- Creating a repo ---------------------------------------------------------------------------


def test_a_repo_is_made_private_with_a_token_used_once_and_revoked(connected, github):
    assert connected.create_repo("hello", "A greeting") == {"repo": "unlaunched/hello", "url": "https://github.com/unlaunched/hello"}
    mint = github.sent("POST", "/app/installations/77/access_tokens")[0]
    assert body(mint) == {"permissions": {"administration": "write"}}  # no repo to name yet: it doesn't exist
    create = github.sent("POST", "/orgs/unlaunched/repos")[0]
    assert body(create) == {"name": "hello", "description": "A greeting", "private": True}
    assert create.headers["authorization"] == "Bearer ghs_minted1"
    assert github.sent("DELETE", "/installation/token")[0].headers["authorization"] == "Bearer ghs_minted1"
    assert connected.tokens == {}  # never kept, so never handed to anyone


def test_a_repo_that_exists_is_refused_and_the_token_still_revoked(connected, github):
    github.answers[("POST", "/orgs/unlaunched/repos")] = httpx.Response(422, json={"message": "Repository creation failed."})
    with pytest.raises(Rejected) as e:
        connected.create_repo("hello")
    assert e.value.reasons == ["unlaunched/hello already exists on GitHub"]
    assert len(github.sent("DELETE", "/installation/token")) == 1


@pytest.mark.parametrize("description", ["x" * 351, "two\nlines", None, 5])
def test_a_description_is_one_bounded_line(connected, github, description):
    with pytest.raises(Rejected) as e:
        connected.create_repo("hello", description)
    assert e.value.reasons == ["description must be one line of at most 350 characters"]
    assert github.sent("POST", "/orgs/unlaunched/repos") == []
