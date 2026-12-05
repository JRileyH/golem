import json
import subprocess
import tarfile
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
import yaml
from starlette.testclient import TestClient

from deployer import compose
from deployer.app import create_app
from deployer.audit import Audit
from deployer.config import Settings
from deployer.deploy import Deployer
from deployer.source import IMAGE_MISSING, NO_IMAGE, Fixed, GitHubError, GitHubSource
from deployer.validate import Policy, Project, Rejected, validate_compose

FIXTURES = Path(__file__).parent / "fixtures"
SECRET = "s" * 40
ADMIN_SECRET = "a" * 40
SHA = "0123456789abcdef0123456789abcdef01234567"
AUTH = {"X-Deployer-Secret": SECRET}
ADMIN = {"X-Deployer-Admin-Secret": ADMIN_SECRET}


class FakeSource:
    def __init__(self, text: str, failing: list[str] | None = None, artifact: bytes | None = None):
        self.text = text
        self.failing = failing or []
        self.artifact = artifact  # the zip the commit's build uploaded, if it uploaded one
        self.refusal: Exception | None = None  # what looking for the artifact raises instead
        self.fetched: list[tuple[str, str]] = []  # each download: (slug, sha)

    def fetch_image(self, slug, sha, target, max_bytes):
        self.fetched.append((slug, sha))
        if self.refusal or self.artifact is None:
            raise self.refusal or Rejected([NO_IMAGE], IMAGE_MISSING)
        target.write_bytes(self.artifact)
        return {"id": 1, "bytes": len(self.artifact)}

    def compose_file(self, slug, sha):
        # Each project's repo names its own image: the one text stands in for every project's file.
        return self.text.replace("golem.local/hello", f"golem.local/{slug}")

    def failing_checks(self, slug, sha):
        return self.failing


class FakeDocker(compose.Docker):
    def __init__(self, projects_dir: Path, prefix: str = compose.PROJECT_PREFIX, calls: list | None = None, volumes: set | None = None):
        super().__init__(projects_dir, "always", prefix)
        self.calls = [] if calls is None else calls  # a project's and its variants', in one order
        self.volumes = set() if volumes is None else volumes  # the Docker volumes there are, by name
        self.copy_fails = False
        self.held: set[str] | None = None  # the images Docker holds, by name. None: any it's asked for
        self.strangers: list[str] = []  # names a load restores beyond those the file's manifest.json states
        self.load_fails = False
        self.keeps = True  # whether a loaded image is there afterwards
        self.in_use: set[str] = set()  # names Docker won't remove: a container runs the image
        self.same: dict[str, str] = {}  # names that are one image: name -> the id they share
        self.sizes: dict[str, int] = {}  # bytes, by id; 100 MB for any other
        self.images_fail = False

    def image_id(self, name):
        return self.same.get(name, f"sha256:{name}") if self.held is None or name in self.held else ""

    def load(self, path):
        """As Docker's classic store loads a file: by its manifest.json."""
        self.calls.append(("load", path.name))
        if self.load_fails:
            raise compose.ComposeError("load", "open /var/lib/docker/tmp/x: no space left on device")
        with tarfile.open(path) as tar:
            names = [tag for entry in json.load(tar.extractfile("manifest.json")) for tag in entry["RepoTags"]] + self.strangers
        if self.held is not None and self.keeps:
            self.held |= set(names)
        return names

    def remove_image(self, name):
        self.calls.append(("rmi", name))
        if name in self.in_use:  # Docker refuses, unforced, for an image a container uses
            return False
        if self.held is not None:
            self.held.discard(name)
        return True

    def images(self):
        """A row per name held, as docker image ls gives them. Two names may be one image (self.same)."""
        if self.images_fail:
            raise compose.ComposeError("images", "Cannot connect to the Docker daemon")
        rows = []
        for name in sorted(self.held or ()):
            repo, at, digest = name.partition("@")
            repo, _, tag = repo.rpartition(":") if not at else (repo, "", "<none>")
            rows.append({"repo": repo, "tag": tag, "digest": digest or "<none>", "id": self.image_id(name)})
        return rows

    def image_sizes(self, ids):
        return {image: self.sizes.get(image, 100 * 2**20) for image in ids}

    def up(self, slug, text, override):
        self.calls.append(("up", slug, override))
        self.dir(slug).mkdir(parents=True, exist_ok=True)

    def create(self, slug, text, override):
        self.calls.append(("create", slug))
        self.dir(slug).mkdir(parents=True, exist_ok=True)

    def pause(self, slug):
        self.calls.append(("pause", slug))

    def unpause(self, slug):
        self.calls.append(("unpause", slug))

    def volume_exists(self, name):
        return name in self.volumes

    def copy_volume(self, source, target):
        self.calls.append(("copy", source, target))
        if self.copy_fails:
            raise compose.ComposeError("copy", "no space left on device")

    def down(self, slug, volumes=False):
        self.calls.append(("down", slug, volumes))
        if volumes:
            self.volumes -= {v for v in self.volumes if v.startswith(f"{self.prefix}{slug}_")}

    def ps(self, slug):
        return [{"service": "web", "state": "running", "status": "Up 1 second"}]

    def logs(self, slug, service, tail):
        return f"logs for {service or 'all'}, last {tail}"


