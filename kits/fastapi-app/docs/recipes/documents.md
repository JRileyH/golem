# Documents: PDFs and images

PDFs from HTML and CSS with WeasyPrint, and images with Pillow. Both are in the kit's
allowed packages.

## The packages, and what they need from the system

```sh
uv add "weasyprint==70.0" "pillow==13.0.0"
```

WeasyPrint needs Pango from the system, in the image, in CI and on golem's workers. Add to
`deploy/apt-packages`:

```text
libpango-1.0-0
libpangoft2-1.0-0
libharfbuzz-subset0
fonts-dejavu-core
```

The image installs them, and `bin/test` installs them in CI. Its own fonts go in
`app/static/fonts/` with an `@font-face` in the document's CSS (found from `base`, below).

## In the domain: HTML in, bytes out

WeasyPrint fetches whatever a document names: a `file://` path on the server, an address
inside its network. A document with anything people typed in it must fetch only from its
own folder, so `from_html` gives it a fetcher that does.

```python
"""PDFs from HTML, with WeasyPrint: the page's look from print CSS (@page, sizes in mm)."""

from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

from weasyprint import HTML
from weasyprint.urls import URLFetcher, URLFetcherResponse


class InsideOnly(URLFetcher):
    """Fetches only files under `base`, and data: URLs. WeasyPrint would otherwise fetch any
    address a document names: a file on the server, or a host inside its network."""

    def __init__(self, base: Path) -> None:
        super().__init__(allowed_protocols=("file", "data"))
        self.base = base.resolve()

    def fetch(self, url: str, headers: dict[str, str] | None = None) -> URLFetcherResponse:
        if url.startswith("file:"):
            path = Path(url2pathname(urlsplit(url).path)).resolve()
            if not path.is_relative_to(self.base):
                raise ValueError(f"not under the document's folder: {url}")
        return super().fetch(url, headers)


def from_html(html: str, base: Path) -> bytes:
    """The PDF of `html`; its relative links (fonts, images, CSS) are found under `base`, and
    nothing outside it is."""
    pdf = HTML(string=html, base_url=str(base), url_fetcher=InsideOnly(base)).write_pdf()
    if pdf is None:
        raise ValueError("WeasyPrint made no PDF")
    return pdf
```

```python
"""Images with Pillow: a smaller copy that fits a box, as WebP."""

from io import BytesIO

from PIL import Image


def thumbnail(data: bytes, box: tuple[int, int] = (400, 400)) -> bytes:
    with Image.open(BytesIO(data)) as image:
        image.thumbnail(box)
        out = BytesIO()
        image.save(out, format="WEBP", quality=85)
        return out.getvalue()
```

## A document is a template; a route sends the PDF

```html
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{{ item.name }}</title>
  <style>
    @page { size: A5; margin: 15mm; }
    body { font-family: sans-serif; font-size: 11pt; }
    h1 { font-size: 20pt; margin: 0 0 4mm; }
  </style>
</head>
<body>
  <h1>{{ item.name }}</h1>
  <p>Added {{ item.created_at.strftime("%-d %B %Y") }}.</p>
</body>
</html>
```

```python
@router.get("/gadgets/{item_id}/sheet.pdf", name="gadget_pdf")
def sheet(request: Request, session: DbSession, user: SignedIn, item_id: int) -> Response:
    item = gadgets.get(session, user.id, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    html = web.templates.get_template("documents/gadget.html").render(item=item)
    headers = {"Content-Disposition": f'inline; filename="gadget-{item.id}.pdf"'}
    return Response(pdf.from_html(html, web.STATIC), media_type="application/pdf", headers=headers)
```

A PDF takes WeasyPrint a moment (more for many pages): a route can make a small one while
someone waits; a long one is a job (the background-work recipe) that keeps the file, as
uploads do. WeasyPrint logs each step at INFO; quieten it in a module of your own with
`logging.getLogger("weasyprint").setLevel(logging.WARNING)` if it's noisy.

## Tests

```python
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from app.domain.documents import images, pdf


def test_makes_a_pdf(tmp_path: Path) -> None:
    made = pdf.from_html("<h1>Hello</h1>", tmp_path)
    assert made.startswith(b"%PDF-")


def test_makes_a_thumbnail_that_fits_its_box() -> None:
    big = BytesIO()
    Image.new("RGB", (1200, 600), "teal").save(big, format="PNG")
    small = Image.open(BytesIO(images.thumbnail(big.getvalue(), (400, 400))))
    assert (small.format, small.size) == ("WEBP", (400, 200))


def test_fetches_nothing_outside_its_folder(tmp_path: Path) -> None:
    (tmp_path / "doc").mkdir()
    (tmp_path / "doc" / "logo.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
    (tmp_path / "secret.txt").write_text("not for documents")
    fetcher = pdf.InsideOnly(tmp_path / "doc")
    assert fetcher.fetch((tmp_path / "doc" / "logo.svg").as_uri()) is not None
    for url in [(tmp_path / "secret.txt").as_uri(), "http://169.254.169.254/latest"]:
        with pytest.raises(
            ValueError, match=r"not under the document.s folder|disallowed protocol"
        ):
            fetcher.fetch(url)
```
