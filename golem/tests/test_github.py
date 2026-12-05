"""Connecting the box's GitHub App from Settings (github.py, home.github_card, web's /github routes)."""

import asyncio
import html
import json
import re
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
from starlette.testclient import TestClient
from test_web import act, sign_in

from golem import github
from golem.deployer_client import OfflineDeployer
from golem.github import GitHub
from golem.tokens import Tokens
from golem.web import create_app

KEY = b"k" * 32


class Clock:
    def __init__(self, at: float = 1_000_000.0):
        self.at = at

    def __call__(self) -> float:
        return self.at


@pytest.fixture
def tokens(golem):
    return Tokens(golem.deployer, "")


@pytest.fixture
def app(golem, tokens):
    hub = GitHub(golem.settings, golem.deployer, tokens)
    client = TestClient(create_app(golem.settings, golem.store, golem.scheduler, golem.bot, github=hub), base_url="https://golem.unlaunched.dev")
    client.hub = hub
    sign_in(client)
    return client


def card(client) -> str:
    page = client.get("/settings").text
    found = re.search(r"<section class='card settings group' id=github>.*?</section>", page, re.S)
    assert found, "no GitHub card on Settings"
    return found.group(0)


def connect_form(client) -> tuple[str, dict]:
    """Where Connect GitHub posts, and the manifest it posts."""
    found = re.search(r"<form method=post action='([^']+)' class=inline><input type=hidden name=manifest value='([^']+)'>", card(client))
    assert found, "no Connect GitHub form"
    return html.unescape(found.group(1)), json.loads(html.unescape(found.group(2)))


def state_of(client) -> str:
    return parse_qs(urlsplit(connect_form(client)[0]).query)["state"][0]


def said(response) -> str:
    assert response.status_code == 303
    path, _, rest = response.headers["location"].partition("?msg=")
    assert path == "/settings"
    message, _, anchor = rest.partition("#")
    assert anchor == "github"
    return unquote(message)


# --- The manifest and the state ---------------------------------------------------------------


def test_the_manifest_asks_for_exactly_what_the_deployer_wants(golem):
    wanted = {"contents": "write", "actions": "read"}
    m = github.manifest(golem.settings, wanted)
    assert m == {
        "name": "golem-unlaunched-dev",
        "url": "https://golem.unlaunched.dev",
        "redirect_url": "https://golem.unlaunched.dev/github/created",
        "setup_url": "https://golem.unlaunched.dev/github/installed",
        "public": False,
        "hook_attributes": {"url": "https://golem.unlaunched.dev/github/hook", "active": False},
        "default_permissions": wanted,
        "default_events": [],
    }


@pytest.mark.parametrize(
    ("domain", "name"),
    [
        ("unlaunched.dev", "golem-unlaunched-dev"),
        ("Box.Example.CO.UK", "golem-box-example-co-uk"),
        ("a-very-long-subdomain.of-a-long-domain.example", "golem-a-very-long-subdomain-of-a-l"),
        ("localhost", "golem-localhost"),
    ],
)
def test_the_app_is_named_after_the_boxs_domain_within_githubs_limit(domain, name):
    assert github.app_name(domain) == name and len(name) <= github.NAME_CHARS


def test_a_state_holds_for_an_hour_and_only_under_this_golems_key():
    state = github.make_state(KEY, 1000.0)
    assert github.state_ok(KEY, state, 1000.0) and github.state_ok(KEY, state, 1000.0 + github.STATE_SECONDS)
    assert not github.state_ok(KEY, state, 1001.0 + github.STATE_SECONDS)
    assert not github.state_ok(b"another golem's key", state, 1000.0)
    expires, _, signature = state.partition(".")
    assert not github.state_ok(KEY, f"{int(expires) + 9999}.{signature}", 1000.0)  # a later time needs a new signature
    for bad in ("", ".", "abc", f"{expires}.", f".{signature}", "9999999999.00"):
        assert not github.state_ok(KEY, bad, 1000.0)


