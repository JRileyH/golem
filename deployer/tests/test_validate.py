from pathlib import Path

import pytest

from deployer.validate import (
    Policy,
    Project,
    Rejected,
    check_sha,
    check_slug,
    validate_compose,
)

FIXTURES = Path(__file__).parent / "fixtures"
OFFICIAL = "caddy, httpd, mariadb, memcached, mongo, mysql, nginx, postgres, redis"
BIND = "use a named volume declared under top-level volumes:"
USE = f"use golem.local/hello or an official image ({OFFICIAL})"
MINE = "this project's are golem.local/hello and golem.local/hello/<name>"
PASSING = {"valid.yml", "image-own-second.yml"}
GHCR = Policy(ghcr=True)  # a box that still has its registry token

# One bad fixture per rule, and the exact reasons it must produce.
REJECTIONS = {
    "build.yml": [
        "service `web`: `build` is not allowed (the project's workflow builds the image on GitHub: skills/new-repo.md)"
    ],
    # A project's own images (golem.local/<slug>): only its own, and never tagged.
    "image-own-tagged.yml": [
        "service `web`: image `golem.local/hello:1` must have no tag or digest: the deployer pins it to the commit being deployed"
    ],
    "image-own-digest.yml": [
        f"service `web`: image `golem.local/hello@sha256:{'a' * 64}` must have no tag or digest: the deployer pins it to the commit being deployed"
    ],
    "image-other-project.yml": [f"service `web`: image `golem.local/other` is another project's; {MINE}"],
    "image-other-prefix.yml": [f"service `web`: image `golem.local/hello-2` is another project's; {MINE}"],
    "image-ghcr.yml": [f"service `web`: image `ghcr.io/unlaunched/hello` is not allowed; {USE}"],
    "image-uppercase.yml": [f"service `web`: image `Golem.local/hello` is not allowed; {USE}"],
    "image-docker-hub.yml": [f"service `web`: image `someone/app:1` is not allowed; {USE}"],
    "image-other-org.yml": [f"service `web`: image `ghcr.io/evil/app:1` is not allowed; {USE}"],
    "bind-mount.yml": [f"service `web`: bind mounts are not allowed (`./data:/data`); {BIND}"],
    "bind-mount-long.yml": [f"service `web`: bind mounts are not allowed (`/var/run/docker.sock`); {BIND}"],
    "volume-undeclared.yml": ["service `web`: volume `data` is not declared under top-level volumes:"],
    "volume-driver-opts.yml": [
        "volume `data` must be declared with no options (no driver, driver_opts, external or name)"
    ],
    "volume-external.yml": [
        "volume `data` must be declared with no options (no driver, driver_opts, external or name)"
    ],
    "volume-name.yml": [
        "volume `data` must be declared with no options (no driver, driver_opts, external or name)"
    ],
    "network-external.yml": [
        "network `edge` may only set `internal:` (no driver, driver_opts, external, name or ipam)"
    ],
    "network-reserved.yml": ["network name `golem-apps` is reserved for the deployer"],
    "privileged.yml": ["service `web`: `privileged` is not allowed"],
    "cap-add.yml": ["service `web`: `cap_add` is not allowed"],
    "devices.yml": ["service `web`: `devices` is not allowed"],
    "network-mode.yml": ["service `web`: `network_mode` is not allowed"],
    "pid.yml": ["service `web`: `pid` is not allowed"],
    "ipc.yml": ["service `web`: `ipc` is not allowed"],
    "userns-mode.yml": ["service `web`: `userns_mode` is not allowed"],
    "security-opt.yml": ["service `web`: `security_opt` is not allowed"],
    "sysctls.yml": ["service `web`: `sysctls` is not allowed"],
    "ports.yml": [
        "service `web`: `ports` is not allowed (set golem.port on the public service; "
        "services reach each other over the project network)"
    ],
    "container-name.yml": ["service `web`: `container_name` is not allowed (the deployer names containers)"],
    "env-file.yml": ["service `web`: `env_file` is not allowed (list variables under environment:)"],
    "extends.yml": ["service `web`: `extends` is not allowed (put everything in deploy/compose.yml)"],
    "include.yml": ["`include` is not allowed (put everything in deploy/compose.yml)"],
    "secrets-file.yml": [
        "`secrets` is not allowed (use environment: or a config with inline content:)",
        "service `web`: `secrets` is not allowed (use environment: or a config with inline content:)",
    ],
    "configs-file.yml": [
        "config `conf` must have inline `content:` and nothing else "
        "(file, environment and external configs are not allowed)"
    ],
    "project-name.yml": ["`name` is not allowed (the deployer sets the project name)"],
    "traefik-label.yml": [
        "service `web`: label `traefik.http.routers.x.rule` is not allowed (the deployer writes all routing)"
    ],
    "traefik-label-list.yml": [
        "service `web`: label `Traefik.enable` is not allowed (the deployer writes all routing)"
    ],
    "golem-label.yml": [
        "service `web`: label `golem.slug` is not allowed (only golem.public and golem.port)"
    ],
    "memory-missing.yml": ["service `web`: a memory limit is required (for example mem_limit: 128m)"],
    "memory-over-service-cap.yml": ["service `web`: memory limit 1024 MB is over the per-service cap of 512 MB"],
    "memory-over-project-cap.yml": ["total memory limit 1200 MB is over the per-project cap of 1024 MB"],
    "public-missing.yml": ["exactly one service needs the label golem.public=true (none found)"],
    "public-twice.yml": ["exactly one service needs the label golem.public=true (web, admin)"],
    "public-no-port.yml": ["service `web`: the public service needs the label golem.port=<port>"],
    "port-on-private.yml": ["service `db`: label golem.port is only allowed on the public service"],
    "interpolation.yml": [
        "`$` interpolation is not allowed (at services.web.environment.TOKEN); write `$$` for a literal `$`"
    ],
    "duplicate-key.yml": ["invalid YAML: duplicate key `image`"],
    "yaml-tag.yml": ["invalid YAML: could not determine a constructor for the tag '!override'"],
    "anchors.yml": ["YAML anchors and aliases are not allowed"],
    "deploy-devices.yml": [
        "service `web`: `deploy.resources.reservations.devices` is not allowed "
        "(deploy: may only set resources.limits and resources.reservations)"
    ],
}


