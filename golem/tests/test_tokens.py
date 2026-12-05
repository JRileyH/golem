"""golem's GitHub tokens (tokens.py) and the deployer calls that make them (deployer_client.py)."""

import asyncio
import json

import httpx
import pytest
from conftest import FakeDeployer

from golem.deployer_client import DeployerClient, DeployerError, NotConnected, OfflineDeployer
from golem.tokens import ASK_AGAIN_AFTER, RENEW_BEFORE, Tokens

NOW = 1_800_000_000.0


class Clock:
    def __init__(self):
        self.at = NOW

    def __call__(self) -> float:
        return self.at


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def deployer(clock):
    d = FakeDeployer()
    d.clock = clock
    return d


def connect(deployer: FakeDeployer) -> None:
    asyncio.run(deployer.github_connect("code"))
    deployer.app["installed"] = True


def get(tokens: Tokens, slug: str, access: str) -> str:
    return asyncio.run(tokens.get(slug, access))


# --- The tokens golem holds --------------------------------------------------------------------


def test_with_no_app_the_token_variable_answers_for_everything(deployer, clock):
    tokens = Tokens(deployer, "ghp_variable", clock)
    assert get(tokens, "hello", "write") == "ghp_variable"
    assert get(tokens, "other", "read") == "ghp_variable"
    assert Tokens(deployer, "", clock).held == {}
    assert get(Tokens(deployer, "", clock), "hello", "write") == ""  # neither: gh says it isn't signed in


def test_with_no_app_the_deployer_is_asked_only_once_a_minute(deployer, clock):
    asked = []
    real = deployer.github_token

    async def counting(slug, access):
        asked.append(slug)
        return await real(slug, access)

    deployer.github_token = counting
    tokens = Tokens(deployer, "ghp_variable", clock)
    for _ in range(5):
        get(tokens, "hello", "write")
    assert len(asked) == 1
    clock.at += ASK_AGAIN_AFTER
    get(tokens, "hello", "write")
    assert len(asked) == 2


def test_once_an_app_is_connected_it_answers_and_the_variable_never_does(deployer, clock):
    tokens = Tokens(deployer, "ghp_variable", clock)
    assert get(tokens, "hello", "write") == "ghp_variable"
    connect(deployer)
    tokens.forget()  # what Settings does on connecting
    assert get(tokens, "hello", "write") == "ghs_hello_write_1"
    assert deployer.minted == [("hello", "write")]


def test_a_token_is_kept_until_fifteen_minutes_before_its_end(deployer, clock):
    connect(deployer)
    tokens = Tokens(deployer, "", clock)
    first = get(tokens, "hello", "write")
    clock.at += 3600 - RENEW_BEFORE  # exactly fifteen minutes left: still used
    assert get(tokens, "hello", "write") == first
    assert len(deployer.minted) == 1
    clock.at += 1
    second = get(tokens, "hello", "write")
    assert second != first and len(deployer.minted) == 2


def test_one_projects_token_is_never_anothers_nor_read_write(deployer, clock):
    connect(deployer)
    tokens = Tokens(deployer, "", clock)
    got = {(slug, access): get(tokens, slug, access) for slug in ("hello", "other") for access in ("read", "write")}
    assert len(set(got.values())) == 4
    assert deployer.minted == [("hello", "read"), ("hello", "write"), ("other", "read"), ("other", "write")]
    for (slug, access), token in got.items():
        assert token.startswith(f"ghs_{slug}_{access}_")
        assert get(tokens, slug, access) == token  # and each is its own again from the cache


def test_an_app_disconnected_since_drops_what_was_made_with_it(deployer, clock):
    connect(deployer)
    tokens = Tokens(deployer, "ghp_variable", clock)
    get(tokens, "hello", "write")
    get(tokens, "other", "write")
    asyncio.run(deployer.github_disconnect())
    clock.at += 3600  # hello's has run out: the deployer is asked, and says there's no App
    assert get(tokens, "hello", "write") == "ghp_variable"
    assert tokens.held == {}
    assert get(tokens, "other", "write") == "ghp_variable"


