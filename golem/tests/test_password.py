"""Changing golem's password from Settings, and resetting a forgotten one on the box."""

from dataclasses import replace
from urllib.parse import unquote

from starlette.testclient import TestClient

from golem.web import COOKIE, create_app

BASE = "https://golem.unlaunched.dev"
NEW = "correct horse battery"


def client(golem, settings=None):
    return TestClient(create_app(settings or golem.settings, golem.store, golem.scheduler), base_url=BASE)


def sign_in(c, password="pw"):
    return c.post("/login", data={"password": password, "back": "/settings"}, follow_redirects=False)


def change(c, current="pw", new=NEW, repeat=None):
    r = c.post("/password", data={"current": current, "new": new, "repeat": new if repeat is None else repeat,
                                  "back": "/settings#password"}, follow_redirects=False)  # fmt: skip
    assert r.status_code in (303, 403)
    return unquote(r.headers.get("location", "")), r


def signed_in(c):
    return "Sign out" in c.get("/settings").text


def test_settings_has_a_password_card_and_signing_in_says_how_to_reset_one(golem):
    c = client(golem)
    assert "Forgot it? Set a new GOLEM_WEB_PASSWORD in .env on golem's box and run just up." in c.get("/settings").text
    sign_in(c)
    html = c.get("/settings").text
    assert "<section class='card settings group' id=password><h2>Password</h2>" in html
    assert "<form method=post action=/password" in html and "Changing it signs out every other device." in html


def test_a_new_password_signs_out_every_other_device_and_keeps_this_one(golem):
    here, there = client(golem), client(golem)
    sign_in(here), sign_in(there)
    where, _ = change(here)
    assert where == "/settings?msg=Password changed. Every other device is signed out.#password"
    assert signed_in(here) and not signed_in(there)
    assert "Wrong password." in unquote(sign_in(there).headers["location"])
    assert COOKIE in sign_in(there, NEW).cookies and signed_in(there)
    assert signed_in(client(golem)) is False  # a new device starts signed out


def test_a_change_needs_the_current_password_a_long_enough_new_one_typed_twice_and_a_sign_in(golem):
    c = client(golem)
    sign_in(c)
    assert change(c, current="nope")[0].endswith("msg=Wrong current password.#password")
    assert change(c, new="short", repeat="short")[0].endswith("msg=The new password needs at least 12 characters.#password")
    assert change(c, repeat=NEW + "!")[0].endswith("msg=The new passwords don't match.#password")
    assert COOKIE in sign_in(client(golem)).cookies  # nothing changed: pw still works
    out = client(golem)
    assert change(out)[1].status_code == 403
    assert COOKIE in sign_in(client(golem)).cookies


def test_a_forgotten_password_is_reset_by_a_new_one_on_the_box(golem):
    c = client(golem)
    sign_in(c), change(c)
    assert COOKIE in sign_in(client(golem), NEW).cookies
    assert COOKIE not in sign_in(client(golem), "pw").cookies
    # The same box restarted with the same GOLEM_WEB_PASSWORD keeps the one set from Settings...
    assert COOKIE in sign_in(client(golem, replace(golem.settings)), NEW).cookies
    # ...and with a new one, that one's the password.
    box = replace(golem.settings, web_password="a new one on the box")
    assert COOKIE in sign_in(client(golem, box), "a new one on the box").cookies
    assert COOKIE not in sign_in(client(golem, box), NEW).cookies


def test_the_stored_password_is_hashed(golem):
    c = client(golem)
    sign_in(c), change(c)
    assert NEW not in golem.store.get("web_password")