def test_a_state_isnt_a_sign_in_token(golem, app):
    """Both are a time signed with the web app's key: neither may pass for the other."""
    from golem.web import Auth

    auth = Auth(golem.settings, golem.store)
    assert not github.state_ok(auth.key(), auth.token(), 0)
    assert not auth.valid(github.make_state(auth.key(), auth.clock()))


# --- What's wrong with a connected App --------------------------------------------------------


def test_what_a_connected_app_lacks_reads_as_what_to_do():
    ok = {"connected": True, "org": "unlaunched", "installed": True, "missing": [], "all_repos": True, "suspended": False}
    assert github.problems(ok) == []
    assert github.problems({**ok, "installed": False}) == ["It isn't installed on unlaunched yet: install it, for all repositories."]
    assert github.problems({**ok, "missing": ["pull_requests"]}) == ["It lacks pull requests: approve its permissions on GitHub."]
    assert github.problems({**ok, "missing": ["actions", "contents", "workflows"]})[0].startswith("It lacks actions, contents and workflows:")
    both = github.problems({**ok, "suspended": True, "all_repos": False})
    assert [line.split(":")[0] for line in both] == ["It's suspended on unlaunched", "It's installed on chosen repositories only, so a new project's repo isn't covered"]


# --- The card ---------------------------------------------------------------------------------


def test_signed_out_settings_shows_no_github_card_and_asks_the_deployer_nothing(golem):
    golem.deployer.github_fails = "must not be asked"
    client = TestClient(create_app(golem.settings, golem.store, golem.scheduler), base_url="https://golem.unlaunched.dev")
    page = client.get("/settings").text
    assert "id=github>" not in page
    assert "name=manifest" not in page and "must not be asked" not in page


def test_not_connected_the_card_posts_the_manifest_to_githubs_page_for_the_org(golem, app):
    where, manifest = connect_form(app)
    url = urlsplit(where)
    assert (url.scheme, url.netloc, url.path) == ("https", "github.com", "/organizations/unlaunched/settings/apps/new")
    assert manifest == github.manifest(golem.settings, golem.deployer.wanted)
    assert manifest["default_permissions"] == golem.deployer.wanted and manifest["public"] is False
    text = card(app)
    assert ">Connect GitHub</button>" in text and "Not connected." in text
    assert "Until then golem can’t reach GitHub." in text or "Until then golem can&#x27;t reach GitHub." in text
    assert "Disconnect" not in text


def test_with_the_token_variable_set_the_card_says_golem_uses_it_meanwhile(golem):
    hub = GitHub(golem.settings, golem.deployer, has_token=True)
    client = TestClient(create_app(golem.settings, golem.store, golem.scheduler, github=hub), base_url="https://golem.unlaunched.dev")
    sign_in(client)
    assert "Until then golem uses GOLEM_GITHUB_TOKEN." in card(client)


def test_a_refresh_of_the_pages_regions_doesnt_ask_the_deployer(golem, app):
    golem.deployer.github_fails = "must not be asked"
    assert set(app.get("/settings?parts=work,golem").json()) == {"work", "golem"}


def test_a_deployer_that_cant_answer_is_said_on_the_card(golem, app):
    golem.deployer.github_fails = "the deployer didn't answer (ConnectError)"
    text = card(app)
    assert "Couldn&#x27;t ask the deployer: the deployer didn&#x27;t answer (ConnectError)" in text
    assert "Connect GitHub" not in text


def test_without_a_deployer_the_card_says_github_is_off(golem):
    hub = GitHub(golem.settings, OfflineDeployer("http://{slug}.localhost"))
    client = TestClient(create_app(golem.settings, golem.store, golem.scheduler, github=hub), base_url="https://golem.unlaunched.dev")
    sign_in(client)
    text = card(client)
    assert "Off: this golem runs without GitHub." in text and "<form" not in text