class Harness:
    def __init__(self, tmp: Path, source: FakeSource, verify=lambda slug, cookie="": None, require_checks=True, admin_secret=ADMIN_SECRET, image_max_mb=2048):
        self.settings = Settings(
            secret=SECRET,
            base_domain="unlaunched.dev",
            git_source="github",
            org="unlaunched",
            github_token="token",
            registry_user="riggy",
            registry_token="token",
            require_checks=require_checks,
            pull_policy="always",
            data_dir=tmp,
            routes_dir=tmp / "routes",
            git_dir=tmp / "git",
            traefik_url="http://traefik:8080",
            policy=Policy(),
            image_max_mb=image_max_mb,
        )
        self.docker = FakeDocker(tmp / "projects")
        self.variants = FakeDocker(tmp / "variants", compose.VARIANT_PREFIX, self.docker.calls, self.docker.volumes)
        self.audit_path = tmp / "audit.jsonl"
        self.deployer = Deployer(self.settings, source, self.docker, verify, self.variants)
        self.client = TestClient(create_app(self.deployer, Audit(self.audit_path), SECRET, admin_secret))

    def deploy(self, slug="hello", sha=SHA, headers=AUTH):
        return self.client.post("/deploy", json={"slug": slug, "sha": sha}, headers=headers)

    def validate(self, slug="hello", sha=SHA, headers=AUTH):
        return self.client.post("/validate", json={"slug": slug, "sha": sha}, headers=headers)

    def variant(self, variant="t1a", slug="hello", sha=SHA, headers=AUTH):
        return self.client.post("/variant", json={"slug": slug, "variant": variant, "sha": sha}, headers=headers)

    def stop_variant(self, variant="t1a", slug="hello", headers=AUTH):
        return self.client.post("/variant/stop", json={"slug": slug, "variant": variant}, headers=headers)

    def delete(self, slug="hello", headers=ADMIN):
        return self.client.post("/delete", json={"slug": slug}, headers=headers)

    def audit(self) -> list[dict]:
        return [json.loads(line) for line in self.audit_path.read_text().splitlines()]


@pytest.fixture
def valid():
    return (FIXTURES / "valid.yml").read_text()


def test_every_call_needs_the_secret(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid))
    assert h.deploy(headers={}).status_code == 401
    assert h.deploy(headers={"X-Deployer-Secret": "wrong"}).status_code == 401
    assert h.client.get("/status", params={"slug": "hello"}).status_code == 401
    assert h.validate(headers={}).status_code == 401
    assert h.variant(headers={}).status_code == h.stop_variant(headers={}).status_code == 401
    assert h.client.get("/variants").status_code == 401
    assert h.docker.calls == []
    assert [e["outcome"] for e in h.audit()] == ["unauthorized"] * 7


def test_healthz_is_open(tmp_path, valid):
    assert Harness(tmp_path, FakeSource(valid)).client.get("/healthz").json() == {"ok": True}


def test_deploy_writes_override_route_and_state(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid))
    r = h.deploy()
    assert r.status_code == 200
    assert r.json() == {"ok": True, "url": "https://hello.unlaunched.dev", "sha": SHA, "image": "held"}

    _, slug, override = h.docker.calls[0]
    assert slug == "hello"
    assert set(override["services"]) == {"web", "db", "cache"}
    assert override["services"]["db"]["labels"] == {"traefik.enable": "false", "golem.slug": "hello"}
    assert override["services"]["web"]["networks"]["golem-apps"] == {"aliases": ["hello.golem"]}
    assert "networks" not in override["services"]["db"]
    web = override["services"]["web"]  # the project's own image: pinned to the commit, never pulled
    assert (web["image"], web["pull_policy"]) == (f"golem.local/hello:{SHA}", "never")
    assert "image" not in override["services"]["db"] and "pull_policy" not in override["services"]["db"]

    route = yaml.safe_load((tmp_path / "routes" / "hello.yml").read_text())
    assert route["http"]["routers"]["hello"]["rule"] == "Host(`hello.unlaunched.dev`)"
    assert route["http"]["services"]["hello"]["loadBalancer"]["servers"] == [{"url": "http://hello.golem:3000"}]

    state = json.loads((tmp_path / "projects" / "hello" / "deployed.json").read_text())
    assert state["sha"] == SHA and state["port"] == 3000
    assert h.audit()[-1] == {**h.audit()[-1], "action": "deploy", "outcome": "ok", "slug": "hello", "sha": SHA}


