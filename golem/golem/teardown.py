"""Deleting a project: everything golem made for it (its card on the projects page too)
but the GitHub repo, which nothing golem holds can delete. Used by deleting a project and by the nuke, and
(without the deployer) when golem checks over a repo and doesn't adopt it."""

from __future__ import annotations

import asyncio
import shutil

from .config import Settings
from .deployer_client import Deployer
from .store import Project, Store
from .workspace import Workspace


async def delete_project(
    project: Project, settings: Settings, store: Store, workspace: Workspace, deployer: Deployer
) -> None:
    """Stop the project's jobs first. If a step fails (DeployerError, WorkspaceError), the steps
    after it haven't happened and the project is still listed, so running this again finishes."""
    await deployer.delete(project.slug)  # the site, its data and its route
    await forget_project(project, settings, store, workspace)


async def forget_project(project: Project, settings: Settings, store: Store, workspace: Workspace) -> None:
    """Everything golem keeps of a project on its own side: the checkout and its jobs' trees, the
    records and logs, the card. All a repo golem checked over and didn't adopt ever had. A tree
    left behind if this fails part-way goes with the next tidy (Scheduler.tidy)."""
    await workspace.remove(project.slug)
    card = store.card(project.slug)
    for job_id in store.delete_project(project.slug):
        await workspace.drop_tree(project.slug, job_id)
        await asyncio.to_thread(shutil.rmtree, settings.job_logs(job_id), ignore_errors=True)
    if card and card.image:  # its screenshot on the projects page
        (settings.state_dir / "cards" / card.image).unlink(missing_ok=True)
    settings.lessons(project.slug).unlink(missing_ok=True)  # a project in a vacuum's own lessons
    await asyncio.to_thread(shutil.rmtree, settings.memory(project.slug), ignore_errors=True)  # and memories
