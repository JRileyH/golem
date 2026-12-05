"""A project's releases: each good live deploy, remembered with its commit and its images."""

import json
from dataclasses import replace
from datetime import datetime

from test_api import ADMIN, AUTH, SHA, FakeSource, Harness
from test_fetch import VALID, build, harness

from deployer import deploy

OTHER_SHA = "f" * 40
GHCR = VALID.replace("golem.local/hello", "ghcr.io/unlaunched/hello")


def releases(h: Harness, slug="hello") -> list[dict]:
    return h.client.get("/status", params={"slug": slug}, headers=AUTH).json()["releases"]


def test_a_good_deploy_is_recorded_with_its_commit_time_and_image_ids(tmp_path):
    h = harness(tmp_path, artifact=build(tmp_path))
    assert releases(h) == []
    assert h.deploy().status_code == 200
    (release,) = releases(h)
    assert release["sha"] == SHA
    assert release["images"] == {f"golem.local/hello:{SHA}": f"sha256:golem.local/hello:{SHA}"}  # the official images aren't the project's
    assert datetime.fromisoformat(release["deployed_at"]).tzinfo is not None
    assert json.loads((tmp_path / "projects" / "hello" / "releases.json").read_text()) == [release]


def test_each_good_deploy_adds_one_oldest_first(tmp_path):
    h = Harness(tmp_path, FakeSource(VALID))
    for sha in (SHA, OTHER_SHA, SHA):
        assert h.deploy(sha=sha).status_code == 200
    assert [r["sha"] for r in releases(h)] == [SHA, OTHER_SHA, SHA]


def test_a_deploy_that_fails_or_is_refused_adds_none(tmp_path):
    h = Harness(tmp_path, FakeSource(VALID), verify=lambda slug, cookie="": "HTTP 502")
    assert h.deploy().status_code == 502
    assert releases(h) == []  # deployed, and never answered: not a release
    h = Harness(tmp_path / "b", FakeSource(VALID, failing=["build: failure"]))
    assert h.deploy().status_code == 422
    h = harness(tmp_path / "c")  # no image
    assert h.deploy().status_code == 422
    assert not list(tmp_path.rglob("releases.json"))


def test_a_preview_is_not_a_release(tmp_path):
    h = Harness(tmp_path, FakeSource(VALID))
    assert h.variant().status_code == 200
    assert releases(h) == [] and not list(tmp_path.rglob("releases.json"))


def test_each_project_has_its_own(tmp_path):
    h = Harness(tmp_path, FakeSource(VALID))
    h.deploy("hello")
    h.deploy("trees", OTHER_SHA)
    assert [r["sha"] for r in releases(h)] == [SHA]
    assert list(releases(h, "trees")[0]["images"]) == [f"golem.local/trees:{OTHER_SHA}"]


def test_a_project_still_on_ghcr_records_its_pinned_image(tmp_path):
    h = Harness(tmp_path, FakeSource(GHCR))
    h.deployer.settings = replace(h.settings, policy=replace(h.settings.policy, ghcr=True))  # a box that still has its registry token
    assert h.deploy().status_code == 200
    assert list(releases(h)[0]["images"]) == [f"ghcr.io/unlaunched/hello:{SHA}"]


def test_only_the_latest_are_remembered(tmp_path, monkeypatch):
    monkeypatch.setattr(deploy, "MAX_RELEASES", 3)
    h = Harness(tmp_path, FakeSource(VALID))
    shas = [f"{n:040x}" for n in range(5)]
    for sha in shas:
        h.deploy(sha=sha)
    assert [r["sha"] for r in releases(h)] == shas[-3:]


def test_deleting_a_project_forgets_its_releases(tmp_path):
    h = Harness(tmp_path, FakeSource(VALID))
    h.deploy()
    assert h.delete(headers=ADMIN).status_code == 200
    assert releases(h) == []