@pytest.mark.parametrize(
    "domain, edge_port, url",
    [
        ("unlaunched.dev", "", "https://hello.unlaunched.dev"),
        ("unlaunched.dev", "127.0.0.1:8800", "https://hello.unlaunched.dev"),  # behind the box's own proxy
        ("localhost", "8800", "http://hello.localhost:8800"),
        ("localhost", "127.0.0.1:8800", "http://hello.localhost:8800"),
    ],
)
def test_urls_use_traefiks_port_only_locally(tmp_path, valid, domain, edge_port, url):
    h = Harness(tmp_path, FakeSource(valid))
    settings = replace(h.settings, base_domain=domain, edge_port=edge_port)
    assert Deployer(settings, FakeSource(valid), h.docker, lambda slug, cookie="": None).url("hello") == url


@pytest.mark.parametrize(
    "slug, sha, reason",
    [
        ("Hello", SHA, "slug must match ^[a-z0-9][a-z0-9-]{1,30}$ and not end in `-`"),
        ("golem", SHA, "slug `golem` is reserved"),
        ("hello", "main", "sha must be a full 40-character lowercase commit hash"),
    ],
)
def test_deploy_rejects_bad_slug_or_sha(tmp_path, valid, slug, sha, reason):
    h = Harness(tmp_path, FakeSource(valid))
    r = h.deploy(slug, sha)
    assert r.status_code == 422
    assert r.json()["reasons"] == [reason]
    assert h.docker.calls == []
    assert h.audit()[-1]["reasons"] == [reason]


def test_deploy_accepts_only_slug_and_sha(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid))
    r = h.client.post("/deploy", json={"slug": "hello", "sha": SHA, "mode": "reckless"}, headers=AUTH)
    assert r.status_code == 422
    assert r.json()["reasons"] == ["body must be a JSON object with exactly: sha, slug"]


def test_deploy_requires_passing_checks(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid, failing=["build: failure", "test: in_progress"]))
    r = h.deploy()
    assert r.status_code == 422
    assert r.json()["reasons"] == ["checks have not all passed on 0123456: build: failure, test: in_progress"]
    assert h.docker.calls == []


def test_checks_are_skipped_when_not_required(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid, failing=["build: failure"]), require_checks=False)
    assert h.deploy().status_code == 200


def test_deploy_rejects_invalid_compose(tmp_path):
    h = Harness(tmp_path, FakeSource((FIXTURES / "privileged.yml").read_text()))
    r = h.deploy()
    assert r.status_code == 422
    assert r.json()["reasons"] == ["service `web`: `privileged` is not allowed"]
    assert h.docker.calls == []
    assert not (tmp_path / "routes" / "hello.yml").exists()


def test_failed_verification_returns_logs_and_keeps_state(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid), verify=lambda slug, cookie="": "HTTP 502")
    r = h.deploy()
    assert r.status_code == 502
    assert r.json() == {
        "ok": False,
        "error": "https://hello.unlaunched.dev did not respond: HTTP 502",
        "logs": "logs for all, last 50",
    }
    # Still recorded, so the agent can read logs and stop it.
    assert h.client.get("/logs", params={"slug": "hello"}, headers=AUTH).status_code == 200


def test_validate_checks_a_commit_without_deploying_it(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid))
    r = h.validate()
    assert r.status_code == 200
    assert r.json() == {"ok": True, "services": ["web", "db", "cache"], "public_service": "web", "port": 3000}
    assert h.docker.calls == []
    assert not (tmp_path / "routes" / "hello.yml").exists()
    assert not (tmp_path / "projects" / "hello").exists()
    assert h.audit()[-1] == {**h.audit()[-1], "action": "validate", "outcome": "ok", "slug": "hello", "sha": SHA}


def test_validate_ignores_checks(tmp_path, valid):
    """Whether CI passed is a separate question; a deploy still requires it."""
    h = Harness(tmp_path, FakeSource(valid, failing=["build: failure"]))
    assert h.validate().status_code == 200
    assert h.deploy().status_code == 422


@pytest.mark.parametrize("fixture", sorted(p.name for p in FIXTURES.glob("*.yml")))
def test_validate_gives_the_deployers_own_verdict_on_every_fixture(tmp_path, fixture):
    text = (FIXTURES / fixture).read_text()
    try:
        validate_compose(text, "hello", Policy())
        expected = None
    except Rejected as e:
        expected = e.reasons
    r = Harness(tmp_path, FakeSource(text)).validate()
    assert (r.status_code, r.json().get("reasons")) == ((200, None) if expected is None else (422, expected))


