"""What an agent run reads GitHub with: no token in its environment, a read-only one in a file
golem writes again while the run goes on (tokens.write_hosts, scheduler.give_github), and git
asking gh for it (workspace.configure_git)."""

import asyncio
import os
import stat
import subprocess
from pathlib import Path

import pytest

from golem import scheduler as scheduler_module
from golem import workspace
from golem.harness import RunResult
from golem.store import INTERNAL
from golem.tokens import HOSTS, RENEW_BEFORE, REWRITE_EVERY, RUN_LEFT, Tokens, hosts_yml, write_hosts

NOW = 1_800_000_000.0


class Clock:
    def __init__(self):
        self.at = NOW

    def __call__(self) -> float:
        return self.at


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def connected(golem, clock):
    """A golem whose deployer holds an installed App, and whose scheduler gives runs tokens from it."""
    golem.deployer.clock = clock
    asyncio.run(golem.deployer.github_connect("code"))
    golem.deployer.app["installed"] = True
    golem.scheduler.tokens = Tokens(golem.deployer, "ghp_variable", now=clock)
    golem.store.add_project("trees", "Trees", "Tree flashcards.")
    return golem


def hosts(golem, job) -> str:
    return (golem.scheduler.github_dir(job) / HOSTS).read_text()


# --- The file ---------------------------------------------------------------------------------


def test_the_file_signs_gh_in_to_github_with_the_token_and_git_over_https():
    assert hosts_yml("ghs_abc") == "github.com:\n    oauth_token: ghs_abc\n    user: x-access-token\n    git_protocol: https\n"
    assert hosts_yml("") == "{}\n"  # signed in to nothing


def test_the_file_is_golems_alone_and_swapped_in_whole(tmp_path):
    folder = tmp_path / "job-7" / "gh"
    path = write_hosts(folder, "ghs_first")
    assert path == folder / HOSTS and path.read_text() == hosts_yml("ghs_first")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600 and stat.S_IMODE(folder.stat().st_mode) == 0o700
    write_hosts(folder, "ghs_second")
    assert path.read_text() == hosts_yml("ghs_second") and stat.S_IMODE(path.stat().st_mode) == 0o600
    assert [p.name for p in folder.iterdir()] == [HOSTS]  # nothing left beside it


def test_a_token_written_for_a_run_outlasts_the_next_writing():
    assert RUN_LEFT > REWRITE_EVERY > RENEW_BEFORE
    assert RUN_LEFT <= 30 * 60  # the deployer's promise for one it hands out (its MIN_LEFT)


def test_a_token_can_be_asked_for_with_more_left_than_golems_own_calls_need(connected, clock):
    tokens = connected.scheduler.tokens
    first = asyncio.run(tokens.get("trees", "read", RUN_LEFT))
    clock.at += 3600 - RUN_LEFT  # exactly enough left
    assert asyncio.run(tokens.get("trees", "read", RUN_LEFT)) == first
    clock.at += 1
    assert asyncio.run(tokens.get("trees", "read")) == first  # still fine for a single call
    assert asyncio.run(tokens.get("trees", "read", RUN_LEFT)) != first  # not for a run's next twenty minutes


# --- A run's environment ----------------------------------------------------------------------


def test_a_run_gets_no_token_in_its_environment_only_where_its_file_is(connected, monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "ghp_variable")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_another")
    job = connected.store.add_job("trees", "change", "x", "feature")
    env = connected.scheduler.worker_env(connected.store.project("trees"), job)
    assert "GH_TOKEN" not in env and "GITHUB_TOKEN" not in env
    assert env["GH_CONFIG_DIR"] == str(connected.settings.job_tmp(job.id) / "gh")
    assert not any(v in ("ghp_variable", "ghp_another") or v.startswith("ghs_") for v in env.values())


def test_without_github_a_run_gets_neither(golem, monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "ghp_variable")
    golem.store.add_project("trees", "Trees", "Tree flashcards.")
    job = golem.store.add_job("trees", "change", "x", "feature")
    env = golem.scheduler.worker_env(golem.store.project("trees"), job)
    assert "GH_TOKEN" not in env and "GH_CONFIG_DIR" not in env
    asyncio.run(golem.scheduler.give_github(golem.store.project("trees"), job))
    assert not golem.scheduler.github_dir(job).exists()