def test_connected_but_not_installed_the_card_sends_to_install(golem, app):
    asyncio.run(golem.deployer.github_connect("code"))
    text = card(app)
    assert "golem unlaunched.dev: made, not installed on unlaunched yet." in text
    assert "<a class=button href='https://github.com/apps/golem-unlaunched-dev/installations/new'>Install on unlaunched</a>" in text
    assert ">Check again</button>" in text and ">Disconnect</button>" in text and "Connect GitHub</button>" not in text


def test_connected_and_installed_the_card_says_so_and_what_it_lacks(golem, app):
    asyncio.run(golem.deployer.github_connect("code"))
    golem.deployer.app.update(installed=True, all_repos=True, suspended=False)
    text = card(app)
    assert "golem unlaunched.dev: connected, and installed on unlaunched." in text
    assert "To fix" not in text and "Check again" not in text and ">Disconnect</button>" in text

    golem.deployer.app.update(missing=["workflows"], all_repos=False)
    app.hub._status = None  # the status is kept for half a minute
    text = card(app)
    assert "golem unlaunched.dev: installed on unlaunched." in text and "To fix" in text
    assert "It lacks workflows: approve its permissions on GitHub. It&#x27;s installed on chosen repositories only" in text


def test_an_apps_name_and_address_from_github_cant_break_the_page(golem, app):
    asyncio.run(golem.deployer.github_connect("code"))
    golem.deployer.app.update(name="<script>x</script>", url="javascript:alert(1)", install_url="'><script>y</script>")
    text = card(app)
    assert "<script>" not in text and "javascript:" not in text


# --- Coming back from GitHub ------------------------------------------------------------------