@pytest.mark.parametrize(
    "body, reason",
    [
        ({"slug": "Hello", "sha": SHA}, "slug must match ^[a-z0-9][a-z0-9-]{1,30}$ and not end in `-`"),
        ({"slug": "golem", "sha": SHA}, "slug `golem` is reserved"),
        ({"slug": "hello", "sha": "main"}, "sha must be a full 40-character lowercase commit hash"),
        ({"slug": "hello", "sha": SHA, "text": "services: {}"}, "body must be a JSON object with exactly: sha, slug"),
    ],
)
def test_validate_takes_only_a_good_slug_and_sha(tmp_path, valid, body, reason):
    h = Harness(tmp_path, FakeSource(valid))
    r = h.client.post("/validate", json=body, headers=AUTH)
    assert (r.status_code, r.json()["reasons"]) == (422, [reason])
    assert h.audit()[-1] == {**h.audit()[-1], "action": "validate", "outcome": "rejected"}


def test_validate_needs_a_pushed_file(tmp_path, valid):
    class Missing(FakeSource):
        def compose_file(self, slug, sha):
            raise Rejected([f"deploy/compose.yml not found in unlaunched/{slug} at {sha}; is the commit pushed?"])

    r = Harness(tmp_path, Missing(valid)).validate()
    assert (r.status_code, r.json()["reasons"]) == (422, [f"deploy/compose.yml not found in unlaunched/hello at {SHA}; is the commit pushed?"])


def test_stop_keeps_volumes_and_removes_route(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid))
    h.deploy()
    r = h.client.post("/stop", json={"slug": "hello"}, headers=AUTH)
    assert r.json() == {"ok": True, "stopped": "hello"}
    assert h.docker.calls[-1] == ("down", "hello", False)
    assert not (tmp_path / "routes" / "hello.yml").exists()


def test_stop_needs_a_deployed_project(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid))
    r = h.client.post("/stop", json={"slug": "hello"}, headers=AUTH)
    assert r.status_code == 422
    assert r.json()["reasons"] == ["`hello` has not been deployed"]


def test_delete_takes_the_volumes_route_and_deploy_files(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid))
    h.deploy()
    r = h.delete()
    assert r.json() == {"ok": True, "deleted": "hello"}
    assert h.docker.calls[-1] == ("down", "hello", True)
    assert not (tmp_path / "routes" / "hello.yml").exists()
    assert not (tmp_path / "projects" / "hello").exists()
    assert h.audit()[-1] == {**h.audit()[-1], "action": "delete", "outcome": "ok", "slug": "hello"}
    assert h.client.get("/status", params={"slug": "hello"}, headers=AUTH).json()["deployed"] is None


def test_delete_needs_the_admin_secret(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid))
    h.deploy()
    for headers in ({}, AUTH, {"X-Deployer-Admin-Secret": SECRET}):
        r = h.delete(headers=headers)
        assert r.status_code == 401
        assert r.json()["reasons"] == ["missing or wrong X-Deployer-Admin-Secret"]
    assert [c[0] for c in h.docker.calls] == ["up"]
    assert [e["outcome"] for e in h.audit() if e["action"] == "delete"] == ["unauthorized"] * 3


def test_delete_is_off_without_an_admin_secret(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid), admin_secret="")
    h.deploy()
    for headers in ({}, {"X-Deployer-Admin-Secret": ""}, AUTH):
        r = h.delete(headers=headers)
        assert r.status_code == 403
        assert r.json()["reasons"] == ["deleting is off: DEPLOYER_ADMIN_SECRET is not set"]
    assert [c[0] for c in h.docker.calls] == ["up"]


def test_delete_needs_a_deployed_project(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid))
    assert h.delete().json()["reasons"] == ["`hello` has not been deployed"]
    assert h.delete("golem").json()["reasons"] == ["slug `golem` is reserved"]
    assert h.delete("../routes").json()["reasons"] == ["slug must match ^[a-z0-9][a-z0-9-]{1,30}$ and not end in `-`"]
    assert h.docker.calls == []


def test_delete_works_on_a_stopped_project(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid))
    h.deploy()
    h.client.post("/stop", json={"slug": "hello"}, headers=AUTH)
    assert h.delete().json() == {"ok": True, "deleted": "hello"}
    assert h.docker.calls[-1] == ("down", "hello", True)


def test_projects_lists_running_and_stopped_projects(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid))
    assert h.client.get("/projects", headers=AUTH).json() == {"ok": True, "projects": []}
    h.deploy("trees")
    h.deploy("hello")
    h.client.post("/stop", json={"slug": "trees"}, headers=AUTH)
    assert h.client.get("/projects", headers=AUTH).json() == {"ok": True, "projects": ["hello", "trees"]}
    assert h.client.get("/projects").status_code == 401


