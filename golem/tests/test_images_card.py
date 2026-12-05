"""Settings → General → Images: how many of each project's releases keep their image on the box,
and about what they weigh (home.images_card, control.images_keep)."""

import asyncio
import json
import re
from urllib.parse import unquote

import httpx
import pytest
from starlette.testclient import TestClient
from test_web import act, sign_in

from golem import home
from golem.deployer_client import DeployerClient, DeployerError, OfflineDeployer
from golem.web import create_app

GB = 2**30
MB = 2**20


@pytest.fixture
def app(golem):
    client = TestClient(create_app(golem.settings, golem.store, golem.scheduler, golem.bot), base_url="https://golem.unlaunched.dev")
    sign_in(client)
    return client


def card(client) -> str:
    page = client.get("/settings").text
    found = re.search(r"<section class='card settings group' id=images>.*?</section>", page, re.S)
    assert found, "no Images card on Settings"
    return found.group(0)


def said(location: str) -> str:
    path, _, rest = location.partition("?msg=")
    message, _, anchor = rest.partition("#")
    assert (path, anchor) == ("/settings", "images")
    return unquote(message)


def test_the_card_shows_the_number_kept_and_about_what_the_images_weigh(golem, app):
    golem.deployer.kept = [{"slug": "mimic", "images": 3, "bytes": GB}, {"slug": "trees", "images": 1, "bytes": 200 * MB}, {"slug": "new", "images": 0, "bytes": 0}]
    found = card(app)
    assert "<h2>Images</h2>" in found and "Images kept per project" in found
    assert "<option selected>3</option>" in found and found.count("<option") == 20  # 1 to 20, 3 to start
    assert "The images of each project&#x27;s latest 3 releases stay on this box, the live one included. Older ones go at a project&#x27;s next deploy." in found
    assert "About 1.2 GB: 4 images of 2 projects." in found
    assert "<summary>How it works</summary>" in found
    page = app.get("/settings").text
    assert page.index("id=github>") < page.index("id=images>") < page.index("id=work")  # after GitHub, before Work


def test_one_image_of_one_project_reads_right(golem, app):
    golem.deployer.kept = [{"slug": "mimic", "images": 1, "bytes": 310 * MB}]
    assert "About 310 MB: 1 image of 1 project." in card(app)


def test_a_box_with_no_project_images_says_so(golem, app):
    assert "No project&#x27;s image is on this box yet." in card(app)


def test_keeping_one_says_only_the_live_one_stays(golem, app):
    golem.deployer.keep = 1
    found = card(app)
    assert "<option selected>1</option>" in found and "Only the live release&#x27;s image stays on this box." in found


def test_picking_a_number_sets_it_on_the_deployer(golem, app):
    assert said(act(app, action="images-keep", value="5", back="/settings#images")) == "Each project keeps the images of its latest 5 releases, from its next deploy."
    assert golem.deployer.keep == 5 and "<option selected>5</option>" in card(app)
    assert said(act(app, action="images-keep", value="1", back="/settings#images")) == "Each project keeps only its live release's image, from its next deploy."
    assert golem.deployer.keep == 1


@pytest.mark.parametrize("value", ["0", "21", "-1", "three", "", "2.5", "1e1"])
def test_a_number_out_of_range_is_refused_with_its_message(golem, app, value):
    assert said(act(app, action="images-keep", value=value, back="/settings#images")) == "Pick 1 to 20 images."
    assert golem.deployer.keep == 3


def test_setting_it_needs_a_sign_in(golem, app):
    app.cookies.clear()
    assert unquote(act(app, action="images-keep", value="5")) == "/?msg=Sign in first."
    assert golem.deployer.keep == 3


def test_signed_out_settings_shows_no_card_and_asks_the_deployer_nothing(golem):
    client = TestClient(create_app(golem.settings, golem.store, golem.scheduler, golem.bot), base_url="https://golem.unlaunched.dev")
    assert "id=images>" not in client.get("/settings").text and golem.deployer.images_asked == 0


def test_a_refresh_of_the_pages_regions_doesnt_ask_the_deployer(golem, app):
    app.get("/settings?parts=work,golem")
    assert golem.deployer.images_asked == 0
    app.get("/settings")
    assert golem.deployer.images_asked == 1


def test_a_deployer_that_cant_answer_is_said_on_the_card_and_on_the_toast(golem, app):
    golem.deployer.images_fail = "the deployer didn't answer (ConnectError)"
    found = card(app)
    assert "Couldn&#x27;t ask the deployer: the deployer didn&#x27;t answer (ConnectError)" in found and "<select" not in found
    assert said(act(app, action="images-keep", value="5", back="/settings#images")) == "the deployer didn't answer (ConnectError)"


def test_without_a_deployer_the_card_says_so():
    found = home.images_card(asyncio.run(OfflineDeployer("http://{slug}.localhost").images()))
    assert "Off: this golem runs without a deployer." in found and "<select" not in found


def test_what_the_deployer_says_cant_break_the_page():
    found = home.images_card({"error": "<script>alert(1)</script>"})
    assert "<script>" not in found and "&lt;script&gt;" in found


def test_the_client_asks_with_the_plain_secret_and_sets_with_the_admin_one():
    seen = []

    def handler(request):
        seen.append((request.method, request.url.path, request.headers.get("x-deployer-admin-secret"), json.loads(request.content) if request.content else None))
        if request.url.path == "/images":
            return httpx.Response(200, json={"ok": True, "keep": 3, "min": 1, "max": 20, "projects": [], "bytes": 0})
        if json.loads(request.content)["keep"] == 99:
            return httpx.Response(422, json={"ok": False, "reasons": ["keep must be a whole number from 1 to 20"]})
        return httpx.Response(200, json={"ok": True, "keep": 5})

    client = httpx.AsyncClient(base_url="http://deployer:8000", headers={"X-Deployer-Secret": "s"}, transport=httpx.MockTransport(handler))
    d = DeployerClient("http://deployer:8000", "s", "admin", client)
    assert asyncio.run(d.images()) == {"keep": 3, "min": 1, "max": 20, "projects": [], "bytes": 0}
    assert asyncio.run(d.images_keep(5)) == {"keep": 5}
    with pytest.raises(DeployerError, match="^keep must be a whole number from 1 to 20$"):
        asyncio.run(d.images_keep(99))
    assert seen == [("GET", "/images", None, None), ("POST", "/images/keep", "admin", {"keep": 5}), ("POST", "/images/keep", "admin", {"keep": 99})]
