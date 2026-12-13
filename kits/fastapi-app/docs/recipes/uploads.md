# Uploads

Images people upload, kept as files in the data volume (so they survive a deploy) under a
random name, checked by their own bytes, and served by a route. A table keeps the name.

## Where they go: a setting

In `app/settings.py`'s `Settings`:

```python
uploads_path: Path = Path("data/uploads")
```

(`data/` is the `data` volume in the image, beside the database.)

## How big

The app refuses any request over `max_body_mb` (settings, 20 by default) before it's
kept: FastAPI otherwise writes a whole upload to disk before the route, or its
`SignedIn`, runs. The model has its own, smaller limit for one image. An app for bigger
files raises `max_body_mb`.

## The model: keep, check, find

```python
"""Uploaded images, kept as files in the data volume under a random name: the name is what a
table keeps, and what /uploads/<name> serves."""

import re
import secrets
from pathlib import Path

from app.settings import settings

MAX_BYTES = 5 * 1024 * 1024
NAME_RE = re.compile(r"^[A-Za-z0-9_-]{22}\.(png|jpg|gif|webp)$")


def kind(data: bytes) -> str | None:
    """What kind of image the bytes are, by their first bytes (never by what the browser says)."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def store(data: bytes) -> str | None:
    """Keeps an image; its name, or None if it isn't one of the kinds or is too big."""
    found = kind(data)
    if found is None or len(data) > MAX_BYTES:
        return None
    name = f"{secrets.token_urlsafe(16)}.{found}"
    folder = settings().uploads_path
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)
    return name


def path_of(name: str) -> Path | None:
    """The file for a name `store` gave, or None for any other name (so no path escapes)."""
    if not NAME_RE.match(name):
        return None
    path = settings().uploads_path / name
    return path if path.is_file() else None
```

## The routes: upload, and serve

A form with a file is `multipart/form-data`; `image: Annotated[UploadFile, File()]` takes it.

```python
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

from app import web
from app.auth.current import SignedIn
from app.models import uploads

router = APIRouter(include_in_schema=False)  # pages, not the API


@router.get("/uploads", name="uploads")
def form(request: Request, user: SignedIn) -> HTMLResponse:
    return web.render(request, "uploads/index.html", {"errors": {}})


@router.post("/uploads", name="upload")
def upload(request: Request, user: SignedIn, image: Annotated[UploadFile, File()]) -> Response:
    name = uploads.store(image.file.read(uploads.MAX_BYTES + 1))
    if name is None:
        errors = {"image": "That isn't a PNG, JPEG, GIF or WebP image of 5 MB or less."}
        return web.render(request, "uploads/index.html", {"errors": errors}, status=422)
    # Keep `name` where it belongs (a column on the thing it's for), then show it:
    return web.render(request, "uploads/index.html", {"errors": {}, "name": name})


@router.get("/uploads/{name}", name="uploaded")
def uploaded(name: str) -> FileResponse:
    path = uploads.path_of(name)
    if path is None:
        raise HTTPException(status_code=404, detail="There's no such file.")
    return FileResponse(path, headers={"Cache-Control": "public, max-age=31536000, immutable"})
```

```html
{% extends "layout.html" %}
{% from "ui/button.html" import button %}
{% from "ui/field.html" import field %}
{% block title %}Upload · {% endblock %}
{% block content %}
  <h1>Upload an image</h1>
  {% if name %}<img src="{{ path('uploaded', name=name) }}" alt="What you uploaded">{% endif %}
  <form method="post" action="{{ path('upload') }}" enctype="multipart/form-data">
    {{ field("image", "Image", type="file", error=errors.get("image"), accept="image/png,image/jpeg,image/gif,image/webp") }}
    {{ button("Upload") }}
  </form>
{% endblock %}
```

With htmx, the form also needs `hx-encoding="multipart/form-data"`. To attach an upload to a
thing, keep its name in a column (`photo: Mapped[str | None] = mapped_column(String(40))`)
and show it with `path('uploaded', name=item.photo)`.

Photos from phones carry where they were taken (EXIF). Served to others, that's someone's
address: re-encode them with Pillow before keeping them (the documents recipe's
`images.thumbnail` does, and keeps no EXIF), or say on the page that they're shown as sent.

## Tests

The upload folder is a test's own:

```python
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.settings import settings

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.fixture(autouse=True)
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings(), "uploads_path", tmp_path)


def test_uploads_an_image_and_serves_it(sam: TestClient) -> None:
    response = sam.post("/uploads", files={"image": ("a.png", PNG, "image/png")})
    assert response.status_code == 200
    src = response.text.split('<img src="', 1)[1].split('"', 1)[0]
    assert sam.get(src).content == PNG


def test_refuses_what_isnt_an_image(sam: TestClient) -> None:
    response = sam.post("/uploads", files={"image": ("a.png", b"not an image", "image/png")})
    assert response.status_code == 422
    assert "isn&#39;t a PNG" in response.text


def test_needs_someone_signed_in(client: TestClient) -> None:
    response = client.post(
        "/uploads", files={"image": ("a.png", PNG, "image/png")}, follow_redirects=False
    )
    assert response.status_code == 303
```
