"""golem and a commit's image: the artifact goes from GitHub once the box has it, and an image
neither place has is built again, once."""

from __future__ import annotations

import asyncio
import json

import httpx
from test_flow import current, new_project, run, verdict
from test_trials import a_trial, keeps_previews, ready, trees

from golem import plan
from golem.deployer_client import IMAGE_GONE, DeployerClient, Deployment
from golem.workspace import CI, GitHubWorkspace, WorkspaceError

NO_IMAGE = "no image for this commit: its build must upload an artifact named `golem-image` (skills/new-repo.md)"
EXPIRED = "this commit's image has expired on GitHub; run its build again"


def gone(code: str = "image-missing") -> Deployment:
    return Deployment(False, problem=NO_IMAGE if code == "image-missing" else EXPIRED, code=code)


def test_a_good_deploy_deletes_the_commits_artifact(golem):
    async def go():
        await new_project(golem, [verdict("done"), verdict("done")])
        await golem.until("deploy")
        assert golem.workspace.images_deleted == []
        await golem.step()
        (slug, sha), *_ = golem.deployer.deploys
        assert golem.workspace.images_deleted == [(slug, sha)] and golem.workspace.rebuilt == []

    run(go())


def test_a_refused_deploy_deletes_nothing_and_rebuilds_nothing(golem):
    async def go():
        await new_project(golem, [verdict("done"), verdict("done")])
        await golem.until("deploy")
        golem.deployer.refuse = ["ports: not allowed; the deployer routes traffic itself"]
        await golem.step()
        assert golem.workspace.images_deleted == [] and golem.workspace.rebuilt == []
        assert current(golem, golem.store.jobs()[0].id).name == "fix"

    run(go())


def test_an_image_that_is_gone_is_built_again_then_deployed(golem):
    async def go():
        await new_project(golem, [verdict("done"), verdict("done")])
        await golem.until("deploy")
        golem.deployer.refuse = [gone()]
        await golem.step()
        job = golem.store.jobs()[0]
        step = current(golem, job.id)
        (slug, sha), *_ = golem.deployer.deploys
        assert golem.workspace.rebuilt == [(slug, sha)]
        assert (job.state, plan.label(step)) == ("parked", "deploy")  # waiting, as for any CI
        assert step.summary == f"The image of {sha[:7]} is no longer on GitHub or this box: its build is running again."
        assert golem.workspace.images_deleted == []

        golem.workspace.ci_results = [CI("pending", "build: in_progress")]
        await golem.step()
        assert current(golem, job.id).summary == "Waiting for CI on main: build: in_progress"
        assert len(golem.deployer.deploys) == 1  # not asked again until the build is done

        await golem.step()
        assert golem.store.step(step.id).state == "done"
        assert golem.deployer.deploys == [(slug, sha)] * 2 and golem.workspace.rebuilt == [(slug, sha)]
        assert golem.workspace.images_deleted == [(slug, sha)]

    run(go())


def test_an_expired_image_is_built_again_too(golem):
    async def go():
        await new_project(golem, [verdict("done"), verdict("done")])
        await golem.until("deploy")
        golem.deployer.refuse = [gone("image-expired")]
        await golem.step()
        assert len(golem.workspace.rebuilt) == 1

    run(go())


def test_a_second_refusal_fails_the_step_with_the_deployers_reason(golem):
    async def go():
        await new_project(golem, [verdict("done"), verdict("done")])
        await golem.until("deploy")
        golem.deployer.refuse = [gone(), gone()]
        await golem.step()  # built again
        await golem.step()  # and still no image
        job = golem.store.jobs()[0]
        failed = [s for s in golem.store.steps(job.id) if s.state == "failed"]
        assert [plan.label(s) for s in failed] == ["deploy"]
        assert len(golem.workspace.rebuilt) == 1  # once
        fix = current(golem, job.id)
        assert fix.name == "fix" and NO_IMAGE in fix.problem  # a worker's to fix: the workflow doesn't upload it

    run(go())


