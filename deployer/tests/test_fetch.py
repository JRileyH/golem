"""Fetching a commit's image: from its build on GitHub, through the checks, into Docker.

No Docker and no GitHub here: Docker is test_api's FakeDocker, which loads a file by its
manifest.json as the classic store does, and GitHub is a transport that answers as the API was
seen to answer (var/throwaway/image-test, 2026-12-05).
"""

import io
import subprocess
import zipfile
from pathlib import Path

import httpx
import pytest
from test_api import AUTH, SHA, FakeSource, Harness, run
from test_images import MB, OWN, WORKER, image_file

from deployer import compose
from deployer.config import Settings
from deployer.images import Store
from deployer.source import EXPIRED, IMAGE_EXPIRED, IMAGE_MISSING, NO_IMAGE, Fixed, GitHubError, GitHubSource, LocalSource
from deployer.validate import Rejected

FIXTURES = Path(__file__).parent / "fixtures"
VALID = (FIXTURES / "valid.yml").read_text()  # web is golem.local/hello; db and cache are official
SECOND = (FIXTURES / "image-own-second.yml").read_text()  # web, and worker: golem.local/hello/worker
OFFICIAL = """
services:
  web:
    image: nginx:1.29
    mem_limit: 64m
    labels: {golem.public: "true", golem.port: "80"}
"""
OTHER_SHA = "f" * 40


def build(tmp: Path, *files: tuple[str, list[str]], **shape) -> bytes:
    """The zip a commit's build uploads: image files by name, each naming its images."""
    made = tmp / "build"
    made.mkdir(exist_ok=True)
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as z:
        for name, tags in files or [("image.tar", [OWN])]:
            z.write(image_file(made, tags, name=name, **shape), name)
    return data.getvalue()


def harness(tmp_path, text=VALID, artifact: bytes | None = None, held=()) -> Harness:
    h = Harness(tmp_path, FakeSource(text, artifact=artifact))
    h.docker.held = set(held)
    return h


def source_of(h: Harness) -> FakeSource:
    return h.deployer.source


def loads(h: Harness) -> list[str]:
    return [c[1] for c in h.docker.calls if c[0] == "load"]


def ups(h: Harness) -> list[str]:
    return [c[1] for c in h.docker.calls if c[0] == "up"]


def left_behind(tmp_path) -> list[str]:
    folder = tmp_path / "images"
    return sorted(str(p.relative_to(folder)) for p in folder.rglob("*")) if folder.exists() else []


# --- A deploy ---------------------------------------------------------------------------------


def test_a_deploy_fetches_the_commits_image_checks_it_loads_it_and_deletes_the_file(tmp_path):
    h = harness(tmp_path, artifact=build(tmp_path))
    r = h.deploy()
    assert (r.status_code, r.json()) == (200, {"ok": True, "url": "https://hello.unlaunched.dev", "sha": SHA, "image": "fetched"})
    assert source_of(h).fetched == [("hello", SHA)]
    assert [c[0] for c in h.docker.calls] == ["load", "up"]  # in Docker before compose asks for it
    assert h.docker.held == {OWN}
    assert left_behind(tmp_path) == []  # neither the download nor the file is kept


def test_a_commit_docker_already_holds_is_not_downloaded(tmp_path):
    h = harness(tmp_path, artifact=build(tmp_path), held=[OWN])
    r = h.deploy()
    assert (r.status_code, r.json()["image"]) == (200, "held")
    assert source_of(h).fetched == [] and loads(h) == []


def test_a_second_deploy_of_a_commit_downloads_nothing(tmp_path):
    h = harness(tmp_path, artifact=build(tmp_path))
    assert [h.deploy().json()["image"], h.deploy().json()["image"]] == ["fetched", "held"]
    assert source_of(h).fetched == [("hello", SHA)]


def test_another_commits_image_does_not_count_as_this_ones(tmp_path):
    h = harness(tmp_path, artifact=build(tmp_path), held=[f"golem.local/hello:{OTHER_SHA}", "golem.local/hello:latest", "golem.local/hello"])
    assert h.deploy().json()["image"] == "fetched"


def test_a_project_of_official_images_fetches_nothing(tmp_path):
    h = harness(tmp_path, OFFICIAL)
    r = h.deploy()
    assert (r.status_code, r.json()) == (200, {"ok": True, "url": "https://hello.unlaunched.dev", "sha": SHA})
    assert source_of(h).fetched == []