LOCAL_ENV = {"DEPLOYER_SECRET": SECRET, "DEPLOYER_GIT_SOURCE": "local", "BASE_DOMAIN": "localhost", "GITHUB_ORG": "me"}


@pytest.mark.parametrize("admin", ["short", SECRET])
def test_admin_secret_must_be_long_and_its_own(admin):
    with pytest.raises(SystemExit, match="DEPLOYER_ADMIN_SECRET must be"):
        Settings.from_env({**LOCAL_ENV, "DEPLOYER_ADMIN_SECRET": admin})


@pytest.mark.parametrize("missing", ["BASE_DOMAIN", "GITHUB_ORG"])
def test_domain_and_org_are_required(missing):
    with pytest.raises(SystemExit, match="BASE_DOMAIN and GITHUB_ORG must be set"):
        Settings.from_env({k: v for k, v in LOCAL_ENV.items() if k != missing})


def test_the_deployer_starts_without_any_github_token():
    """It reads GitHub with the box's App once one is connected (github_app.py), and a project's own
    images come from its builds on GitHub. The registry's pair is the old way: both, or neither."""
    env = {**LOCAL_ENV, "DEPLOYER_GIT_SOURCE": "github"}
    bare = Settings.from_env(env)
    assert (bare.github_token, bare.registry_user, bare.registry_token) == ("", "", "")
    assert Settings.from_env({**env, "DEPLOYER_GITHUB_TOKEN": "old"}).github_token == "old"
    for one in ("DEPLOYER_REGISTRY_USER", "DEPLOYER_REGISTRY_TOKEN"):
        with pytest.raises(SystemExit, match="DEPLOYER_REGISTRY_USER and DEPLOYER_REGISTRY_TOKEN go together: set both, or neither"):
            Settings.from_env({**env, one: "x"})


def test_ghcr_images_are_allowed_only_while_the_box_has_the_registry_token():
    env = {**LOCAL_ENV, "DEPLOYER_GIT_SOURCE": "github"}
    assert Settings.from_env(env).policy.ghcr is False
    assert Settings.from_env({**env, "DEPLOYER_REGISTRY_USER": "riggy", "DEPLOYER_REGISTRY_TOKEN": "t"}).policy.ghcr is True
    assert Settings.from_env(LOCAL_ENV).policy.ghcr is False  # local mode builds golem.local/<slug> straight into Docker


def test_admin_secret_is_optional():
    assert Settings.from_env(LOCAL_ENV).admin_secret == ""
    assert Settings.from_env({**LOCAL_ENV, "DEPLOYER_ADMIN_SECRET": ADMIN_SECRET}).admin_secret == ADMIN_SECRET


def test_only_delete_passes_volumes_to_compose(tmp_path, monkeypatch):
    commands = []

    def run(args, **kwargs):
        commands.append(args)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(compose.subprocess, "run", run)
    docker = compose.Docker(tmp_path, "always")
    docker.down("hello")
    docker.down("hello", volumes=True)
    assert [c[c.index("down") :] for c in commands] == [
        ["down", "--remove-orphans"],
        ["down", "--remove-orphans", "--volumes"],
    ]


def test_status(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid))
    assert h.client.get("/status", params={"slug": "hello"}, headers=AUTH).json() == {
        "ok": True,
        "slug": "hello",
        "deployed": None,
        "route": None,
        "containers": [],
        "releases": [],
    }
    h.deploy()
    status = h.client.get("/status", params={"slug": "hello"}, headers=AUTH).json()
    assert status["deployed"]["sha"] == SHA
    assert status["route"] == "https://hello.unlaunched.dev"
    assert status["containers"][0]["state"] == "running"


def test_logs(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid))
    h.deploy()
    get = lambda **q: h.client.get("/logs", params={"slug": "hello", **q}, headers=AUTH)
    assert get(service="db", tail="20").json()["logs"] == "logs for db, last 20"
    assert get(service="traefik").json()["reasons"] == ["`hello` has no service `traefik` (services: web, db, cache)"]
    assert get(tail="5000").json()["reasons"] == ["tail must be a number from 1 to 1000"]


def test_route_and_override_shapes():
    project = Project(("web",), "web", 80)
    assert compose.route("hello", 80, "localhost") == {
        "http": {
            "routers": {"hello": {"rule": "Host(`hello.localhost`)", "service": "hello"}},
            "services": {"hello": {"loadBalancer": {"servers": [{"url": "http://hello.golem:80"}]}}},
        }
    }
    assert compose.override("hello", SHA, "unlaunched", project)["networks"] == {
        "golem-apps": {"external": True, "name": "golem-apps"}
    }