def test_the_next_deploy_step_may_rebuild_again(golem):
    """Once for a step, not for ever: the fix's own deploy gets its turn."""

    async def go():
        await new_project(golem, [verdict("done"), verdict("done")])
        await golem.until("deploy")
        golem.deployer.refuse = [gone(), gone()]
        await golem.step()
        await golem.step()
        golem.harness.script = [verdict("done")]
        await golem.step()  # the fix
        await golem.until("deploy")
        golem.deployer.refuse = [gone()]
        await golem.step()
        assert len(golem.workspace.rebuilt) == 2

    run(go())


def test_a_commit_with_nothing_to_run_again_keeps_the_refusal(golem):
    async def go():
        await new_project(golem, [verdict("done"), verdict("done")])
        await golem.until("deploy")
        golem.workspace.rebuilds = 0
        golem.deployer.refuse = [gone()]
        await golem.step()
        assert current(golem, golem.store.jobs()[0].id).name == "fix" and len(golem.deployer.deploys) == 1

    run(go())


def test_a_rebuild_github_refuses_keeps_the_refusal(golem):
    async def go():
        await new_project(golem, [verdict("done"), verdict("done")])
        await golem.until("deploy")

        async def rebuild(slug, sha):
            raise WorkspaceError("running the build again failed: HTTP 403")

        golem.workspace.rebuild = rebuild
        golem.deployer.refuse = [gone()]
        await golem.step()
        fix = current(golem, golem.store.jobs()[0].id)
        assert fix.name == "fix" and NO_IMAGE in fix.problem

    run(go())


def test_an_artifact_that_wont_delete_never_fails_the_deploy(golem):
    async def go():
        await new_project(golem, [verdict("done"), verdict("done")])
        await golem.until("deploy")

        async def delete_image(slug, sha):
            raise WorkspaceError("deleting the image artifact failed: HTTP 403")

        golem.workspace.delete_image = delete_image
        await golem.step()
        job = golem.store.jobs()[0]
        assert [s.state for s in golem.store.steps(job.id) if s.kind == "deploy"] == ["done"]

    run(go())


def test_a_previews_artifact_goes_too_and_its_image_is_built_again_when_gone(golem):
    async def go():
        trees(golem)
        keeps_previews(golem)
        golem.deployer.refuse_variants = [gone("image-expired")]
        trial, (a, b) = await a_trial(golem)
        await golem.finish()
        shas = {j: golem.workspace.pushed[("trees", f"golem/job-{j}")] for j in (a.id, b.id)}
        assert golem.workspace.rebuilt == [("trees", shas[a.id])]
        assert sorted(golem.workspace.images_deleted) == sorted(("trees", sha) for sha in shas.values())
        assert [v[:2] for v in golem.deployer.variant_deploys].count(("trees", "t1a")) == 2
        assert ready(golem, a.id) and ready(golem, b.id)

    run(go())


# --- the deployer's answer, and the calls to GitHub ------------------------------------------------


def test_the_client_passes_on_the_deployers_code():
    def handler(request):
        slug = json.loads(request.content)["slug"]
        if slug == "gone":
            return httpx.Response(422, json={"ok": False, "reasons": [EXPIRED], "code": "image-expired"})
        if slug == "bad":
            return httpx.Response(422, json={"ok": False, "reasons": ["service `web`: `ports` is not allowed"]})
        return httpx.Response(200, json={"ok": True, "url": "https://trees.unlaunched.dev", "sha": "a" * 40, "image": "fetched"})

    client = httpx.AsyncClient(base_url="http://deployer:8000", transport=httpx.MockTransport(handler))
    d = DeployerClient("http://deployer:8000", "s", "admin", client)
    assert asyncio.run(d.deploy("gone", "a" * 40)) == Deployment(False, problem=EXPIRED, code="image-expired")
    assert asyncio.run(d.deploy_variant("gone", "t1a", "a" * 40)).code == "image-expired"
    assert asyncio.run(d.deploy("bad", "a" * 40)).code == ""
    assert asyncio.run(d.deploy("trees", "a" * 40)) == Deployment(True, url="https://trees.unlaunched.dev")


SHA = "0123456789abcdef0123456789abcdef01234567"


