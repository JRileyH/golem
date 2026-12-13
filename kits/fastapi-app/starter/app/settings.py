"""The app's settings: from the environment (DATABASE_PATH=…), typed and checked as it starts."""

import json
from functools import cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

SITE_NAME: str = json.loads((Path(__file__).parent / "data" / "site.json").read_text())["name"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    database_path: Path = Path("data/app.db")
    max_body_mb: int = 20  # the most one request may send (an upload, say), in MB


@cache
def settings() -> Settings:
    return Settings()
