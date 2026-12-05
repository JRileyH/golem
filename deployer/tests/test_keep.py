"""Keeping N: after a good deploy a project's old images leave Docker, and only its own."""

import json
import subprocess

import pytest
from test_api import ADMIN, ADMIN_SECRET, AUTH, SECRET, SHA, FakeSource, Harness
from test_fetch import VALID, harness
from test_images import MB

from deployer import compose
from deployer.images import project_of

SHAS = [f"{n:040x}" for n in range(1, 9)]  # eight commits, oldest first
KEEP_REASON = "keep must be a whole number from 1 to 20"


def own(sha: str, slug="hello") -> str:
    return f"golem.local/{slug}:{sha}"


def building(tmp_path, text=VALID) -> Harness:
    """A box whose every commit's image is already in Docker when it deploys: as if just fetched."""
    h = harness(tmp_path, text)
    real = h.deployer.images.ensure

    def ensure(slug, sha, project):
        h.docker.held |= set(compose.own_images(slug, sha, project))
        return real(slug, sha, project)

    h.deployer.images.ensure = ensure
    return h


def set_keep(h: Harness, keep, headers=ADMIN):
    return h.client.post("/images/keep", json={"keep": keep}, headers=headers)


def held(h: Harness, slug="hello") -> list[str]:
    return sorted(name for name in h.docker.held if project_of(name.partition("@")[0].rpartition(":")[0] or name, "unlaunched") == slug)


# --- What survives a deploy ----------------------------------------------------------------------


def test_the_live_image_and_the_releases_before_it_survive_up_to_the_number_kept(tmp_path):
    h = building(tmp_path)
    for n, sha in enumerate(SHAS[:5], start=1):
        r = h.deploy(sha=sha)
        assert r.status_code == 200
        assert held(h) == [own(s) for s in SHAS[max(0, n - 3) : n]]  # three by default: the live one and two before
    assert r.json()["pruned"] == [own(SHAS[1])]
    assert "pruned" not in h.deploy(sha=SHAS[4]).json()  # nothing to remove, nothing said


@pytest.mark.parametrize("keep", [1, 2, 5])
def test_the_number_kept_is_the_architects(tmp_path, keep):
    h = building(tmp_path)
    assert set_keep(h, keep).json() == {"ok": True, "keep": keep}
    for sha in SHAS:
        h.deploy(sha=sha)
    assert held(h) == [own(s) for s in SHAS[-keep:]]


def test_keeping_one_never_removes_the_live_image(tmp_path):
    h = building(tmp_path)
    set_keep(h, 1)
    for sha in SHAS[:3]:
        h.deploy(sha=sha)
        assert held(h) == [own(sha)]


def test_a_commit_deployed_twice_counts_once(tmp_path):
    """Back to an earlier release and forward again: still the latest three commits."""
    h = building(tmp_path)
    for sha in (SHAS[0], SHAS[1], SHAS[2], SHAS[1], SHAS[2], SHAS[1]):
        h.deploy(sha=sha)
    assert held(h) == [own(s) for s in SHAS[:3]]
    h.deploy(sha=SHAS[3])
    assert held(h) == [own(s) for s in SHAS[1:4]]


def test_a_failed_deploy_removes_nothing(tmp_path):
    h = building(tmp_path)
    set_keep(h, 1)
    h.deploy(sha=SHAS[0])
    h.deployer.verify = lambda slug, cookie="": "HTTP 502"
    assert h.deploy(sha=SHAS[1]).status_code == 502
    assert held(h) == [own(SHAS[0]), own(SHAS[1])]  # the last good release is still there to go back to


def test_a_running_previews_image_survives(tmp_path):
    h = building(tmp_path)
    set_keep(h, 1)
    h.deploy(sha=SHAS[0])
    assert h.variant(sha=SHAS[1]).status_code == 200
    h.deploy(sha=SHAS[2])
    assert held(h) == [own(SHAS[1]), own(SHAS[2])]  # the preview's, and the live one
    h.stop_variant()
    h.deploy(sha=SHAS[3])
    assert held(h) == [own(SHAS[3])]  # the preview is gone, and its image with the next deploy


