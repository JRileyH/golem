"""bin/bootstrap.sh, which the deployer runs on every upgrade: what it writes into .env for the
box it's on. Each test runs it in a scratch checkout, with Docker faked."""

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FAKE_DOCKER = "#!/bin/sh\nexit 0\n"  # `docker compose config --quiet`: the compose files are another test's


def git(cwd: Path, *args: str) -> str:
    p = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, capture_output=True, text=True, check=True)
    return p.stdout.strip()


@pytest.fixture
def checkout(tmp_path):
    """golem's bootstrap.sh and .env.example in a checkout of their own, on main, cloned from GitHub."""
    repo = tmp_path / "golem"
    (repo / "bin").mkdir(parents=True)
    for name in ("bin/bootstrap.sh", ".env.example"):
        (repo / name).write_text((ROOT / name).read_text())
    (repo / "bin" / "bootstrap.sh").chmod(0o755)
    git(repo, "init", "--quiet", "--initial-branch=main")
    git(repo, "add", ".")
    git(repo, "commit", "--quiet", "-m", "golem")
    git(repo, "remote", "add", "origin", "git@github.com:JRileyH/golem.git")
    fake = tmp_path / "fakebin"
    fake.mkdir()
    (fake / "docker").write_text(FAKE_DOCKER)
    (fake / "docker").chmod(0o755)
    return repo


def bootstrap(repo: Path, *args: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "PATH": f"{repo.parent / 'fakebin'}:{os.environ['PATH']}"}
    return subprocess.run(["bin/bootstrap.sh", *args], cwd=repo, env=env, capture_output=True, text=True)


def env(repo: Path) -> dict[str, str]:
    lines = (repo / ".env").read_text().splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))


def setting(repo: Path, key: str, value: str) -> None:
    lines = [line for line in (repo / ".env").read_text().splitlines() if not line.startswith(f"{key}=")]
    (repo / ".env").write_text("\n".join([*lines, f"{key}={value}"]) + "\n")


def test_a_box_on_stable_runs_the_images_built_for_its_commit(checkout):
    git(checkout, "switch", "--quiet", "-c", "stable")
    done = bootstrap(checkout, "server")
    assert done.returncode == 0, done.stderr
    e = env(checkout)
    assert (e["GOLEM_DEV"], e["GOLEM_SOURCE"], e["GOLEM_IMAGES"]) == ("false", "JRileyH/golem", "ghcr.io/jrileyh")
    assert e["GOLEM_IMAGE_TAG"] == git(checkout, "rev-parse", "HEAD")
    assert "COMPOSE_FILE" not in e  # golem's Traefik on 80 and 443, and no building
    assert "golem: ghcr.io/jrileyh's images for stable" in done.stdout


def test_a_server_is_asked_for_no_github_token_and_no_registrys(checkout):
    """GitHub is connected from Settings, and a project's image comes from its build: what's left
    to fill in by hand is the domain, the org, Claude Code's token and the web password."""
    git(checkout, "switch", "--quiet", "-c", "stable")
    done = bootstrap(checkout, "server")
    assert done.returncode == 0, done.stderr
    assert done.stderr.strip() == "still to fill in by hand in .env: CLAUDE_CODE_OAUTH_TOKEN GOLEM_WEB_PASSWORD BASE_DOMAIN GITHUB_ORG"
    for key, value in {"CLAUDE_CODE_OAUTH_TOKEN": "t", "GOLEM_WEB_PASSWORD": "p", "BASE_DOMAIN": "example.com", "GITHUB_ORG": "my-org"}.items():
        setting(checkout, key, value)
    done = bootstrap(checkout, "server")
    assert (done.returncode, done.stderr) == (0, "")
    e = env(checkout)
    assert [e[k] for k in ("GOLEM_GITHUB_TOKEN", "DEPLOYER_GITHUB_TOKEN", "DEPLOYER_REGISTRY_USER", "DEPLOYER_REGISTRY_TOKEN")] == [""] * 4


def test_a_box_that_still_has_the_old_registry_values_keeps_them(checkout):
    """Until its projects have moved off ghcr.io, a box goes on logging in there with them."""
    git(checkout, "switch", "--quiet", "-c", "stable")
    assert bootstrap(checkout, "server").returncode == 0
    setting(checkout, "DEPLOYER_REGISTRY_USER", "someone")
    setting(checkout, "DEPLOYER_REGISTRY_TOKEN", "classic")
    assert bootstrap(checkout, "server").returncode == 0
    assert (env(checkout)["DEPLOYER_REGISTRY_USER"], env(checkout)["DEPLOYER_REGISTRY_TOKEN"]) == ("someone", "classic")