def test_golems_other_model_calls_get_no_github_token_either(monkeypatch):
    from golem.cards import DENY
    from golem.harness import model_env

    monkeypatch.setenv("GH_TOKEN", "ghp_variable")
    for deny in (scheduler_module.WORKER_ENV_DENY, DENY):
        assert "GH_TOKEN" not in model_env(deny)


# --- What the file holds ----------------------------------------------------------------------


def test_a_run_reads_github_with_a_read_only_token_for_its_own_project(connected):
    seen = []

    def script(call):
        folder = call.env.get("GH_CONFIG_DIR")
        seen.append((call.env.get("GH_TOKEN"), Path(folder, HOSTS).read_text() if folder else None))
        return RunResult("verdict", verdict={"verdict": "done", "message": "ok"}, session_id="s", usage={"num_turns": 1})

    connected.harness.script = script
    job = connected.store.add_job("trees", "change", "x", "feature")

    async def go():
        for _ in range(12):
            if seen:
                return
            await connected.step()

    asyncio.run(go())
    assert seen == [(None, hosts_yml("ghs_trees_read_1"))]  # there when the run started, and never in its environment
    assert connected.deployer.minted == [("trees", "read")]  # never a token that can write
    assert hosts(connected, job) == hosts_yml("ghs_trees_read_1")


def test_with_no_app_the_file_holds_the_token_variable_as_runs_always_had(golem):
    golem.scheduler.tokens = Tokens(golem.deployer, "ghp_variable")
    golem.store.add_project("trees", "Trees", "Tree flashcards.")
    job = golem.store.add_job("trees", "change", "x", "feature")
    asyncio.run(golem.scheduler.give_github(golem.store.project("trees"), job))
    assert hosts(golem, job) == hosts_yml("ghp_variable")


def test_golems_own_jobs_have_no_repo_and_get_no_token(connected):
    connected.store.add_project(INTERNAL, "golem", "golem itself")
    job = connected.store.add_job(INTERNAL, "change", "x", "feature")
    asyncio.run(connected.scheduler.give_github(connected.store.project(INTERNAL), job))
    assert hosts(connected, job) == "{}\n" and connected.deployer.minted == []


def test_a_run_isnt_started_when_the_deployer_cant_give_its_token(connected):
    connected.harness.script = lambda call: pytest.fail("the run was started")
    connected.deployer.github_fails = "the deployer didn't answer (ConnectError)"
    job = connected.store.add_job("trees", "change", "x", "feature")

    async def go():
        for _ in range(12):
            if any(s.error for s in connected.store.steps(job.id)):
                return
            await connected.step()

    asyncio.run(go())
    errors = [s.error for s in connected.store.steps(job.id) if s.error]
    assert errors and "no GitHub token for the run: the deployer didn't answer (ConnectError)" in errors[0]


# --- Kept while the run goes on ---------------------------------------------------------------


def test_the_file_is_written_again_while_the_run_goes_on(connected, clock, monkeypatch):
    monkeypatch.setattr(scheduler_module, "REWRITE_EVERY", 0.01)
    monkeypatch.setattr(scheduler_module, "GITHUB_RETRY", 0.01)
    project = connected.store.project("trees")
    job = connected.store.add_job("trees", "change", "x", "feature")

    async def go():
        await connected.scheduler.give_github(project, job)
        assert hosts(connected, job) == hosts_yml("ghs_trees_read_1")
        keeper = asyncio.create_task(connected.scheduler.keep_github(project, job))
        await asyncio.sleep(0.05)
        assert hosts(connected, job) == hosts_yml("ghs_trees_read_1")  # plenty left: the same one written again

        clock.at += 40 * 60  # twenty minutes left: not enough for the next twenty
        await asyncio.sleep(0.05)
        assert hosts(connected, job) == hosts_yml("ghs_trees_read_2")

        clock.at += 40 * 60
        connected.deployer.github_fails = "the deployer didn't answer (ConnectError)"
        await asyncio.sleep(0.05)
        assert hosts(connected, job) == hosts_yml("ghs_trees_read_2")  # the old one stays, and the keeper goes on
        assert not keeper.done()
        connected.deployer.github_fails = ""
        await asyncio.sleep(0.05)
        assert hosts(connected, job) == hosts_yml("ghs_trees_read_3")

        keeper.cancel()
        await asyncio.wait({keeper})
        assert keeper.cancelled()

    asyncio.run(go())