def test_a_preview_removes_nothing(tmp_path):
    h = building(tmp_path)
    set_keep(h, 1)
    h.deploy(sha=SHAS[0])
    h.docker.held |= {own(SHAS[5])}
    assert h.variant(sha=SHAS[1]).status_code == 200
    assert own(SHAS[5]) in held(h)


def test_the_projects_second_image_goes_with_its_commit(tmp_path):
    h = building(tmp_path)
    set_keep(h, 1)
    for sha in SHAS[:2]:
        h.docker.held |= {f"golem.local/hello/worker:{sha}"}  # in the commit's build, with the project's image
        h.deploy(sha=sha)
    assert held(h) == [f"golem.local/hello/worker:{SHAS[1]}", own(SHAS[1])]


def test_the_first_prune_clears_the_projects_old_ghcr_images(tmp_path):
    h = building(tmp_path)
    old = {f"ghcr.io/unlaunched/hello:{SHAS[6]}", f"ghcr.io/unlaunched/hello/worker:{SHAS[6]}", "ghcr.io/unlaunched/hello:latest",
           "ghcr.io/unlaunched/hello@sha256:" + "a" * 64}  # fmt: skip
    h.docker.held |= old
    r = h.deploy(sha=SHAS[0])
    assert held(h) == [own(SHAS[0])]
    assert sorted(r.json()["pruned"]) == sorted(old)


def test_another_projects_images_and_the_boxs_others_are_never_touched(tmp_path):
    h = building(tmp_path)
    set_keep(h, 1)
    others = {
        own(SHAS[0], "trees"), own(SHAS[0], "hello-2"), f"golem.local/hello-2/hello:{SHAS[0]}", own(SHAS[0], "hell"),
        "ghcr.io/unlaunched/trees:latest", "ghcr.io/unlaunched/hello-2:1", "ghcr.io/evil/hello:1", "ghcr.io/unlaunched-x/hello:1",
        "ghcr.io/unlaunched/golem:edge", "ghcr.io/unlaunched/golem-deployer:edge",
        "nginx:1.29", "postgres:18", "hello:latest", "docker.io/library/hello:1", "localhost:5000/golem.local/hello:1", "traefik:v3.7.16",
    }  # fmt: skip
    h.docker.held |= others
    for sha in SHAS[:3]:
        h.deploy(sha=sha)
    assert set(h.docker.held) == {*others, own(SHAS[2])}
    assert all(name.startswith(("golem.local/hello:",)) for kind, name in [c for c in h.docker.calls if c[0] == "rmi"])


@pytest.mark.parametrize(
    ("repo", "slug"),
    [
        ("golem.local/hello", "hello"),
        ("golem.local/hello/worker", "hello"),
        ("ghcr.io/unlaunched/hello", "hello"),
        ("ghcr.io/unlaunched/hello/worker", "hello"),
        ("golem.local/hello-2", "hello-2"),
        ("ghcr.io/unlaunched/golem", ""),  # golem's own
        ("ghcr.io/unlaunched/golem-deployer", ""),
        ("ghcr.io/other/hello", ""),
        ("golem.local/hello/a/b", ""),
        ("golem.local/hello:1", ""),  # a repository has no tag
        ("Golem.local/hello", ""),
        ("docker.io/golem.local/hello", ""),
        ("nginx", ""),
        ("hello", ""),
        ("", ""),
    ],
)
def test_which_project_an_image_is(repo, slug):
    assert project_of(repo, "unlaunched") == slug


def test_an_image_a_container_still_uses_stays(tmp_path):
    h = building(tmp_path)
    set_keep(h, 1)
    h.deploy(sha=SHAS[0])
    h.docker.in_use = {own(SHAS[0])}
    r = h.deploy(sha=SHAS[1])
    assert r.status_code == 200 and "pruned" not in r.json()  # Docker refused; never forced
    assert held(h) == [own(SHAS[0]), own(SHAS[1])]
    h.docker.in_use = set()
    assert h.deploy(sha=SHAS[2]).json()["pruned"] == [own(SHAS[0]), own(SHAS[1])]  # gone the next time


