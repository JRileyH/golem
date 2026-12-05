"""golem's own gh and git calls carry the project's GitHub token, one call at a time (workspace.py)."""

import asyncio
import os

import pytest
from conftest import FakeDeployer

from golem import workspace
from golem.tokens import Tokens
from golem.workspace import GitHubWorkspace, PullRequest, WorkspaceError


class Calls:
    """Stands in for workspace.run: records each command with the environment it was given."""

    def __init__(self):
        self.seen: list[tuple[tuple[str, ...], dict | None]] = []
        self.answers: dict[tuple[str, ...], tuple[int, str]] = {}  # by a command's first words

    async def __call__(self, *args, cwd=None, env=None):
        self.seen.append((args, env))
        for start, answer in self.answers.items():
            if args[: len(start)] == start:
                return answer
        return 0, ""

    def env_of(self, *start: str) -> list[dict | None]:
        return [env for args, env in self.seen if args[: len(start)] == start]

    def ran(self, *start: str) -> bool:
        return any(args[: len(start)] == start for args, _ in self.seen)


@pytest.fixture
def calls(monkeypatch):
    calls = Calls()
    monkeypatch.setattr(workspace, "run", calls)
    return calls


@pytest.fixture
def deployer():
    d = FakeDeployer()
    asyncio.run(d.github_connect("code"))
    d.app["installed"] = True
    return d


@pytest.fixture
def ws(tmp_path, deployer):
    return GitHubWorkspace(tmp_path / "ws", "unlaunched", Tokens(deployer, "ghp_variable"), deployer)


def token_of(env: dict | None) -> str:
    return (env or {}).get("GH_TOKEN", "")


def test_every_github_call_carries_its_own_projects_write_token(ws, calls, deployer):
    calls.answers[("gh", "pr", "list")] = (0, "[]")

    async def go():
        await ws.repo_exists("hello")
        await ws.open_issue("other", "A title", "body")
        await ws.pull_request("hello", "golem/job-1")
        await ws.comment_issue("other", 3, "said")
        await ws.close_leftover_prs("third")

    asyncio.run(go())
    assert calls.seen and all(args[0] == "gh" for args, _ in calls.seen)
    for args, env in calls.seen:
        slug = next(word for word in args if word.startswith("unlaunched/")).split("/")[1]
        assert set(env) == {"GH_TOKEN"}
        assert token_of(env).startswith(f"ghs_{slug}_write_")
    assert deployer.minted == [("hello", "write"), ("other", "write"), ("third", "write")]  # one each, then kept


def test_git_gets_a_token_only_for_what_talks_to_github(ws, calls, tmp_path):
    (ws.path("hello") / ".git").mkdir(parents=True)

    async def go():
        await ws.git("hello", "fetch", "--quiet", "origin")
        await ws.git("hello", "push", "--quiet", "origin", "HEAD:main")
        await ws.git("hello", "status", "--porcelain")
        await ws.git("hello", "commit", "--quiet", "-m", "x")
        await ws.head("hello")
        await ws.clean("hello")

    asyncio.run(go())
    assert [token_of(env).startswith("ghs_hello_write_") for env in calls.env_of("git", "fetch") + calls.env_of("git", "push")] == [True, True]
    for local in ("status", "commit", "rev-parse"):
        assert calls.env_of("git", local) and all(env is None for env in calls.env_of("git", local))


def test_a_call_runs_with_its_token_and_golems_own_environment_never_holds_it(monkeypatch):
    monkeypatch.delenv("GH_TOKEN", raising=False)
    code, out = asyncio.run(workspace.run("sh", "-c", 'echo "$GH_TOKEN:$HOME"', env={"GH_TOKEN": "ghs_for_this_call"}))
    assert (code, out) == (0, f"ghs_for_this_call:{os.environ['HOME']}")  # added to golem's environment, not in place of it
    assert "GH_TOKEN" not in os.environ
    assert asyncio.run(workspace.run("sh", "-c", 'echo "[$GH_TOKEN]"')) == (0, "[]")


def test_the_app_wins_over_a_token_variable_still_in_golems_environment(monkeypatch):
    """The box moving over: GOLEM_GITHUB_TOKEN is still in .env, so in golem's environment, when the App is connected."""
    monkeypatch.setenv("GH_TOKEN", "ghp_variable")
    assert asyncio.run(workspace.run("sh", "-c", 'echo "$GH_TOKEN"', env={"GH_TOKEN": "ghs_app"})) == (0, "ghs_app")


def test_with_no_app_the_token_variable_is_what_every_call_carries(tmp_path, calls):
    ws = GitHubWorkspace(tmp_path / "ws", "unlaunched", Tokens(FakeDeployer(), "ghp_variable"), FakeDeployer())
    asyncio.run(ws.repo_exists("hello"))
    assert [token_of(env) for _, env in calls.seen] == ["ghp_variable"]


