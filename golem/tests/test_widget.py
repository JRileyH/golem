"""golem's widget (widget.py): a panel on golem's apps, only where the Architect is signed in."""

from __future__ import annotations

import asyncio
import json
import re

import pytest
from starlette.testclient import TestClient
from test_flow import by_label
from test_trials import a_trial, keeps_previews, trees

from golem import pointing, widget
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
    assert js.count("postMessage") == 1 and "frame.contentWindow.postMessage(m, GOLEM)" in js  # what it tells, only golem's panel hears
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
    assert "role=tab data-tab=ask aria-selected=false>Ask</button>" in html  # tabs, so it can do more
    assert "role=tab data-tab=staged aria-selected=false>Staged</button>" in html
    assert "role=tab data-tab=trials aria-selected=true>Trials <span class=count>1</span></button>" in html  # what's waiting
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


POINTED = {"page": {"url": f"https://{SITE}/settings", "title": "Trees", "width": 1280, "height": 800, "dark": False},
           "elements": [{"selector": "main > button.reset", "tag": "button", "text": "Reset", "html": '<button class="reset">Reset</button>',
                         "attrs": {"class": "reset"}, "style": {"color": "rgb(0, 0, 0)"}, "box": "10,20 88×32"}]}  # fmt: skip


def test_asking_from_the_widget_starts_a_job_with_the_page_and_what_was_pointed_at(golem, app):
    trees(golem)
    sign_in(app)
    html = app.get(f"/widget/{SITE}").text
    assert "role=tab data-tab=ask aria-selected=true>Ask</button>" in html  # nothing waiting: Ask
    assert f"<form method=post action='/widget/{SITE}/ask' class=ask>" in html and "Point at something" in html
    golem.harness.script = by_label({"request": [{"workflow": "change", "title": "Blue Reset Button"}]})

    r = app.post(f"/widget/{SITE}/ask", data={"text": "this should be blue", "pointed": json.dumps(POINTED)}, follow_redirects=False)
    [job] = golem.store.change_jobs("trees")
    assert r.headers["location"] == f"/widget/{SITE}?msg=Started%20job%20%23{job.id}%3A%20Blue%20Reset%20Button.&asked={job.id}"
    assert job.request == "this should be blue"  # their words, as they said them; what they pointed at rides apart
    assert [e.selector for e in pointing.loads(job.pointed).elements] == ["main > button.reset"]
    asked = golem.harness.calls[0].prompt  # the call that titles it hears where, too
    assert "this should be blue\n\n(Asked on the page /settings of the site, pointing at the button “Reset”.)" in asked

    back = app.get(r.headers["location"]).text
    assert config(back)["asked"] and f"Started job #{job.id}: Blue Reset Button. <a href='/p/trees/jobs/{job.id}'" in back  # the draft goes; the job's own address
    page = app.get(f"/jobs/{job.id}").text
    assert f"Asked from golem's widget on <a href='https://{SITE}/settings'" in page and "<code>main &gt; button.reset</code>" in page

    asyncio.run(golem.finish())
    told = [c.prompt for c in golem.harness.calls if "The Architect's request that started this job" in c.prompt]
    assert told and all("> this should be blue\n\nThey asked it from golem's widget" in t for t in told)  # every agent step
    assert '1. `main > button.reset`: a `button` saying "Reset"' in told[0] and '<button class="reset">Reset</button>' in told[0]


def test_the_widget_takes_a_request_only_signed_in_from_golems_own_panel(golem, app):
    trees(golem)
    ask = {"text": "make it blue", "pointed": json.dumps(POINTED)}
    assert "msg=Sign%20in%20first." in app.post(f"/widget/{SITE}/ask", data=ask, follow_redirects=False).headers["location"]
    sign_in(app)
    r = app.post(f"/widget/{SITE}/ask", data=ask, headers={"Origin": f"https://{SITE}"}, follow_redirects=False)
    assert "msg=Sign%20in%20first." in r.headers["location"]  # a form on the app's own page isn't golem's
    r = app.post("/widget/elsewhere.example.com/ask", data=ask, follow_redirects=False)
    assert r.headers["location"] == "/widget/elsewhere.example.com?msg=golem%20can%27t%20take%20that%20here."
    assert "Write%20something%20first." in app.post(f"/widget/{SITE}/ask", data={"text": " "}, follow_redirects=False).headers["location"]
    assert golem.store.change_jobs("trees") == []