def gh(tmp_path, answers: dict[str, tuple[int, str]]) -> tuple[GitHubWorkspace, list[tuple[str, ...]]]:
    """A GitHubWorkspace whose every command is answered from `answers`, by the first key found in it."""
    ws, calls = GitHubWorkspace(tmp_path / "ws", "unlaunched"), []

    async def fake(slug, *args, cwd=None):
        calls.append(args)
        return next((answer for key, answer in answers.items() if key in " ".join(args)), (0, ""))

    ws.run = fake
    return ws, calls


def a_run(id, workflow_id, status="completed"):
    return {"id": id, "workflow_id": workflow_id, "name": "build", "status": status, "conclusion": "success" if status == "completed" else None}


def test_rebuilding_runs_the_latest_run_of_each_of_the_commits_workflows_again(tmp_path):
    runs = [a_run(1, 10), a_run(5, 10), a_run(2, 11), a_run(7, 12, "in_progress")]
    ws, calls = gh(tmp_path, {"actions/runs?head_sha": (0, json.dumps({"workflow_runs": runs}))})
    assert asyncio.run(ws.rebuild("trees", SHA)) == 3
    assert calls == [
        ("gh", "api", f"repos/unlaunched/trees/actions/runs?head_sha={SHA}&per_page=100"),
        ("gh", "api", "--silent", "-X", "POST", "repos/unlaunched/trees/actions/runs/5/rerun"),  # the workflow's latest, not run 1
        ("gh", "api", "--silent", "-X", "POST", "repos/unlaunched/trees/actions/runs/2/rerun"),
    ]  # and not run 7: still under way, about to make the image anyway


def test_rebuilding_a_commit_with_no_runs_starts_nothing(tmp_path):
    ws, calls = gh(tmp_path, {"actions/runs?head_sha": (0, json.dumps({"workflow_runs": []}))})
    assert asyncio.run(ws.rebuild("trees", SHA)) == 0 and len(calls) == 1


def test_a_rebuild_github_refuses_says_so(tmp_path):
    runs = json.dumps({"workflow_runs": [a_run(1, 10)]})
    for answers in ({"actions/runs?head_sha": (1, "HTTP 403")}, {"actions/runs?head_sha": (0, runs), "rerun": (1, "HTTP 403: Resource not accessible by integration")}):
        ws, _ = gh(tmp_path, answers)
        try:
            asyncio.run(ws.rebuild("trees", SHA))
        except WorkspaceError as e:
            assert "trees" in str(e) and "403" in str(e)
        else:
            raise AssertionError("no error")


def artifact(id, sha=SHA, name="golem-image", expired=False):
    return {"id": id, "name": name, "expired": expired, "workflow_run": {"head_sha": sha}}


def test_deleting_takes_only_this_commits_image_artifacts(tmp_path):
    listed = [artifact(1), artifact(2, sha="f" * 40), artifact(3, name="coverage"), artifact(4, expired=True), {**artifact(5), "workflow_run": None}, artifact(6)]
    ws, calls = gh(tmp_path, {"actions/artifacts?name": (0, json.dumps({"artifacts": listed}))})
    assert asyncio.run(ws.delete_image("trees", SHA)) == 2
    assert calls == [
        ("gh", "api", "repos/unlaunched/trees/actions/artifacts?name=golem-image&per_page=100"),
        ("gh", "api", "--silent", "-X", "DELETE", "repos/unlaunched/trees/actions/artifacts/1"),
        ("gh", "api", "--silent", "-X", "DELETE", "repos/unlaunched/trees/actions/artifacts/6"),
    ]


def test_a_delete_github_refuses_says_so(tmp_path):
    listed = json.dumps({"artifacts": [artifact(1)]})
    for answers in ({"actions/artifacts?name": (1, "HTTP 404")}, {"actions/artifacts?name": (0, listed), "DELETE": (1, "HTTP 403")}):
        ws, _ = gh(tmp_path, answers)
        try:
            asyncio.run(ws.delete_image("trees", SHA))
        except WorkspaceError as e:
            assert "image artifact" in str(e)
        else:
            raise AssertionError("no error")
