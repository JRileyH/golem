import uvicorn

from .app import create_app
from .audit import Audit
from .compose import Docker, dump, golem_route, write_atomic
from .config import Settings
from .deploy import Deployer
from .github_app import AppStore, GitHubApp, Reader
from .source import GitHubSource, LocalSource
from .upgrade import Upgrader


def main() -> None:
    settings = Settings.from_env()
    docker = Docker(settings.data_dir / "projects", settings.pull_policy)
    github = reader = None
    if settings.git_source == "github":
        # The box's own GitHub App, once the Architect connects one from Settings. Its key lives
        # in this container's volume and nowhere else.
        github = GitHubApp(settings.org, AppStore(settings.data_dir / "github" / "app.json"))
        reader = Reader(github, settings.github_token)
        source = GitHubSource(settings.org, reader)
        if settings.registry_token:  # the old way: only a box that still runs a project from ghcr.io has one
            docker.login("ghcr.io", settings.registry_user, settings.registry_token)
    else:
        source = LocalSource(settings.git_dir)
    # Traefik only watches the top of the routes directory, so the
    # status page's route lives beside the project routes.
    write_atomic(settings.routes_dir / "golem.yml", dump(golem_route(settings.base_domain)))
    audit = Audit(settings.data_dir / "audit.jsonl")
    audit.write(
        "start",
        "ok",
        git_source=settings.git_source,
        require_checks=settings.require_checks,
        delete=bool(settings.admin_secret),
        github=reader.using if reader else "off",  # app, token (the old variable) or none
        ghcr=settings.policy.ghcr,  # whether ghcr.io/<org>/ images are still allowed
    )
    mode = "local" if settings.base_domain == "localhost" else "server"
    upgrader = Upgrader(settings.golem_dir, settings.data_dir, mode, dev=settings.golem_dev)
    deployer = Deployer(settings, source, docker)
    deployer.images.sweep()  # a download this deployer was stopped in the middle of
    app = create_app(deployer, audit, settings.secret, settings.admin_secret, upgrader, github)
    uvicorn.run(app, host="0.0.0.0", port=8000, access_log=False)


if __name__ == "__main__":
    main()