def read(name: str) -> str:
    return (FIXTURES / name).read_text()


def reasons_for(text: str, policy: Policy = Policy(), slug: str = "hello") -> list[str]:
    with pytest.raises(Rejected) as excinfo:
        validate_compose(text, slug, policy)
    return excinfo.value.reasons


def test_valid_fixture_passes():
    assert validate_compose(read("valid.yml"), "hello") == Project(("web", "db", "cache"), "web", 3000, volumes=("backups", "pgdata"))


def test_the_hello_example_passes_as_it_is():
    """examples/hello is pushed as it stands: nothing in it to fill in."""
    text = (Path(__file__).parents[2] / "examples" / "hello" / "deploy" / "compose.yml").read_text()
    assert validate_compose(text, "hello") == Project(("web",), "web", 80)


def test_a_projects_second_image_passes():
    project = validate_compose(read("image-own-second.yml"), "hello")
    assert project.services == ("web", "worker")
    assert project.images == {"web": "golem.local/hello", "worker": "golem.local/hello/worker"}


@pytest.mark.parametrize("name", sorted(REJECTIONS))
def test_bad_fixture_is_rejected_with_exact_reason(name):
    assert reasons_for(read(name)) == REJECTIONS[name]


def test_every_fixture_is_covered():
    on_disk = {p.name for p in FIXTURES.glob("*.yml")}
    assert on_disk == {*PASSING, *REJECTIONS}


# --- Slugs and commits ----------------------------------------------------------


@pytest.mark.parametrize("slug", ["hello", "trees-quiz", "a1", "0day", "a" * 31])
def test_good_slugs(slug):
    assert check_slug(slug) == slug


@pytest.mark.parametrize(
    "slug",
    ["", "a", "Hello", "-hello", "hello-", "hello_world", "hello.dev", "a" * 32, "hello\n", None, 42],
)
def test_bad_slugs(slug):
    with pytest.raises(Rejected) as excinfo:
        check_slug(slug)
    assert excinfo.value.reasons == ["slug must match ^[a-z0-9][a-z0-9-]{1,30}$ and not end in `-`"]


@pytest.mark.parametrize("slug", ["golem", "projects", "www", "status", "traefik", "deployer", "api", "mail"])
def test_reserved_slugs(slug):
    with pytest.raises(Rejected) as excinfo:
        check_slug(slug)
    assert excinfo.value.reasons == [f"slug `{slug}` is reserved"]


def test_good_sha():
    sha = "0123456789abcdef0123456789abcdef01234567"
    assert check_sha(sha) == sha


@pytest.mark.parametrize("sha", ["main", "0123456", "0123456789ABCDEF0123456789ABCDEF01234567", "0" * 40 + "\n", None])
def test_bad_sha(sha):
    with pytest.raises(Rejected):
        check_sha(sha)


# --- Images ---------------------------------------------------------------------


def said(image: str) -> str:
    """An image as the YAML in `service` reads it: a line break in a quoted value is a space."""
    return image.replace("\n", " ")