def test_images_are_removed_by_name_so_one_two_commits_share_stays(tmp_path):
    """Two commits with the same build are one image under two names: only the old name goes."""
    h = building(tmp_path)
    set_keep(h, 1)
    h.deploy(sha=SHAS[0])
    h.deploy(sha=SHAS[1])
    assert [c for c in h.docker.calls if c[0] == "rmi"] == [("rmi", own(SHAS[0]))]


def test_pruning_that_fails_never_fails_the_deploy(tmp_path):
    h = building(tmp_path)
    h.deploy(sha=SHAS[0])
    h.docker.images_fail = True
    r = h.deploy(sha=SHAS[1])
    assert (r.status_code, "pruned" in r.json()) == (200, False)


def test_deleting_a_project_takes_its_images_and_no_others(tmp_path):
    h = building(tmp_path)
    h.deploy("hello", SHAS[0])
    h.deploy("trees", SHAS[0])
    h.docker.held |= {"ghcr.io/unlaunched/hello:old", "nginx:1.29"}
    assert h.delete("hello").status_code == 200
    assert set(h.docker.held) == {own(SHAS[0], "trees"), "nginx:1.29"}


# --- The number, and who may set it ----------------------------------------------------------------


def test_the_number_starts_at_three_and_is_kept_across_restarts(tmp_path):
    h = harness(tmp_path)
    assert h.deployer.images.keep == 3
    set_keep(h, 7)
    assert json.loads((tmp_path / "images.json").read_text()) == {"keep": 7}
    h.deployer.images.sweep()  # starting again empties the downloads, not the setting
    assert harness(tmp_path).deployer.images.keep == 7


@pytest.mark.parametrize("keep", [0, 21, -1, 100, "3", 3.0, 2.5, None, True, [3], {"keep": 3}])
def test_a_number_out_of_range_is_refused(tmp_path, keep):
    h = harness(tmp_path)
    r = set_keep(h, keep)
    assert (r.status_code, r.json()) == (422, {"ok": False, "reasons": [KEEP_REASON]})
    assert h.deployer.images.keep == 3


@pytest.mark.parametrize("keep", [1, 3, 20])
def test_the_ends_of_the_range_are_allowed(tmp_path, keep):
    h = harness(tmp_path)
    assert set_keep(h, keep).status_code == 200 and h.deployer.images.keep == keep


def test_the_body_is_exactly_the_number(tmp_path):
    h = harness(tmp_path)
    for body in ({}, {"keep": 3, "slug": "hello"}, [3]):
        r = h.client.post("/images/keep", json=body, headers=ADMIN)
        assert (r.status_code, r.json()["reasons"]) == (422, ["body must be a JSON object with exactly: keep"])


def test_a_worker_cannot_set_it(tmp_path):
    """The plain secret is the one workers hold."""
    h = harness(tmp_path)
    for headers in ({}, AUTH, {"X-Deployer-Admin-Secret": SECRET}):
        r = set_keep(h, 1, headers)
        assert (r.status_code, r.json()["reasons"]) == (401, ["missing or wrong X-Deployer-Admin-Secret"])
    assert h.deployer.images.keep == 3
    assert [e["outcome"] for e in h.audit() if e["action"] == "images-keep"] == ["unauthorized"] * 3


def test_setting_it_is_off_without_an_admin_secret(tmp_path):
    h = Harness(tmp_path, FakeSource(VALID), admin_secret="")
    for headers in ({}, {"X-Deployer-Admin-Secret": ""}, AUTH):
        r = set_keep(h, 1, headers)
        assert (r.status_code, r.json()["reasons"]) == (403, ["images-keep is off: DEPLOYER_ADMIN_SECRET is not set"])


def test_setting_it_is_audited(tmp_path):
    h = harness(tmp_path)
    set_keep(h, 5)
    set_keep(h, 99)
    set_keep(h, "x" * 500)
    entries = [e for e in h.audit() if e["action"] == "images-keep"]
    assert [(e["outcome"], e["keep"]) for e in entries] == [("ok", 5), ("rejected", 99), ("rejected", "x" * 80 + "…")]
    assert ADMIN_SECRET not in (tmp_path / "audit.jsonl").read_text()


