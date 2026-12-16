FROM docker:29-cli AS docker
FROM ghcr.io/astral-sh/uv:0.12 AS uv

FROM python:3.13-slim
# One of golem's own images: an upgrade prunes the ones nothing runs any more (upgrade.py).
LABEL golem.part=deployer
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*
COPY --from=docker /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker /usr/local/libexec/docker/cli-plugins/docker-compose /usr/local/libexec/docker/cli-plugins/docker-compose
# The upgrade helper (deployer/upgrade.py) rebuilds golem from this image, with BuildKit (buildx):
# faster than the classic builder compose falls back to without it. golem's Dockerfile builds with either.
COPY --from=docker /usr/local/libexec/docker/cli-plugins/docker-buildx /usr/local/libexec/docker/cli-plugins/docker-buildx
COPY --from=uv /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY deployer ./deployer

ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz')"
CMD ["python", "-m", "deployer"]