def test_a_preview_fetches_its_commits_image_too(tmp_path):
    h = harness(tmp_path, artifact=build(tmp_path))
    r = h.variant()
    assert (r.status_code, r.json()["image"]) == (200, "fetched")
    assert source_of(h).fetched == [("hello", SHA)] and loads(h) == ["image.tar"]


def test_a_project_of_two_images_gets_both_from_one_file_or_two(tmp_path):
    for n, files in enumerate(([("image.tar", [OWN, WORKER])], [("image.tar", [OWN]), ("worker.tar", [WORKER])])):
        h = harness(tmp_path / str(n), SECOND, build(tmp_path, *files))
        assert h.deploy().json()["image"] == "fetched"
        assert loads(h) == [name for name, _ in files] and h.docker.held == {OWN, WORKER}


def test_when_docker_lacks_one_of_two_the_build_is_fetched(tmp_path):
    h = harness(tmp_path, SECOND, build(tmp_path, ("image.tar", [OWN, WORKER])), held=[OWN])
    assert h.deploy().json()["image"] == "fetched"
    assert h.docker.held == {OWN, WORKER}


def test_a_build_may_hold_an_image_the_compose_file_does_not_run(tmp_path):
    h = harness(tmp_path, VALID, build(tmp_path, ("image.tar", [OWN, WORKER])))
    assert h.deploy().status_code == 200


# --- What a deploy refuses -----------------------------------------------------------------------


def refused(h: Harness, reasons: list[str], code: str = "") -> None:
    """The deploy is refused for exactly these reasons, and nothing was loaded, started or kept."""
    r = h.deploy()
    assert (r.status_code, r.json()) == (422, {"ok": False, "reasons": reasons, **({"code": code} if code else {})})
    assert loads(h) == [] and ups(h) == []
    assert left_behind(h.settings.data_dir) == []
    assert h.audit()[-1]["reasons"] == reasons


def test_a_commit_whose_build_uploaded_no_image_is_refused_with_a_code_golem_can_act_on(tmp_path):
    h = harness(tmp_path)
    refused(h, ["no image for this commit: its build must upload an artifact named `golem-image` (skills/new-repo.md)"], "image-missing")


def test_an_expired_image_is_refused_with_its_own_code(tmp_path):
    h = harness(tmp_path)
    source_of(h).refusal = Rejected([EXPIRED], IMAGE_EXPIRED)
    refused(h, ["this commit's image has expired on GitHub; run its build again"], "image-expired")


def test_a_file_naming_another_image_is_refused_and_never_loaded(tmp_path):
    h = harness(tmp_path, artifact=build(tmp_path, ("image.tar", ["nginx:latest"])))
    refused(h, ["image.tar names `nginx:latest`; it may name only golem.local/hello:<commit> and golem.local/hello/<name>:<commit>"])


def test_one_bad_file_refuses_the_whole_build(tmp_path):
    """Every file is read before any is loaded."""
    h = harness(tmp_path, SECOND, build(tmp_path, ("image.tar", [OWN]), ("worker.tar", [WORKER, "nginx:latest"])))
    refused(h, ["worker.tar names `nginx:latest`; it may name only golem.local/hello:<commit> and golem.local/hello/<name>:<commit>"])


def test_an_own_image_the_build_did_not_make_is_refused(tmp_path):
    h = harness(tmp_path, SECOND, build(tmp_path))
    refused(h, ["service `worker`: image `golem.local/hello/worker` isn't in this commit's build"])


def test_two_files_naming_one_image_are_refused(tmp_path):
    h = harness(tmp_path, artifact=build(tmp_path, ("image.tar", [OWN]), ("again.tar", [OWN])))
    refused(h, [f"two files in the artifact name `{OWN}`; one image, one file"])


def test_an_artifact_that_is_not_image_files_is_refused(tmp_path):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("dir/x", b"x")
    refused(harness(tmp_path, artifact=data.getvalue()), ["the artifact may hold only .tar files at its top level (found `dir/x`)"])
    refused(harness(tmp_path / "b", artifact=b"<html>"), ["the image artifact isn't a zip file: upload it with actions/upload-artifact"])


def test_the_size_cap_comes_from_the_settings(tmp_path):
    h = Harness(tmp_path, FakeSource(VALID, artifact=build(tmp_path, extra=[("blobs/sha256/big", b"\0" * (2 * MB))])), image_max_mb=1)
    h.docker.held = set()
    refused(h, ["image is 3 MB, over the cap of 1 MB"])