def test_a_checkout_of_main_is_a_golem_devs_and_builds_golem(checkout):
    done = bootstrap(checkout, "server")
    assert done.returncode == 0, done.stderr
    assert (env(checkout)["GOLEM_DEV"], env(checkout)["COMPOSE_FILE"]) == ("true", "compose.yml:compose.dev.yml")
    setting(checkout, "EDGE_PORT", "127.0.0.1:8800")
    assert bootstrap(checkout).returncode == 0  # again, in the mode it's in
    assert env(checkout)["COMPOSE_FILE"] == "compose.yml:compose.http.yml:compose.dev.yml"


def test_main_has_no_images_for_a_box_that_isnt_a_devs(checkout):
    (checkout / ".env").write_text((checkout / ".env.example").read_text())
    setting(checkout, "GOLEM_DEV", "false")
    done = bootstrap(checkout, "server")
    assert done.returncode == 1 and "follows stable or edge" in done.stderr and "git switch stable" in done.stderr


def test_golem_dev_is_said_once_and_kept(checkout):
    git(checkout, "switch", "--quiet", "-c", "edge")
    assert bootstrap(checkout, "server").returncode == 0 and env(checkout)["GOLEM_DEV"] == "false"
    setting(checkout, "GOLEM_DEV", "true")  # a dev trying edge: built here all the same
    assert bootstrap(checkout, "server").returncode == 0
    assert (env(checkout)["GOLEM_DEV"], env(checkout)["COMPOSE_FILE"]) == ("true", "compose.yml:compose.dev.yml")
    setting(checkout, "GOLEM_DEV", "yes")
    assert "GOLEM_DEV must be true or false" in bootstrap(checkout, "server").stderr


def test_local_mode_always_builds(checkout):
    git(checkout, "switch", "--quiet", "-c", "my-change")
    done = bootstrap(checkout, "local")
    assert done.returncode == 0, done.stderr
    e = env(checkout)
    assert (e["GOLEM_DEV"], e["COMPOSE_FILE"], e["BASE_DOMAIN"]) == ("true", "compose.yml:compose.http.yml:compose.dev.yml", "localhost")


@pytest.mark.parametrize(
    "origin, source",
    [
        ("https://github.com/JRileyH/golem.git", "JRileyH/golem"),
        ("https://github.com/someone/golem-fork", "someone/golem-fork"),
        ("ssh://git@github.com/Someone/golem.git", "Someone/golem"),
    ],
)
def test_golems_source_and_images_come_from_where_the_checkout_came_from(checkout, origin, source):
    git(checkout, "switch", "--quiet", "-c", "stable")
    git(checkout, "remote", "set-url", "origin", origin)
    assert bootstrap(checkout, "server").returncode == 0
    assert (env(checkout)["GOLEM_SOURCE"], env(checkout)["GOLEM_IMAGES"]) == (source, f"ghcr.io/{source.split('/')[0].lower()}")


def test_the_installer_parses():
    """install.sh runs only on a fresh box as root: here, at least, it's valid bash."""
    done = subprocess.run(["bash", "-n", str(ROOT / "install.sh")], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


@pytest.mark.parametrize("password, ok", [("Tr33s-and.Cards_42", True), ("has space", False), ("cost$5", False), ("a#b", False), ("it's", False), ('say"', False), ("back\\slash", False)])
def test_the_installer_turns_away_a_password_env_would_misread(password, ok):
    line = next(line for line in (ROOT / "install.sh").read_text().splitlines() if line.startswith("unsafe="))
    script = f"{line.split('  #')[0]}\n[[ $1 =~ $unsafe ]] && exit 1 || exit 0"
    assert (subprocess.run(["bash", "-c", script, "-", password]).returncode == 0) == ok


def test_a_checkout_not_from_github_has_no_images(checkout):
    git(checkout, "switch", "--quiet", "-c", "stable")
    git(checkout, "remote", "set-url", "origin", "/srv/git/golem.git")
    done = bootstrap(checkout, "server")
    assert done.returncode == 1 and "clone golem from GitHub" in done.stderr