def test_a_setting_file_that_is_spoiled_means_the_default(tmp_path):
    h = harness(tmp_path)
    for text in ("", "[", "{}", '{"keep": 0}', '{"keep": "5"}', '{"keep": 99}', "[5]"):
        (tmp_path / "images.json").write_text(text)
        assert h.deployer.images.keep == 3


# --- What is kept, and what it weighs ------------------------------------------------------------------


def test_what_is_kept_and_about_what_it_weighs(tmp_path):
    h = building(tmp_path)
    assert h.client.get("/images", headers=AUTH).json() == {"ok": True, "keep": 3, "min": 1, "max": 20, "projects": [], "bytes": 0}
    h.deploy("hello", SHAS[0])
    h.deploy("hello", SHAS[1])
    h.deploy("trees", SHAS[0])
    h.docker.held |= {"nginx:1.29", "ghcr.io/unlaunched/hello:old", own(SHAS[0], "never-deployed")}
    h.docker.sizes = {f"sha256:{own(SHAS[0])}": 300 * MB}
    assert h.client.get("/images", headers=AUTH).json() == {
        "ok": True,
        "keep": 3,
        "min": 1,
        "max": 20,
        "projects": [{"slug": "hello", "images": 3, "bytes": 500 * MB}, {"slug": "trees", "images": 1, "bytes": 100 * MB}],
        "bytes": 600 * MB,
    }


def test_two_names_of_one_image_weigh_once(tmp_path):
    h = building(tmp_path)
    h.docker.same = {own(SHAS[0]): "sha256:one", own(SHAS[1]): "sha256:one"}
    h.deploy(sha=SHAS[0])
    h.deploy(sha=SHAS[1])
    assert h.client.get("/images", headers=AUTH).json()["projects"] == [{"slug": "hello", "images": 1, "bytes": 100 * MB}]


def test_what_is_kept_needs_the_secret(tmp_path):
    h = harness(tmp_path)
    assert h.client.get("/images").status_code == 401


# --- Asking Docker --------------------------------------------------------------------------------------


def test_docker_is_asked_for_its_images_in_these_words(tmp_path, monkeypatch):
    commands = []
    rows = [
        {"Repository": "golem.local/hello", "Tag": SHA, "Digest": "<none>", "ID": "sha256:abc", "Size": "304MB"},
        {"Repository": "ghcr.io/unlaunched/hello", "Tag": "<none>", "Digest": "sha256:" + "a" * 64, "ID": "sha256:def", "Size": "12MB"},
    ]

    def fake(args, **kwargs):
        commands.append(args)
        if "ls" in args:
            return subprocess.CompletedProcess(args, 0, "\n".join(json.dumps(r) for r in rows) + "\n", "")
        if "inspect" in args:
            return subprocess.CompletedProcess(args, *((0, "318767104\n", "") if args[-1] == "sha256:abc" else (1, "", "No such image")))
        return subprocess.CompletedProcess(args, 1 if args[-1] == "busy:1" else 0, "", "")

    monkeypatch.setattr(compose.subprocess, "run", fake)
    docker = compose.Docker(tmp_path, "always")
    assert docker.images() == [
        {"repo": "golem.local/hello", "tag": SHA, "digest": "<none>", "id": "sha256:abc"},
        {"repo": "ghcr.io/unlaunched/hello", "tag": "<none>", "digest": "sha256:" + "a" * 64, "id": "sha256:def"},
    ]
    assert docker.image_sizes(["sha256:abc", "sha256:gone"]) == {"sha256:abc": 318767104}
    assert (docker.remove_image("old:1"), docker.remove_image("busy:1")) == (True, False)
    assert commands == [
        ["docker", "image", "ls", "--no-trunc", "--digests", "--format", "{{json .}}"],
        ["docker", "image", "inspect", "--format", "{{.Size}}", "sha256:abc"],
        ["docker", "image", "inspect", "--format", "{{.Size}}", "sha256:gone"],
        ["docker", "image", "rm", "old:1"],  # never --force
        ["docker", "image", "rm", "busy:1"],
    ]