def test_a_refused_image_passes_on_a_good_build(tmp_path):
    h = harness(tmp_path, artifact=build(tmp_path, ("image.tar", ["nginx:latest"])))
    assert h.deploy().status_code == 422
    source_of(h).artifact = build(tmp_path)
    assert h.deploy().json()["image"] == "fetched"


# --- Holding Docker to what the file stated --------------------------------------------------------


def test_a_name_docker_restored_that_the_file_did_not_state_is_taken_off_again(tmp_path):
    """It can't happen if the reading is right; if it does, the deploy stops and the name goes."""
    h = harness(tmp_path, artifact=build(tmp_path))
    h.docker.strangers = ["nginx:latest"]
    r = h.deploy()
    assert (r.status_code, r.json()["reasons"]) == (422, ["image.tar gave Docker `nginx:latest`, which it does not state; removed again"])
    assert ("rmi", "nginx:latest") in h.docker.calls and "nginx:latest" not in h.docker.held
    assert ups(h) == [] and left_behind(tmp_path) == []


def test_an_image_docker_does_not_hold_after_loading_stops_the_deploy(tmp_path):
    h = harness(tmp_path, artifact=build(tmp_path))
    h.docker.keeps = False
    r = h.deploy()
    assert (r.status_code, r.json()["reasons"]) == (422, [f"Docker does not hold `{OWN}` after loading image.tar"])
    assert ups(h) == [] and left_behind(tmp_path) == []


def test_a_load_docker_fails_is_refused_with_what_docker_said(tmp_path):
    h = harness(tmp_path, artifact=build(tmp_path))
    h.docker.load_fails = True
    r = h.deploy()
    assert (r.status_code, r.json()["reasons"]) == (422, ["Docker could not load image.tar: open /var/lib/docker/tmp/x: no space left on device"])
    assert ups(h) == [] and left_behind(tmp_path) == []


def test_a_download_that_fails_leaves_nothing_behind(tmp_path):
    h = harness(tmp_path)
    source_of(h).refusal = GitHubError("downloading the image failed (ReadTimeout); try the deploy again")
    r = h.deploy()
    assert (r.status_code, r.json()["error"]) == (502, "downloading the image failed (ReadTimeout); try the deploy again")
    assert ups(h) == [] and left_behind(tmp_path) == []


def test_starting_sweeps_what_a_stopped_download_left(tmp_path):
    h = harness(tmp_path)
    half = tmp_path / "images" / "hello-abc123"
    half.mkdir(parents=True)
    (half / "artifact.zip").write_bytes(b"half a download")
    h.deployer.images.sweep()
    assert not (tmp_path / "images").exists()
    h.deployer.images.sweep()  # and nothing to sweep is fine


def test_the_store_downloads_into_the_deployers_own_folder(tmp_path):
    seen = []

    class Watching(FakeSource):
        def fetch_image(self, slug, sha, target, max_bytes):
            seen.append((target.relative_to(tmp_path / "images").parts[1:], max_bytes, target.parent.parent == tmp_path / "images"))
            return super().fetch_image(slug, sha, target, max_bytes)

    h = Harness(tmp_path, Watching(VALID, artifact=build(tmp_path)))
    h.docker.held = set()
    assert h.deploy().status_code == 200
    assert seen == [(("artifact.zip",), 2048 * MB, True)]


# --- Finding the artifact on GitHub -------------------------------------------------------------------


def artifact(id, sha=SHA, name="golem-image", expired=False, size=304 * MB):
    return {"id": id, "name": name, "size_in_bytes": size, "expired": expired, "expires_at": "2026-12-06T22:08:00Z", "workflow_run": {"id": 1, "head_sha": sha}}