def service(image: str) -> str:
    return f"""
services:
  web:
    image: "{image}"
    mem_limit: 64m
    labels: {{golem.public: "true", golem.port: "80"}}
"""


@pytest.mark.parametrize(
    "image",
    [
        "golem.local/hello",
        "golem.local/hello/worker",
        "postgres",
        "postgres:18-alpine",
        "library/nginx:1.29",
        "docker.io/redis:8",
        "docker.io/library/caddy:2",
    ],
)
def test_allowed_images(image):
    validate_compose(service(image), "hello")


@pytest.mark.parametrize(
    "image",
    [
        "golem.local/hello/worker/deeper",  # one name under the project's, no more
        "golem.local/",
        "golem.local/hello/",
        "golem.local/../hello",
        "golem.local/hello\n",
        "golem.local:5000/hello",
        "golem.localx/hello",
        "evil.io/golem.local/hello",
        "docker.io/golem.local/hello",
        "golem.local",  # no project at all
        "ghcr.io/unlaunched/hello:1",  # the box has no registry token
        "ghcr.io/unlaunched-evil/hello:1",
        "docker.io/evil/postgres:18",  # not the official one
        "quay.io/postgres:18",
        "postgresql:18",
        "traefik:v3",
    ],
)
def test_rejected_images(image):
    reasons = reasons_for(service(image))
    assert reasons == [f"service `web`: image `{said(image)}` is not allowed; {USE}"]


@pytest.mark.parametrize(
    ("slug", "image", "ok"),
    [
        ("trees", "golem.local/trees", True),
        ("trees", "golem.local/hello", False),
        ("hello", "golem.local/hello-2", False),  # a slug that only starts with this one
        ("hello-2", "golem.local/hello", False),
        ("hello-2", "golem.local/hello-2/web", True),
        ("a1", "golem.local/a1", True),
    ],
)
def test_a_project_runs_only_its_own_images(slug, image, ok):
    if ok:
        validate_compose(service(image), slug)
    else:
        mine = f"golem.local/{slug}"
        assert reasons_for(service(image), slug=slug) == [
            f"service `web`: image `{image}` is another project's; this project's are {mine} and {mine}/<name>"
        ]


@pytest.mark.parametrize("pin", [":1", ":latest", ":" + "a" * 40, "@sha256:" + "b" * 64, ":1@sha256:" + "b" * 64])
@pytest.mark.parametrize("name", ["golem.local/hello", "golem.local/hello/worker"])
def test_an_own_image_is_never_tagged(name, pin):
    assert reasons_for(service(name + pin)) == [
        f"service `web`: image `{name}{pin}` must have no tag or digest: the deployer pins it to the commit being deployed"
    ]


# ghcr.io/<org>/: the old way, only on a box that still has its registry token.


@pytest.mark.parametrize(
    "image",
    ["ghcr.io/unlaunched/hello", "ghcr.io/unlaunched/hello:latest", "ghcr.io/unlaunched/trees/web:3f2a9c1", "ghcr.io/unlaunched/hello@sha256:" + "a" * 64],
)
def test_with_the_registry_token_ghcr_images_of_the_org_still_pass(image):
    validate_compose(service(image), "hello", GHCR)
    assert reasons_for(service(image)) == [f"service `web`: image `{image}` is not allowed; {USE}"]  # and without it, not


@pytest.mark.parametrize(
    "image",
    [
        "ghcr.io/unlaunched-evil/hello:1",  # look-alike org
        "ghcr.io/Unlaunched/hello:1",
        "ghcr.io/unlaunched/../evil/hello:1",
        "ghcr.io/unlaunched/",
        "ghcr.io/unlaunched/hello:1\n",
        "evil.io/ghcr.io/unlaunched/hello:1",
    ],
)
def test_with_the_registry_token_only_the_orgs_ghcr_images_pass(image):
    assert reasons_for(service(image), GHCR) == [f"service `web`: image `{said(image)}` is not allowed; {USE}"]


def test_the_own_image_rules_hold_with_the_registry_token_too():
    assert reasons_for(service("golem.local/other"), GHCR) == [f"service `web`: image `golem.local/other` is another project's; {MINE}"]
    assert "must have no tag or digest" in reasons_for(service("golem.local/hello:1"), GHCR)[0]


def test_org_comes_from_policy():
    validate_compose(service("ghcr.io/other/hello:1"), "hello", Policy(org="other", ghcr=True))


# --- Smaller rules --------------------------------------------------------------


def test_memory_caps_come_from_policy():
    text = service("golem.local/hello").replace("64m", "600m")
    validate_compose(text, "hello", Policy(service_mem_cap_mb=1024))


