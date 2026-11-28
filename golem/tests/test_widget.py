"""golem's widget (widget.py): a panel on golem's apps, only where the Architect is signed in."""

from __future__ import annotations

import asyncio
import json
import re

import pytest
from starlette.testclient import TestClient
from test_trials import a_trial, keeps_previews, trees

from golem import widget
from golem.web import create_app

SITE = "trees.unlaunched.dev"


@pytest.fixture
def app(golem):
    return TestClient(create_app(golem.settings, golem.store, golem.scheduler, golem.bot), base_url="https://golem.unlaunched.dev")


def sign_in(client):
    return client.post("/login", data={"password": "pw", "back": "/"}, follow_redirects=False)


def config(html: str) -> dict:
    """What the panel's script was told (widget.page)."""
    return json.loads(re.search(r"const GOLEM = (\{.*?\});", html)[1])


def test_the_script_does_nothing_without_the_widgets_cookie_and_hears_only_golem(app):
    r = app.get("/widget.js")
    assert r.headers["content-type"].startswith("text/javascript") and r.headers["cache-control"] == "public, max-age=300"
    js = r.text
    assert 'const GOLEM = "https://golem.unlaunched.dev"' in js
    assert "golem-widget=1" in js and js.index("golem-widget=1") < js.index("createElement")  # nothing made without it
    assert "e.origin !== GOLEM || e.source !== frame.contentWindow" in js  # the panel's word, and no one else's
    assert "postMessage" not in js  # it tells the panel nothing
    assert "/widget/${encodeURIComponent(location.host)}" in js and 'attachShadow({ mode: "closed" })' in js


def test_signing_in_shows_the_widget_on_golems_apps_and_signing_out_or_settings_hide_it(app):
    cookies = sign_in(app).headers.get_list("set-cookie")
    shown = next(c for c in cookies if c.startswith("golem-widget="))
    assert shown.startswith("golem-widget=1;") and "Domain=unlaunched.dev" in shown and "HttpOnly" not in shown
    assert "Widget: on" in app.get("/settings").text
    off = app.post("/act", data={"action": "widget", "value": "off", "back": "/settings"}, follow_redirects=False)
    assert 'golem-widget="";' in off.headers["set-cookie"] and "Max-Age=0" in off.headers["set-cookie"]
    assert "Widget: off" in app.get("/settings").text
    on = app.post("/act", data={"action": "widget", "value": "on", "back": "/settings"}, follow_redirects=False)
    assert on.headers["set-cookie"].startswith("golem-widget=1;")
    gone = app.post("/logout", data={"back": "/"}, follow_redirects=False).headers.get_list("set-cookie")
    assert any(c.startswith('golem-widget="";') for c in gone)


def test_only_golems_apps_may_frame_the_panel_and_no_one_may_frame_golems_pages(golem, app):
    trees(golem)
    r = app.get(f"/widget/{SITE}")
    assert r.headers["content-security-policy"] == "frame-ancestors https://*.unlaunched.dev"
    for path in ("/settings", "/p/trees", "/trials", "/"):
        assert app.get(path, follow_redirects=False).headers["content-security-policy"] == "frame-ancestors 'none'", path


def test_signed_out_the_panel_tells_the_page_to_drop_it_and_the_cookie_goes(golem, app):
    trees(golem)
    r = app.get(f"/widget/{SITE}")
    assert config(r.text)["signedIn"] is False and "Trial" not in r.text.split("<script>")[0]
    assert r.headers["set-cookie"].startswith('golem-widget="";')
    assert 'tell({golem: "hide"})' in r.text and config(r.text)["parent"] == "https://trees.unlaunched.dev"  # it speaks only to that site


def test_the_panel_shows_a_trials_arms_lets_the_site_show_either_and_picks_one(golem, app):
    trees(golem)
    keeps_previews(golem)
    sign_in(app)
    assert "No trial waiting on Trees." in app.get(f"/widget/{SITE}").text
    assert "isn't one of golem's projects" in app.get("/widget/elsewhere.example.com").text
    trial, (a, b) = asyncio.run(a_trial(golem))
    asyncio.run(golem.finish())

    html = app.get(f"/widget/{SITE}").text
    assert "role=tab data-tab=staged aria-selected=true>Staged</button>" in html  # tabs, so it can do more
    assert "role=tab data-tab=trials aria-selected=false>Trials <span class=count>1</span></button>" in html
    assert "Trial 1: Quiz Mode" in html and "<b>A</b> Claude power" in html and "<b>B</b> OpenCode free" in html
    assert "<button class='view on' data-view=''>Live</button>" in html  # no cookie: the live site
    assert "data-view='t1a'>A · Claude power</button>" in html and "data-view='t1b'>B · OpenCode free</button>" in html
    told = config(html)
    assert (told["cookie"], told["domain"], told["secure"], told["stale"]) == ("golem-trees", "unlaunched.dev", True, False)
    app.cookies.set("golem-trees", "t1b", domain="golem.unlaunched.dev")
    assert "<button class='view on' data-view='t1b'>" in app.get(f"/widget/{SITE}").text  # what this browser sees there

    r = app.post("/act", data={"action": "trial-pick", "trial": trial.id, "value": "b", "note": "B reads better", "back": f"/widget/{SITE}"},
                 follow_redirects=False)  # fmt: skip
    assert r.headers["location"].startswith(f"/widget/{SITE}?msg=Trial%201%3A%20you%20picked%20arm%20B")
    html = app.get(r.headers["location"]).text
    told = config(html)
    assert told["stale"] and told["acted"]  # B's preview is gone: the site goes back to live, and reloads
    assert "No trial waiting on Trees." in html and "Trial 1: you picked arm B." in html


def test_a_site_is_a_project_only_by_its_own_name_under_golems_domain():
    assert widget.slug_of("trees.unlaunched.dev", "unlaunched.dev") == "trees"
    assert widget.slug_of("trees.localhost:8800", "localhost") == "trees"
    for site in ("unlaunched.dev", "a.b.unlaunched.dev", "trees.unlaunched.dev.evil.com", "evilunlaunched.dev", ""):
        assert widget.slug_of(site, "unlaunched.dev") == "", site


def test_workers_know_where_the_widget_is(golem):
    golem.store.add_project("trees", "Trees", "Tree flashcards.")
    job = golem.store.add_job("trees", "change", "x", "feature")
    env = golem.scheduler.worker_env(golem.store.project("trees"), job)
    assert env["GOLEM_WIDGET"] == "https://golem.unlaunched.dev/widget.js"