def test_coming_back_with_the_code_connects_and_goes_on_to_install(golem, app, tokens):
    asyncio.run(tokens.get("trees", "write"))  # the empty old way, remembered for a minute
    r = app.get(f"/github/created?code=abc123&state={state_of(app)}", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "https://github.com/apps/golem-unlaunched-dev/installations/new"
    assert golem.deployer.codes == ["abc123"]
    assert tokens.unconnected_at is None  # forgotten: the next step asks the deployer, not a minute from now


def test_a_return_without_this_golems_state_connects_nothing(golem, app):
    for state in ("", "nope", github.make_state(KEY, 2_000_000_000)):
        r = app.get(f"/github/created?code=abc123&state={state}", follow_redirects=False)
        assert said(r) == "That didn't start from this page, or took over an hour: Connect GitHub again."
    assert golem.deployer.codes == []


def test_a_return_while_signed_out_connects_nothing(golem, app):
    state = state_of(app)
    app.cookies.clear()
    r = app.get(f"/github/created?code=abc123&state={state}", follow_redirects=False)
    assert said(r) == "Sign in, then Connect GitHub again."
    assert golem.deployer.codes == []


@pytest.mark.parametrize("code", ["", "has space", "a/b", "x" * 256, "<script>"])
def test_a_code_of_the_wrong_shape_never_reaches_the_deployer(golem, app, code):
    r = app.get("/github/created", params={"code": code, "state": state_of(app)}, follow_redirects=False)
    assert said(r) == "Couldn't connect GitHub: that isn't a code from GitHub: start again from Connect GitHub"
    assert golem.deployer.codes == []


def test_the_deployer_refusing_the_code_is_said_on_settings(golem, app):
    state = state_of(app)
    golem.deployer.github_fails = "GitHub doesn't know that code: it works once, within an hour. Start again from Connect GitHub"
    r = app.get(f"/github/created?code=abc123&state={state}", follow_redirects=False)
    assert said(r) == "Couldn't connect GitHub: " + golem.deployer.github_fails


def test_coming_back_from_installing_asks_github_afresh_and_uses_nothing_in_the_address(golem, app, tokens):
    asyncio.run(golem.deployer.github_connect("code"))
    assert "not installed" in card(app)
    golem.deployer.app.update(installed=True, all_repos=True, suspended=False)
    r = app.get("/github/installed?installation_id=999&setup_action=install", follow_redirects=False)
    assert said(r) == "GitHub is connected and installed."
    assert golem.deployer.asked_fresh == 1
    assert "connected, and installed on unlaunched" in card(app)  # at once, not when the kept status runs out


def test_coming_back_from_installing_on_chosen_repos_says_whats_wrong(golem, app):
    asyncio.run(golem.deployer.github_connect("code"))
    golem.deployer.app.update(installed=True, all_repos=False, suspended=False)
    r = app.get("/github/installed", follow_redirects=False)
    assert said(r).startswith("GitHub is connected: it's installed on chosen repositories only")


def test_the_install_return_signed_out_asks_nothing(golem, app):
    app.cookies.clear()
    r = app.get("/github/installed?installation_id=1", follow_redirects=False)
    assert said(r) == "Sign in to see GitHub's settings."
    assert golem.deployer.asked_fresh == 0


# --- The card's buttons -----------------------------------------------------------------------


def test_check_again_asks_github_afresh(golem, app):
    asyncio.run(golem.deployer.github_connect("code"))
    where = act(app, action="github-check", back="/settings#github")
    assert unquote(where) == "/settings?msg=GitHub is connected: it isn't installed on unlaunched yet: install it, for all repositories.#github"
    assert golem.deployer.asked_fresh == 1


def test_disconnect_forgets_the_app_and_says_where_to_delete_it(golem, app, tokens):
    asyncio.run(golem.deployer.github_connect("code"))
    golem.deployer.app["installed"] = True
    assert (asyncio.run(tokens.get("trees", "write"))).startswith("ghs_trees_write_")
    where = act(app, action="github-disconnect", back="/settings#github")
    assert unquote(where) == "/settings?msg=Disconnected. The App is still on GitHub: delete it at https://github.com/apps/golem-unlaunched-dev/advanced#github"
    assert golem.deployer.app is None and tokens.held == {}
    assert ">Connect GitHub</button>" in card(app)


def test_the_cards_buttons_need_a_sign_in(golem, app):
    asyncio.run(golem.deployer.github_connect("code"))
    app.cookies.clear()
    assert unquote(act(app, action="github-disconnect")) == "/?msg=Sign in first."
    assert golem.deployer.app is not None


# --- Now's news --------------------------------------------------------------------------------


def news(golem, has_token=False) -> str:
    return asyncio.run(GitHub(golem.settings, golem.deployer, has_token=has_token).news())


def test_now_says_so_while_nothing_is_connected(golem, app):
    line = "GitHub isn't connected, so nothing can be built or shipped: connect it in Settings."
    assert news(golem) == line
    assert html.escape(line) in app.get("/").text
    assert news(golem, has_token=True) == ""  # the old way still works


def test_now_says_what_a_connected_app_needs(golem):
    asyncio.run(golem.deployer.github_connect("code"))
    assert news(golem) == "golem's GitHub App needs you, in Settings. It isn't installed on unlaunched yet: install it, for all repositories."
    assert news(golem, has_token=True) == ""  # until it's installed, the token still does the work
    golem.deployer.app.update(installed=True, all_repos=True, suspended=True)
    assert news(golem, has_token=True) == "golem's GitHub App needs you, in Settings. It's suspended on unlaunched: unsuspend it on GitHub."
    golem.deployer.app.update(suspended=False)
    assert news(golem) == ""


def test_now_says_nothing_of_github_it_cant_ask_about_or_doesnt_use(golem):
    golem.deployer.github_fails = "the deployer didn't answer (ConnectError)"
    assert news(golem) == ""
    assert asyncio.run(GitHub(golem.settings, OfflineDeployer("http://{slug}.localhost")).news()) == ""


def test_the_status_is_asked_for_once_in_half_a_minute(golem):
    clock = Clock()
    hub = GitHub(golem.settings, golem.deployer, now=clock)
    assert not asyncio.run(hub.status())["connected"]
    asyncio.run(golem.deployer.github_connect("code"))
    assert not asyncio.run(hub.status())["connected"]  # kept
    clock.at += github.STATUS_FOR
    assert asyncio.run(hub.status())["connected"]