@pytest.mark.parametrize("size", ["128m", "128M", "128mb", "0.25g", "1048576", "512k"])
def test_memory_size_formats(size):
    validate_compose(service("golem.local/hello").replace("64m", size), "hello")


def test_invalid_memory_size():
    text = service("golem.local/hello").replace("64m", "lots")
    assert reasons_for(text) == ["service `web`: memory limit `lots` is not a valid size"]


def test_memory_set_twice():
    text = service("golem.local/hello") + "    deploy: {resources: {limits: {memory: 64m}}}\n"
    assert reasons_for(text) == [
        "service `web`: set the memory limit once, as mem_limit or deploy.resources.limits.memory"
    ]


def test_non_string_keys_are_rejected():
    text = service("golem.local/hello") + "    environment: {no: 1}\n"
    assert reasons_for(text) == ["keys must be strings (found `False`; quote it)"]


def test_file_size_cap():
    text = service("golem.local/hello") + "#" * 70_000
    assert reasons_for(text) == ["compose file is over 64 KB"]


@pytest.mark.parametrize("text", ["", "just a string", "- a\n- list\n"])
def test_not_a_mapping(text):
    assert reasons_for(text) == ["compose file must be a mapping"]


def test_no_services():
    assert reasons_for("volumes: {}\n") == ["`services` must be a non-empty mapping"]


HELLO = service("golem.local/hello")


@pytest.mark.parametrize(
    "extra, reason",
    [
        (
            "    restart: sometimes\n",
            "service `web`: restart must be one of always, no, on-failure, unless-stopped",
        ),
        (
            "    networks: [backend]\n",
            "service `web`: network `backend` is not declared under top-level networks:",
        ),
        (
            "    networks: {default: {ipv4_address: 10.0.0.5}}\n",
            "service `web`: network `default` may only set aliases",
        ),
        (
            "    volumes: [{type: volume, source: data, target: /d, volume: {subpath: x}}]\nvolumes: {data: }\n",
            "service `web`: long-form volume entries may only set type: volume, source, target and read_only",
        ),
        (
            "    volumes: ['data:/d:z']\nvolumes: {data: }\n",
            "service `web`: volume entry `data:/d:z` is invalid; use <volume>:<path>[:ro]",
        ),
        (
            "    configs: [nginx]\n",
            "service `web`: config `nginx` is not declared under top-level configs:",
        ),
    ],
)
def test_service_rules(extra, reason):
    assert reasons_for(HELLO + extra) == [reason]


@pytest.mark.parametrize("name", ["hello.golem", "Web", "-web", "a" * 64])
def test_service_names(name):
    text = HELLO.replace("  web:", f"  {name}:")
    assert reasons_for(text) == [f"service name `{name}` is invalid (lowercase letters, digits, `-` and `_`)"]


def test_docker_labels_are_reserved():
    text = HELLO.replace("labels: {", "labels: {com.docker.compose.project: someone-else,")
    assert reasons_for(text) == [
        "service `web`: label `com.docker.compose.project` is not allowed (reserved for Docker)"
    ]


def test_public_label_must_be_true():
    text = HELLO.replace('golem.public: "true"', "golem.public: maybe")
    assert reasons_for(text) == [
        "service `web`: label golem.public must be `true`",
        "service `web`: label golem.port is only allowed on the public service",
        "exactly one service needs the label golem.public=true (none found)",
    ]


@pytest.mark.parametrize("port", ["http", "0", "65536", "-1"])
def test_public_port_must_be_a_port(port):
    text = HELLO.replace('golem.port: "80"', f'golem.port: "{port}"')
    assert reasons_for(text) == ["service `web`: label golem.port must be a port number from 1 to 65535"]


def test_unquoted_public_label_is_accepted():
    text = HELLO.replace('golem.public: "true"', "golem.public: true").replace('"80"', "80")
    assert validate_compose(text, "hello") == Project(("web",), "web", 80)


def test_several_problems_are_reported_together():
    text = """
services:
  web:
    image: golem.local/hello
    privileged: true
    ports: ["80:80"]
    labels: {golem.public: "true", golem.port: "80"}
"""
    assert reasons_for(text) == [
        "service `web`: `privileged` is not allowed",
        "service `web`: `ports` is not allowed (set golem.port on the public service; "
        "services reach each other over the project network)",
        "service `web`: a memory limit is required (for example mem_limit: 128m)",
    ]


def test_golem_has_both_its_hosts():
    from deployer.compose import golem_route

    routers = golem_route("unlaunched.dev")["http"]["routers"]
    assert {name: r["rule"] for name, r in routers.items()} == {
        "golem": "Host(`golem.unlaunched.dev`)",
        "projects": "Host(`projects.unlaunched.dev`)",
    }
    assert {r["service"] for r in routers.values()} == {"golem"}