class GitHub:
    """The API as a transport: the commit's runs, each run's artifacts, a download address, and
    GitHub's storage behind it."""

    STORAGE = "https://storage.example/blob?sig=signed"

    def __init__(self, runs=None, artifacts=None, zip_status=302, location=STORAGE, storage=(200, b"the zip")):
        self.runs = [run(1, 10, "build", "completed", "success")] if runs is None else runs
        self.artifacts = {1: [artifact(7)]} if artifacts is None else artifacts  # by run
        self.zip_status, self.location, self.storage = zip_status, location, storage
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if request.url.host == "storage.example":
            status, body = self.storage
            if isinstance(body, Exception):
                raise body
            return httpx.Response(status, content=body)
        assert request.headers["authorization"] == "Bearer token"
        if path == "/repos/unlaunched/hello/actions/runs":
            assert request.url.params["head_sha"] == SHA
            return httpx.Response(200, json={"workflow_runs": self.runs})
        if path.endswith("/artifacts"):
            assert request.url.params["name"] == "golem-image"
            return httpx.Response(200, json={"artifacts": self.artifacts.get(int(path.split("/")[-2]), [])})
        if path.endswith("/zip"):
            return httpx.Response(self.zip_status, headers={"location": self.location} if self.location else {}, json={"message": "Must have admin rights"})
        return httpx.Response(404)

    def source(self) -> GitHubSource:
        client = httpx.Client(base_url="https://api.github.com", transport=httpx.MockTransport(self))
        return GitHubSource("unlaunched", Fixed("token"), client, httpx.Client(transport=httpx.MockTransport(self)))


def reasons(call) -> tuple[list[str], str]:
    with pytest.raises(Rejected) as e:
        call()
    return e.value.reasons, e.value.code


def test_the_artifact_is_found_on_the_commits_run():
    assert GitHub().source().image_artifact("hello", SHA)["id"] == 7


def test_a_commit_with_no_artifact_or_no_run_has_no_image():
    for github in (GitHub(artifacts={}), GitHub(runs=[]), GitHub(artifacts={1: [artifact(7, name="golem-image-extra")]})):
        assert reasons(lambda: github.source().image_artifact("hello", SHA)) == ([NO_IMAGE], IMAGE_MISSING)


def test_another_commits_artifact_is_never_taken():
    """Should GitHub ever list one under this commit's run: its own word on the commit decides."""
    github = GitHub(artifacts={1: [artifact(7, sha=OTHER_SHA), {**artifact(8), "workflow_run": None}]})
    assert reasons(lambda: github.source().image_artifact("hello", SHA)) == ([NO_IMAGE], IMAGE_MISSING)


def test_an_expired_artifact_says_to_build_again():
    github = GitHub(artifacts={1: [artifact(7, expired=True)]})
    assert reasons(lambda: github.source().image_artifact("hello", SHA)) == (["this commit's image has expired on GitHub; run its build again"], "image-expired")


def test_a_build_run_again_replaces_its_expired_and_its_earlier_artifacts():
    github = GitHub(artifacts={1: [artifact(7, expired=True), artifact(9), artifact(8)]})
    assert github.source().image_artifact("hello", SHA)["id"] == 9


def test_two_workflows_each_uploading_one_are_refused():
    runs = [run(1, 10, "build", "completed", "success"), run(2, 11, "other", "completed", "success")]
    github = GitHub(runs, {1: [artifact(7)], 2: [artifact(8)]})
    assert reasons(lambda: github.source().image_artifact("hello", SHA)) == (["this commit has 2 artifacts named `golem-image`; there must be one"], "")


def test_only_the_latest_run_of_a_workflow_is_looked_at():
    runs = [run(1, 10, "build", "completed", "failure"), run(5, 10, "build", "completed", "success")]
    github = GitHub(runs, {1: [artifact(7)], 5: [artifact(8)]})
    assert github.source().image_artifact("hello", SHA)["id"] == 8


# --- Downloading it ----------------------------------------------------------------------------------


def test_the_artifact_is_downloaded_from_the_address_github_gives_without_the_token(tmp_path):
    github = GitHub()
    got = github.source().fetch_image("hello", SHA, tmp_path / "a.zip", 2048 * MB)
    assert got == {"id": 7, "bytes": 7} and (tmp_path / "a.zip").read_bytes() == b"the zip"
    asked, download = github.requests[-2:]
    assert asked.url.path == "/repos/unlaunched/hello/actions/artifacts/7/zip"
    assert str(download.url) == GitHub.STORAGE and "authorization" not in download.headers


def test_an_artifact_stated_over_the_cap_is_not_downloaded(tmp_path):
    github = GitHub(artifacts={1: [artifact(7, size=2300 * MB)]})
    assert reasons(lambda: github.source().fetch_image("hello", SHA, tmp_path / "a.zip", 2048 * MB)) == (["image is 2300 MB, over the cap of 2048 MB"], "")
    assert not any(r.url.path.endswith("/zip") for r in github.requests)