def test_a_projects_own_images_are_pinned_to_the_commit_and_never_pulled():
    images = {"web": "golem.local/hello", "worker": "golem.local/hello/worker", "db": "postgres:18", "cache": "redis"}
    project = Project(tuple(images), "web", 80, images)
    for variant in ("", "t1a"):  # a preview's too
        made = compose.override("hello", SHA, "unlaunched", project, variant)
        services = made["services"]
        assert (services["web"]["image"], services["web"]["pull_policy"]) == (f"golem.local/hello:{SHA}", "never")
        assert (services["worker"]["image"], services["worker"]["pull_policy"]) == (f"golem.local/hello/worker:{SHA}", "never")
        for name in ("db", "cache"):
            assert "image" not in services[name] and "pull_policy" not in services[name]
        assert compose.pulled(made) == ["db", "cache"]
    assert compose.own_images("hello", SHA, project) == [f"golem.local/hello/worker:{SHA}", f"golem.local/hello:{SHA}"]


def test_only_the_projects_own_names_count_as_its_own():
    """Validation refuses the others; pinning doesn't lean on that."""
    images = {"web": "golem.local/hello", "other": "golem.local/trees", "longer": "golem.local/hello-2", "tagged": "golem.local/hello:1",
              "deep": "golem.local/hello/a/b"}  # fmt: skip
    project = Project(tuple(images), "web", 80, images)
    services = compose.override("hello", SHA, "unlaunched", project)["services"]
    assert [name for name, s in services.items() if "pull_policy" in s] == ["web"]
    assert compose.own_images("hello", SHA, project) == [f"golem.local/hello:{SHA}"]


def run_recorder(monkeypatch) -> list[list[str]]:
    commands = []

    def run(args, **kwargs):
        commands.append(args)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(compose.subprocess, "run", run)
    return commands


def compose_calls(commands: list[list[str]]) -> list[list[str]]:
    """Each docker compose call from its verb on: pull, up..."""
    return [c[min(c.index(v) for v in ("pull", "up") if v in c) :] for c in commands if "pull" in c or "up" in c]


@pytest.mark.parametrize("starting", ["up", "create"])
def test_a_deploy_pulls_only_what_a_registry_holds(tmp_path, monkeypatch, starting):
    commands = run_recorder(monkeypatch)
    images = {"web": "golem.local/hello", "db": "postgres:18", "cache": "redis"}
    project = Project(tuple(images), "web", 80, images)
    docker = compose.Docker(tmp_path, "always")
    getattr(docker, starting)("hello", "services: {}", compose.override("hello", SHA, "unlaunched", project))
    last = ["up", "--detach", "--remove-orphans"] if starting == "up" else ["up", "--no-start"]
    assert compose_calls(commands) == [["pull", "db", "cache"], last]


def test_a_project_of_only_its_own_images_pulls_nothing(tmp_path, monkeypatch):
    commands = run_recorder(monkeypatch)
    project = Project(("web",), "web", 80, {"web": "golem.local/hello"})
    compose.Docker(tmp_path, "always").up("hello", "services: {}", compose.override("hello", SHA, "unlaunched", project))
    assert compose_calls(commands) == [["up", "--detach", "--remove-orphans"]]


def test_local_mode_pulls_nothing_as_before(tmp_path, monkeypatch):
    commands = run_recorder(monkeypatch)
    project = Project(("web", "db"), "web", 80, {"web": "golem.local/hello", "db": "postgres:18"})
    compose.Docker(tmp_path, "missing").up("hello", "services: {}", compose.override("hello", SHA, "unlaunched", project))
    assert compose_calls(commands) == [["up", "--detach", "--remove-orphans"]]


def test_a_project_still_on_ghcr_is_pinned_and_pulled_as_before():
    images = {
        "web": "ghcr.io/unlaunched/hello",
        "worker": "ghcr.io/unlaunched/hello/worker",
        "tagged": "ghcr.io/unlaunched/hello:v1",
        "other": "ghcr.io/unlaunched/trees",
        "lookalike": "ghcr.io/unlaunched/hello-admin",
        "db": "postgres:18",
    }
    project = Project(tuple(images), "web", 80, images)
    services = compose.override("hello", SHA, "unlaunched", project)["services"]
    assert services["web"]["image"] == f"ghcr.io/unlaunched/hello:{SHA}"
    assert services["worker"]["image"] == f"ghcr.io/unlaunched/hello/worker:{SHA}"
    for name in ("tagged", "other", "lookalike", "db"):
        assert "image" not in services[name]
    assert not any("pull_policy" in s for s in services.values())
    assert compose.pulled({"services": services}) == list(images)


# --- GitHub source ---------------------------------------------------------------


def github(handler) -> GitHubSource:
    client = httpx.Client(base_url="https://api.github.com", transport=httpx.MockTransport(handler))
    return GitHubSource("unlaunched", Fixed("token"), client)