def test_the_deployer_failing_is_not_answered_with_the_variable(deployer, clock):
    """Only "no App" falls back. A deployer that's down mustn't quietly hand a step the old token."""
    connect(deployer)
    deployer.github_fails = "GitHub returned 500 making a token; boom"
    with pytest.raises(DeployerError, match="^GitHub returned 500 making a token; boom$"):
        get(Tokens(deployer, "ghp_variable", clock), "hello", "write")


# --- The calls -----------------------------------------------------------------------------------


def client(handler) -> DeployerClient:
    http = httpx.AsyncClient(base_url="http://deployer:8000", headers={"X-Deployer-Secret": "s"}, transport=httpx.MockTransport(handler))
    return DeployerClient("http://deployer:8000", "s", "admin", http)


def test_the_github_calls_go_with_the_admin_secret_and_exact_bodies():
    seen = []

    def handler(request):
        seen.append((request.method, request.url.path, request.headers.get("x-deployer-admin-secret"), json.loads(request.content or b"null")))
        answers = {
            "/github/connect": {"ok": True, "connected": True, "app": "golem-x"},
            "/github/disconnect": {"ok": True, "connected": False},
            "/github/token": {"ok": True, "token": "ghs_1", "expires_at": 1_800_003_600},
            "/github/repo": {"ok": True, "repo": "unlaunched/hello", "url": "https://github.com/unlaunched/hello"},
        }
        return httpx.Response(200, json=answers[request.url.path])

    d = client(handler)
    assert asyncio.run(d.github_connect("thecode")) == {"connected": True, "app": "golem-x"}
    assert asyncio.run(d.github_token("hello", "read")) == {"token": "ghs_1", "expires_at": 1_800_003_600}
    assert asyncio.run(d.github_repo("hello", "A greeting")) == {"repo": "unlaunched/hello", "url": "https://github.com/unlaunched/hello"}
    assert asyncio.run(d.github_disconnect()) == {"connected": False}
    assert seen == [
        ("POST", "/github/connect", "admin", {"code": "thecode"}),
        ("POST", "/github/token", "admin", {"slug": "hello", "access": "read"}),
        ("POST", "/github/repo", "admin", {"slug": "hello", "description": "A greeting"}),
        ("POST", "/github/disconnect", "admin", None),
    ]


def test_the_status_takes_the_plain_secret_and_can_ask_github_again():
    seen = []

    def handler(request):
        seen.append((str(request.url.query, "ascii"), request.headers.get("x-deployer-admin-secret")))
        return httpx.Response(200, json={"ok": True, "enabled": True, "connected": False, "org": "unlaunched"})

    d = client(handler)
    assert asyncio.run(d.github()) == {"enabled": True, "connected": False, "org": "unlaunched"}
    asyncio.run(d.github(fresh=True))
    assert seen == [("", None), ("fresh=1", None)]


def test_no_app_is_told_apart_from_the_deployer_or_github_failing():
    answers = iter(
        [
            httpx.Response(409, json={"ok": False, "error": "GitHub isn't connected: Settings, Connect GitHub", "connected": False}),
            httpx.Response(502, json={"ok": False, "error": "GitHub returned 500 making a token; boom"}),
            httpx.Response(422, json={"ok": False, "reasons": ["slug `golem` is reserved"]}),
        ]
    )
    d = client(lambda request: next(answers))
    with pytest.raises(NotConnected, match="^GitHub isn't connected: Settings, Connect GitHub$"):
        asyncio.run(d.github_token("hello", "read"))
    with pytest.raises(DeployerError, match="^GitHub returned 500 making a token; boom$") as e:
        asyncio.run(d.github_token("hello", "read"))
    assert not isinstance(e.value, NotConnected)
    with pytest.raises(DeployerError, match="^slug `golem` is reserved$"):
        asyncio.run(d.github_token("golem", "read"))


def test_a_deployer_that_doesnt_answer_says_so():
    def handler(request):
        raise httpx.ConnectError("refused")

    d = client(handler)
    for call in (d.github(), d.github_token("hello", "read"), d.github_connect("c")):
        with pytest.raises(DeployerError, match=r"^the deployer didn't answer \(ConnectError\)$"):
            asyncio.run(call)


def test_the_fake_harness_has_no_github():
    offline = OfflineDeployer("http://{slug}.localhost")
    assert asyncio.run(offline.github()) == {"enabled": False, "connected": False}
    tokens = Tokens(offline, "")
    assert asyncio.run(tokens.get("hello", "write")) == ""