def test_without_github_there_is_nothing_to_keep(golem):
    golem.store.add_project("trees", "Trees", "Tree flashcards.")
    job = golem.store.add_job("trees", "change", "x", "feature")
    asyncio.run(asyncio.wait_for(golem.scheduler.keep_github(golem.store.project("trees"), job), 1))  # returns at once


def test_the_file_goes_with_the_jobs_scratch_directory(connected):
    job = connected.store.add_job("trees", "change", "x", "feature")
    asyncio.run(connected.scheduler.give_github(connected.store.project("trees"), job))
    tmp = connected.settings.job_tmp(job.id)
    assert connected.scheduler.github_dir(job).parent == tmp and (tmp / "gh" / HOSTS).is_file()
    connected.store.db.execute("UPDATE jobs SET state = 'done' WHERE id = ?", (job.id,))
    asyncio.run(connected.scheduler.tidy())
    assert not tmp.exists()


# --- git asks gh ------------------------------------------------------------------------------


@pytest.fixture
def git_home(tmp_path, monkeypatch):
    """A git config of the test's own, and a stand-in gh that answers git with whatever sign-in
    the asking process has, as gh does: GH_TOKEN, else its GH_CONFIG_DIR's file."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GH_CONFIG_DIR", raising=False)
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    gh = bin_ / "gh"
    gh.write_text(
        "#!/bin/sh\n"
        '[ "$1 $2 $3" = "auth git-credential get" ] || exit 0\n'
        'token="$GH_TOKEN"\n'
        '[ -n "$token" ] || token=$(sed -n "s/^ *oauth_token: //p" "$GH_CONFIG_DIR/hosts.yml" 2>/dev/null)\n'
        '[ -n "$token" ] || exit 1\n'
        'echo username=x-access-token\necho "password=$token"\n'
    )
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}{os.pathsep}{os.environ['PATH']}")
    return tmp_path


def asked(env: dict, host: str = "github.com") -> dict:
    """What git would sign in to `host` with, in a process with `env` added."""
    done = subprocess.run(["git", "credential", "fill"], input=f"protocol=https\nhost={host}\n\n", capture_output=True, text=True,
                          env={**os.environ, **env})  # fmt: skip
    return dict(line.split("=", 1) for line in done.stdout.splitlines() if "=" in line) if done.returncode == 0 else {}


def test_git_is_set_up_with_no_token_anywhere(git_home):
    asyncio.run(workspace.configure_git("golem@unlaunched.dev"))
    config = subprocess.run(["git", "config", "--global", "--get-all", workspace.GIT_ASKS_GH], capture_output=True, text=True).stdout
    assert config.split("\n") == ["", "!gh auth git-credential", ""]  # an empty helper first, then gh
    asyncio.run(workspace.configure_git("golem@unlaunched.dev"))  # every start: the same two lines, not four
    again = subprocess.run(["git", "config", "--global", "--get-all", workspace.GIT_ASKS_GH], capture_output=True, text=True).stdout
    assert again == config
    name = subprocess.run(["git", "config", "--global", "user.email"], capture_output=True, text=True).stdout.strip()
    assert name == "golem@unlaunched.dev"


def test_git_signs_in_with_what_the_asking_process_has(git_home):
    asyncio.run(workspace.configure_git("golem@unlaunched.dev"))
    # A call of golem's own: GH_TOKEN, for that call.
    assert asked({"GH_TOKEN": "ghs_trees_write_1"}) == {"protocol": "https", "host": "github.com", "username": "x-access-token", "password": "ghs_trees_write_1"}
    # A run's: the file in its GH_CONFIG_DIR, as it is when git asks.
    folder = git_home / "job-7" / "gh"
    write_hosts(folder, "ghs_trees_read_1")
    assert asked({"GH_CONFIG_DIR": str(folder)})["password"] == "ghs_trees_read_1"
    write_hosts(folder, "ghs_trees_read_2")  # written again mid-run: the next git call has the new one
    assert asked({"GH_CONFIG_DIR": str(folder)})["password"] == "ghs_trees_read_2"
    # Neither: nothing, and nothing asked of the Architect's terminal.
    assert "password" not in asked({})
    # And only for github.com.
    assert "password" not in asked({"GH_TOKEN": "ghs_trees_write_1"}, host="example.com")