def test_github_compose_file():
    def handler(request):
        assert request.url.path == "/repos/unlaunched/hello/contents/deploy/compose.yml"
        assert request.url.params["ref"] == SHA
        return httpx.Response(200, text="services: {}\n")

    assert github(handler).compose_file("hello", SHA) == "services: {}\n"


def test_github_compose_file_missing():
    with pytest.raises(Rejected) as e:
        github(lambda request: httpx.Response(404)).compose_file("hello", SHA)
    assert e.value.reasons == [f"deploy/compose.yml not found in unlaunched/hello at {SHA}; is the commit pushed?"]


def run(id, workflow_id, name, status, conclusion):
    return {"id": id, "workflow_id": workflow_id, "name": name, "status": status, "conclusion": conclusion}


@pytest.mark.parametrize(
    "runs, failing",
    [
        ([], ["no workflow runs on this commit yet; wait for CI to start"]),
        ([run(1, 10, "build", "completed", "success")], []),
        (
            [
                run(1, 10, "build", "completed", "success"),
                run(2, 11, "lint", "completed", "skipped"),
                run(3, 12, "test", "in_progress", None),
                run(4, 13, "e2e", "completed", "failure"),
            ],
            ["test: in_progress", "e2e: failure"],
        ),
        # The latest run of each workflow counts, whatever order GitHub lists them in.
        ([run(5, 10, "build", "completed", "success"), run(1, 10, "build", "completed", "failure")], []),
        ([run(1, 10, "build", "completed", "success"), run(5, 10, "build", "queued", None)], ["build: queued"]),
    ],
)
def test_github_failing_checks(runs, failing):
    def handler(request):
        assert request.url.path == "/repos/unlaunched/hello/actions/runs"
        assert request.url.params["head_sha"] == SHA
        return httpx.Response(200, json={"total_count": len(runs), "workflow_runs": runs})

    assert github(handler).failing_checks("hello", SHA) == failing


def test_github_errors_explain_themselves():
    def handler(request):
        return httpx.Response(403, json={"message": "Resource not accessible by personal access token"})

    with pytest.raises(GitHubError) as e:
        github(handler).failing_checks("hello", SHA)
    assert str(e.value) == (
        "GitHub returned 403 reading workflow runs; Resource not accessible by personal access token; "
        "DEPLOYER_GITHUB_TOKEN lacks a permission, or the rate limit was hit"
    )


# --- variants: a PR's commit at the project's address, behind a cookie, on a copy of its data ----


def test_a_variant_runs_on_a_copy_of_the_projects_data_behind_its_cookie(tmp_path, valid):
    checked = []
    h = Harness(tmp_path, FakeSource(valid), verify=lambda slug, cookie="": checked.append((slug, cookie)))
    h.deploy()
    h.docker.volumes |= {"golem-hello_pgdata", "golem-hello_backups"}  # the project's data
    del h.docker.calls[:]

    r = h.variant()
    assert r.status_code == 200
    assert r.json() == {"ok": True, "url": "https://hello.unlaunched.dev", "sha": SHA, "variant": "t1a", "cookie": "golem-hello",
                        "copied": ["backups", "pgdata"], "image": "held"}  # fmt: skip
    calls = [c[:3] if c[0] != "up" else c[:2] for c in h.docker.calls]
    assert calls == [
        ("create", "hello-t1a"), ("pause", "hello"),  # made, then the project held still while its data is copied
        ("copy", "golem-hello_backups", "golemv-hello-t1a_backups"), ("copy", "golem-hello_pgdata", "golemv-hello-t1a_pgdata"),
        ("unpause", "hello"), ("up", "hello-t1a"),
    ]  # fmt: skip
    override = h.docker.calls[-1][2]
    assert override["services"]["db"]["labels"] == {"traefik.enable": "false", "golem.slug": "hello", "golem.variant": "t1a"}
    assert override["services"]["web"]["networks"]["golem-apps"] == {"aliases": ["t1a.hello.golem"]}
    route = yaml.safe_load((tmp_path / "routes" / "hello.t1a.yml").read_text())
    assert route["http"]["routers"]["hello_t1a"] == {
        "rule": "Host(`hello.unlaunched.dev`) && HeaderRegexp(`Cookie`, `(^|;\\s*)golem-hello=t1a(;|$)`)",
        "service": "hello_t1a", "priority": compose.VARIANT_PRIORITY,
    }  # fmt: skip
    assert route["http"]["services"]["hello_t1a"]["loadBalancer"]["servers"] == [{"url": "http://t1a.hello.golem:3000"}]
    assert yaml.safe_load((tmp_path / "routes" / "hello.yml").read_text())["http"]["routers"]["hello"]["rule"] == "Host(`hello.unlaunched.dev`)"
    assert checked[-1] == ("hello", "golem-hello=t1a")  # checked through Traefik as its cookie's holder sees it

    del h.docker.calls[:]
    assert h.variant().json()["copied"] == ["backups", "pgdata"]  # deployed again (a fix): its copy stays as it is
    assert [c[0] for c in h.docker.calls] == ["up"]
    assert h.client.get("/variants", headers=AUTH).json()["variants"] == [
        {"slug": "hello", "variant": "t1a", "sha": SHA, "deployed_at": json.loads((tmp_path / "variants" / "hello-t1a" / "deployed.json").read_text())["deployed_at"]}
    ]  # fmt: skip
    assert h.client.get("/projects", headers=AUTH).json()["projects"] == ["hello"]

    h.docker.volumes |= {"golemv-hello-t1a_pgdata"}
    assert h.stop_variant().json() == {"ok": True, "stopped": True}
    assert h.docker.calls[-1] == ("down", "hello-t1a", True) and "golemv-hello-t1a_pgdata" not in h.docker.volumes  # its copies go
    assert "golem-hello_pgdata" in h.docker.volumes  # never the project's
    assert not (tmp_path / "routes" / "hello.t1a.yml").exists() and not (tmp_path / "variants" / "hello-t1a").exists()
    assert h.stop_variant().json() == {"ok": True, "stopped": False}  # nothing there: fine


