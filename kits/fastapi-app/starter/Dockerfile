# Built for the server's architecture (Python packages are built per platform), in two stages:
# the dependencies and the app in a virtualenv, then only that on a slim Python.
FROM ghcr.io/astral-sh/uv:0.13-python3.13-trixie-slim AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev
COPY app ./app
COPY alembic.ini ./

FROM python:3.13-slim-trixie
# The system packages the app needs, as deploy/apt-packages lists them (none, to start with).
COPY deploy/apt-packages /tmp/apt-packages
RUN packages="$(grep -v '^#' /tmp/apt-packages | xargs)" \
    && if [ -n "$packages" ]; then \
         apt-get update && apt-get install -y --no-install-recommends $packages && rm -rf /var/lib/apt/lists/*; \
       fi \
    && rm /tmp/apt-packages
RUN useradd --create-home --uid 1000 app && mkdir -p /app/data && chown app:app /app/data
COPY --from=build --chown=app:app /app /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 DATABASE_PATH=/app/data/app.db
USER app
WORKDIR /app
EXPOSE 8000
# Migrations run as the app starts (app/main.py). The proxy in front sets X-Forwarded-*.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