def test_a_download_larger_than_stated_stops_at_the_cap(tmp_path):
    github = GitHub(artifacts={1: [artifact(7, size=10)]}, storage=(200, b"\0" * (3 * MB)))
    assert reasons(lambda: github.source().fetch_image("hello", SHA, tmp_path / "a.zip", 2 * MB)) == (["image is over the cap of 2 MB as downloaded"], "")
    assert (tmp_path / "a.zip").stat().st_size <= 2 * MB


def test_an_artifact_gone_since_it_was_listed_has_expired(tmp_path):
    github = GitHub(zip_status=410, location="")
    assert reasons(lambda: github.source().fetch_image("hello", SHA, tmp_path / "a.zip", MB * 2048)) == ([EXPIRED], IMAGE_EXPIRED)


@pytest.mark.parametrize(
    ("github", "said"),
    [
        (GitHub(zip_status=403, location=""), "GitHub returned 403 asking for the image's download; Must have admin rights; DEPLOYER_GITHUB_TOKEN lacks a permission, or the rate limit was hit"),
        (GitHub(zip_status=200, location=""), "GitHub returned 200 asking for the image's download, not a download address"),
        (GitHub(location="http://storage.example/blob"), "GitHub returned 302 asking for the image's download, not a download address"),
        (GitHub(storage=(503, b"")), "GitHub's storage returned 503 downloading the image"),
        (GitHub(storage=(200, httpx.ReadTimeout("slow"))), "downloading the image failed (ReadTimeout); try the deploy again"),
    ],
)
def test_a_download_github_fails_says_so(tmp_path, github, said):
    with pytest.raises(GitHubError) as e:
        github.source().fetch_image("hello", SHA, tmp_path / "a.zip", 2048 * MB)
    assert str(e.value) == said


def test_local_mode_has_no_builds_to_fetch_from(tmp_path):
    assert reasons(lambda: LocalSource(tmp_path).fetch_image("hello", SHA, tmp_path / "a.zip", MB)) == (
        [f"no image for this commit: local mode has no builds, so build it into Docker yourself as golem.local/hello:{SHA}"],
        "",
    )


# --- Settings, and asking Docker ------------------------------------------------------------------------


def test_the_size_cap_is_a_setting():
    env = {"DEPLOYER_SECRET": "s" * 40, "BASE_DOMAIN": "localhost", "GITHUB_ORG": "unlaunched", "DEPLOYER_GIT_SOURCE": "local"}
    assert Settings.from_env(env).image_max_mb == 2048
    assert Settings.from_env({**env, "DEPLOYER_IMAGE_MAX_MB": ""}).image_max_mb == 2048
    assert Settings.from_env({**env, "DEPLOYER_IMAGE_MAX_MB": "500"}).image_max_mb == 500


def test_docker_is_asked_in_these_words(tmp_path, monkeypatch):
    commands, answers = [], {"inspect": (0, "sha256:abc\n"), "load": (0, f"Loaded image: {OWN}\nLoaded image ID: sha256:def\nLoaded image: {WORKER}\n"), "rm": (0, "")}

    def fake(args, **kwargs):
        commands.append(args)
        code, out = next(answer for word, answer in answers.items() if word in args)
        return subprocess.CompletedProcess(args, code, out, "no such image")

    monkeypatch.setattr(compose.subprocess, "run", fake)
    docker = compose.Docker(tmp_path, "always")
    assert docker.image_id(OWN) == "sha256:abc"
    assert docker.load(tmp_path / "image.tar") == [OWN, WORKER]
    docker.remove_image("nginx:latest")
    assert commands == [
        ["docker", "image", "inspect", "--format", "{{.Id}}", OWN],
        ["docker", "load", "--input", str(tmp_path / "image.tar")],
        ["docker", "image", "rm", "nginx:latest"],
    ]
    answers["inspect"], answers["load"] = (1, ""), (1, "invalid tar header")
    assert docker.image_id(OWN) == ""
    with pytest.raises(compose.ComposeError):
        docker.load(tmp_path / "image.tar")


def test_a_refusals_code_is_only_there_when_it_has_one(tmp_path):
    h = harness(tmp_path)
    assert "code" in h.deploy().json()
    assert "code" not in h.client.post("/deploy", json={"slug": "Bad", "sha": SHA}, headers=AUTH).json()


def test_the_store_is_the_deployers_own(tmp_path):
    h = harness(tmp_path)
    assert isinstance(h.deployer.images, Store) and h.deployer.images.folder == tmp_path / "images"