def test_a_project_with_no_data_or_not_running_is_never_paused(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid))
    assert h.variant("b2").json()["copied"] == []  # not deployed itself: nothing to copy
    assert [c[0] for c in h.docker.calls] == ["create", "up"]


def test_a_failed_copy_starts_the_project_again_and_leaves_no_half_made_variant(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid))
    h.deploy()
    h.docker.volumes |= {"golem-hello_pgdata"}
    h.docker.copy_fails = True
    r = h.variant()
    assert r.status_code == 502 and "no space left on device" in r.json()["logs"]
    assert ("unpause", "hello") in h.docker.calls and h.docker.calls[-1] == ("down", "hello-t1a", True)
    assert not (tmp_path / "variants" / "hello-t1a").exists()
    h.docker.copy_fails = False
    assert h.variant().json()["copied"] == ["pgdata"]  # the next try copies afresh


@pytest.mark.parametrize(
    "body, reason",
    [
        ({"slug": "hello", "variant": "T-1", "sha": SHA}, "variant must match ^[a-z0-9]{1,12}$"),
        ({"slug": "hello", "variant": "", "sha": SHA}, "variant must match ^[a-z0-9]{1,12}$"),
        ({"slug": "golem", "variant": "t1a", "sha": SHA}, "slug `golem` is reserved"),
        ({"slug": "hello", "variant": "t1a", "sha": "abc"}, "sha must be a full 40-character lowercase commit hash"),
        ({"slug": "hello", "variant": "t1a"}, "body must be a JSON object with exactly: sha, slug, variant"),
    ],
)
def test_a_variant_takes_only_a_good_slug_name_and_sha(tmp_path, valid, body, reason):
    h = Harness(tmp_path, FakeSource(valid))
    r = h.client.post("/variant", json=body, headers=AUTH)
    assert r.status_code == 422 and r.json()["reasons"] == [reason] and h.docker.calls == []


def test_a_variant_needs_its_checks_passed_and_the_rules_kept(tmp_path, valid):
    assert Harness(tmp_path, FakeSource(valid, failing=["build"])).variant().json()["reasons"] == ["checks have not all passed on 0123456: build"]
    bad = valid.replace("restart:", "privileged: true\n    restart:", 1)
    assert Harness(tmp_path / "x", FakeSource(bad)).variant().status_code == 422


def test_deleting_a_project_takes_its_variants_with_it(tmp_path, valid):
    h = Harness(tmp_path, FakeSource(valid))
    h.deploy()
    h.variant("t1a")
    h.variant("t1b")
    assert h.delete().status_code == 200
    assert ("down", "hello-t1a", True) in h.docker.calls and ("down", "hello-t1b", True) in h.docker.calls
    assert h.client.get("/variants", headers=AUTH).json()["variants"] == []


def test_a_volume_is_copied_by_mounts_that_cant_be_anything_else(tmp_path, monkeypatch):
    commands = []

    def run(args, **kwargs):
        commands.append(args)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(compose.subprocess, "run", run)
    compose.Docker(tmp_path, "always", compose.VARIANT_PREFIX).copy_volume("golem-hello_pgdata", "golemv-hello-t1a_pgdata")
    assert commands == [[
        "docker", "run", "--rm", "--network", "none",
        "--mount", "type=volume,src=golem-hello_pgdata,dst=/from,readonly", "--mount", "type=volume,src=golemv-hello-t1a_pgdata,dst=/to",
        compose.COPIER, "cp", "-a", "/from/.", "/to/",
    ]]  # fmt: skip