def test_with_neither_gh_is_left_to_say_it_isnt_signed_in(tmp_path, calls):
    ws = GitHubWorkspace(tmp_path / "ws", "unlaunched", Tokens(FakeDeployer(), ""), FakeDeployer())
    asyncio.run(ws.repo_exists("hello"))
    assert calls.seen == [(("gh", "repo", "view", "unlaunched/hello", "--json", "name"), None)]


def test_a_deployer_that_cant_give_a_token_fails_the_call_and_says_why(ws, calls, deployer):
    deployer.github_fails = "the deployer didn't answer (ConnectError)"
    with pytest.raises(WorkspaceError, match=r"^listing PRs on hello \(exit 1\): no GitHub token for hello: the deployer didn't answer \(ConnectError\)$"):
        asyncio.run(ws.pull_request("hello", "golem/job-1"))
    assert calls.seen == []  # gh was never started without it


def test_a_new_projects_repo_is_made_by_the_deployer(ws, calls, deployer):
    calls.answers[("gh", "repo", "view")] = (1, "GraphQL: Could not resolve to a Repository")
    path = asyncio.run(ws.ensure_repo("hello", "A greeting " + "x" * 400))
    assert path == ws.path("hello")
    assert deployer.repos == [("hello", ("A greeting " + "x" * 400)[:350])]
    assert not calls.ran("gh", "repo", "create")
    clone = calls.env_of("gh", "repo", "clone")
    assert len(clone) == 1 and token_of(clone[0]).startswith("ghs_hello_write_")


def test_a_repo_that_exists_isnt_made_again(ws, calls, deployer):
    asyncio.run(ws.ensure_repo("hello", "A greeting"))
    assert deployer.repos == [] and not calls.ran("gh", "repo", "create")


def test_with_no_app_the_repo_is_made_the_old_way(tmp_path, calls):
    deployer = FakeDeployer()
    ws = GitHubWorkspace(tmp_path / "ws", "unlaunched", Tokens(deployer, "ghp_variable"), deployer)
    calls.answers[("gh", "repo", "view")] = (1, "not found")
    asyncio.run(ws.ensure_repo("hello", "A greeting"))
    assert deployer.repos == []
    assert [token_of(env) for env in calls.env_of("gh", "repo", "create")] == ["ghp_variable"]


def test_the_deployer_refusing_a_repo_is_the_steps_error(ws, calls, deployer):
    calls.answers[("gh", "repo", "view")] = (1, "not found")
    asyncio.run(ws.repo_exists("hello"))  # its token is held before the deployer starts failing
    deployer.github_fails = "unlaunched/hello already exists on GitHub"
    with pytest.raises(WorkspaceError, match="^creating unlaunched/hello: unlaunched/hello already exists on GitHub$"):
        asyncio.run(ws.ensure_repo("hello", "A greeting"))
    assert not calls.ran("gh", "repo", "create")  # never the old way once an App is connected


def test_moving_a_repo_pushes_main_first_and_never_edits_the_repo(ws, calls, deployer):
    (ws.path("old") / ".git").mkdir(parents=True)
    target = asyncio.run(ws.move_repo("old", "new", "Renamed"))
    assert target == ws.path("new") and target.is_dir() and not ws.path("old").exists()
    assert deployer.repos == [("new", "Renamed")]
    pushes = [args for args, _ in calls.seen if args[:2] == ("git", "push")]
    url = "https://github.com/unlaunched/new.git"
    assert pushes == [
        ("git", "push", "--quiet", url, "refs/remotes/origin/main:refs/heads/main"),  # so main is the new repo's default
        ("git", "push", "--quiet", url, "refs/remotes/origin/*:refs/heads/*"),
        ("git", "push", "--quiet", url, "refs/tags/*:refs/tags/*"),
    ]
    assert not calls.ran("gh", "repo", "edit") and not calls.ran("gh", "repo", "create")
    assert [token_of(env).split("_")[1] for env in calls.env_of("git", "fetch")] == ["old"]  # read from the old repo with its token
    assert {token_of(env).split("_")[1] for env in calls.env_of("git", "push")} == {"new"}  # written to the new one with its own


def test_a_merge_carries_the_token_through_to_its_last_call(ws, calls):
    (ws.path("hello") / ".git").mkdir(parents=True)
    calls.answers[("gh", "pr", "view")] = (0, "abc1234")
    pr = PullRequest(5, "https://github.com/unlaunched/hello/pull/5", "f00")
    assert asyncio.run(ws.merge("hello", pr, "golem/job-5")) == "abc1234"
    talking = [(args[:3], token_of(env)) for args, env in calls.seen if args[0] == "gh" or args[1] in ("push", "fetch")]
    assert [what for what, _ in talking] == [("gh", "pr", "merge"), ("gh", "pr", "view"), ("git", "push", "--quiet"), ("git", "fetch", "--quiet")]
    assert all(token.startswith("ghs_hello_write_") for _, token in talking)
