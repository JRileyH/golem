"""Every word the web app shows, in one file to read through: `just copy` writes it to copy.md.

It makes a throwaway golem in a temporary folder, fills it with demo.py's projects, signs in and
renders each page the way a browser would ask for it, then writes each page's text under its
headings, each piece with the element it sits in (`p.sub`, `summary`, `button`). Reading by
element is the point: when every card has a `p.hint`, that pattern shows here, where clicking
around the app wouldn't. Text on nearly every page (the nav, the widget's bar) is written once at
the top; a page shown for several projects or jobs is written once, with any words the others add.

Needs nothing running and touches no real golem: a laptop's checkout is enough.

    uv run python -m golem.copytext [out.md]

It reads what the server renders, so text that pages' scripts add later isn't in it, and nor is
what only a box that isn't a golem dev's shows (Settings.dev).
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

from starlette.testclient import TestClient

from . import demo, plan
from .config import Settings
from .deployer_client import DeployerError
from .harness import FakeHarness
from .prompts import Prompts
from .scheduler import Scheduler
from .store import Store
from .talk import Talk
from .web import create_app
from .workspace import LocalWorkspace

REPO = Path(__file__).resolve().parents[2]
EVERY = 0.6  # text on at least this share of routes is written once, under "On every page"
INLINE = {"a", "abbr", "b", "bdi", "code", "em", "i", "kbd", "mark", "q", "s", "small", "span", "strong", "sub", "sup", "time", "u", "wbr", "br"}
SKIP = {"script", "style", "template", "noscript"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
HEADINGS = {"h1": 1, "h2": 2, "h3": 3, "h4": 3, "h5": 3, "h6": 3}


class Words(HTMLParser):
    """A page's text as (heading level or 0, element, text), in order: each block element's own
    words (inline ones run into it), and the words in placeholders, tooltips and alt text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[tuple[int, str, str]] = []
        self.stack: list[str] = []  # open block elements, as tag.class
        self.buf: list[str] = []
        self.skip = 0
        self.svg = 0

    def _flush(self) -> None:
        text = re.sub(r" ([,.:;!?)])", r"\1", " ".join("".join(self.buf).split()))
        self.buf = []
        if not text or not self.stack:
            return
        where = self.stack[-1]
        self.out.append((HEADINGS.get(where.split(".")[0], 0), where, text))

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in SKIP:
            self.skip += 1
            return
        if tag == "svg":
            self.svg += 1
        if self.skip:
            return
        for attr in ("placeholder", "title", "alt"):
            if (said := (a.get(attr) or "").strip()) and not self.svg:
                self.out.append((0, f"{tag}[{attr}]", " ".join(said.split())))
        if tag == "input" and a.get("type") in ("submit", "button") and a.get("value"):
            self.out.append((0, "input[value]", a["value"]))
        if tag in INLINE or tag in VOID or (self.svg and tag != "title"):
            self.buf.append(" ")  # <b>12m</b><span>typical change</span> reads as two words
            return
        self._flush()
        cls = ".".join([c for c in (a.get("class") or "").split() if not re.fullmatch(r"c\d+", c)][:2])  # not a project's color
        self.stack.append(f"{tag}.{cls}" if cls else tag)

    def handle_endtag(self, tag):
        if tag in SKIP:
            self.skip = max(0, self.skip - 1)
            return
        if tag == "svg":
            self.svg = max(0, self.svg - 1)
        if self.skip or tag in INLINE or tag in VOID or (self.svg and tag != "title"):
            self.buf.append(" ")
            return
        self._flush()
        # Pop to the matching element; stray end tags are ignored.
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i].split(".")[0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if not self.skip and (not self.svg or (self.stack and self.stack[-1].startswith("title"))):
            self.buf.append(data)


def words(html: str) -> list[tuple[int, str, str]]:
    p = Words()
    p.feed(html)
    p._flush()
    return p.out


def _key(text: str) -> str:
    """The same words, whatever the numbers in them: '3 changes' and '12 changes' are one."""
    return re.sub(r"\d+([.,:]\d+)*", "#", text)


DATA = "‹…›"


def data(store: Store) -> Data:
    """What the database holds (the demo's names, requests, summaries, messages), and the steps'
    labels (from workflows/), as one pattern: what matches is the demo's, not the app's words.
    Only what's more than one word, besides projects' and tags' names, so a step called "change"
    or a state ("done") doesn't hide copy using the word."""
    found: set[str] = {w for p in store.projects() for w in (p.slug, p.name, p.tag or "")}

    def add(value) -> None:
        if isinstance(value, str):
            if value[:1] in "[{":
                try:
                    return add(json.loads(value))
                except ValueError:
                    pass
            for line in value.splitlines():
                if " " in (line := line.strip()):
                    found.add(line)
        elif isinstance(value, dict):
            for v in value.values():
                add(v)
        elif isinstance(value, list):
            for v in value:
                add(v)

    tables = [r[0] for r in store.db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    for table in tables:
        for row in store.db.execute(f"SELECT * FROM {table}"):  # noqa: S608 (names from sqlite_master)
            for value in tuple(row):
                add(value)
    labels = {plan.label(s).lower() for job in store.jobs(limit=1000) for s in store.steps(job.id)}
    found |= {plan.label(s) for job in store.jobs(limit=1000) for s in store.steps(job.id) if " " in plan.label(s)}
    found.discard("")
    alternatives = sorted(found, key=len, reverse=True)
    return Data(re.compile("|".join(rf"(?<!\w){re.escape(v)}(?!\w)" for v in alternatives)), labels)


@dataclass
class Data:
    pattern: re.Pattern  # the demo's data, anywhere in a text
    labels: set[str]  # steps' labels, masked only as a whole part of a text ("spec: done", "✓ spec")


SEGMENTS = re.compile(r"(: | · )")


def masked(text: str, demo: Data) -> str:
    """The text with the demo's data as ‹…›, "" if nothing else is left."""
    parts = [DATA if p.strip(" ✓▶?•").lower() in demo.labels else p for p in SEGMENTS.split(text)]
    out = re.sub(rf"({re.escape(DATA)}\s*)+", DATA + " ", demo.pattern.sub(DATA, "".join(parts))).strip()
    out = re.sub(r" ([,.:;!?)])", r"\1", out)
    return out if re.sub(rf"{re.escape(DATA)}|[\W\d_]", "", out) else ""


class NoDeployer:
    """The throwaway golem's deployer: there isn't one, so every call says so, as an unreachable
    deployer would, and pages show what they show then."""

    def __getattr__(self, name):
        async def call(*args, **kwargs):
            raise DeployerError("no deployer: this golem is for reading its pages")

        return call


def golem(tmp: Path) -> TestClient:
    """A throwaway golem in `tmp`, filled with demo.py's projects, signed in."""
    settings = Settings(
        base_domain="localhost", edge_port="", harness="fake", org="demo", deployer_url="http://deployer:8000",
        state_dir=tmp / "state", workspace_dir=tmp / "workspace", process_dir=REPO, web_password="copy",
        tmp_dir=tmp / "tmp", dev=True,
    )  # fmt: skip
    settings.state_dir.mkdir(parents=True)
    store = Store(settings.state_dir / "golem.db")
    scheduler = Scheduler(settings, store, Talk(store), FakeHarness(), LocalWorkspace(settings.workspace_dir), Prompts(settings), None)
    demo.fill(store, scheduler)
    scheduler.deployer = NoDeployer()  # after the demo: walking its jobs wants none (as demo.py runs)
    client = TestClient(create_app(settings, store, scheduler), base_url="https://golem.localhost")
    client.store = store
    return client


def pages(client: TestClient) -> list[tuple[str, str]]:
    """(route, path) for each page to read: every page once, and those with a slug or id once for
    each of the demo's."""
    store = client.store
    out = [(p, p) for p in ("/", "/p", "/new", "/settings", "/settings/modes", "/settings/tags", "/settings/agents", "/insights", "/reports", "/trials", "/projects")]
    for project in store.projects():
        for tail in ("", "/settings", "/staged", "/trials", "/proposals", "/memory", "/jobs"):
            out.append((f"/p/{{slug}}{tail}", f"/p/{project.slug}{tail}"))
    for job in store.jobs(limit=1000):
        out += [("/jobs/{id}", f"/jobs/{job.id}"), ("/p/{slug}/jobs/{id}", f"/p/{job.slug}/jobs/{job.id}")]
        out += [("/steps/{id}", f"/steps/{s.id}") for s in store.steps(job.id) if s.state != "pending"]
    return out


def read(client: TestClient) -> tuple[list[tuple[str, str, list]], list[tuple[str, str]]]:
    """Each page's words, with the demo's data masked (`masked`), and the pages that wouldn't
    render. Now is read signed out too, after signed in: the sign-in card."""
    demo_data = data(client.store)

    def text(html: str) -> list[tuple[int, str, str]]:
        out = []
        for level, where, said in words(html):
            if said := masked(said, demo_data) or (DATA if level else ""):
                out.append((level, where, said))
        return out

    got, broken = [], []
    signed_out = text(client.get("/").text)
    r = client.post("/login", data={"password": "copy", "back": "/"}, follow_redirects=False)
    if r.status_code != 303:
        sys.exit(f"Couldn't sign in to the throwaway golem: {r.status_code}")
    for route, path in pages(client):
        try:
            r = client.get(path)
        except Exception as e:  # a page that breaks on demo data is reported, not fatal
            broken.append((path, f"{type(e).__name__}: {e}"))
            continue
        if r.status_code != 200 or "text/html" not in r.headers.get("content-type", ""):
            broken.append((path, str(r.status_code)))
            continue
        if r.url.path != path:  # a redirect to a page read already (/trials is a part of Insights)
            continue
        got.append((route, path, text(r.text)))
        if path == "/":
            got.append(("/", "/ (signed out)", signed_out))
    return got, broken


def write(got: list[tuple[str, str, list]], broken: list[tuple[str, str]]) -> str:
    """The file: what's on nearly every page, then each route's words under its headings, a
    heading only when something new is under it."""
    on: dict[tuple[str, str], set[str]] = {}  # each line's routes: many jobs' pages count as one
    for route, _, ws in got:
        for level, where, said in ws:
            if not level:
                on.setdefault((where, _key(said)), set()).add(route)
    routes_n = len({route for route, _, _ in got})
    every = {k for k, rs in on.items() if len(rs) >= EVERY * routes_n}

    lines = [
        "# golem's words",
        "",
        f"Every page's text, rendered from demo data by `just copy`. Each line is the element it's in, then its words; "
        f"{DATA} is the demo's own data (names, requests, what golem said in its runs), # any number. Headings are "
        "the page's own. A route shown for several projects or jobs is written once, with what the others add.",
        "",
        "## On every page",
        "",
    ]
    done = set()
    for _, _, ws in got:
        for level, where, said in ws:
            if (k := (where, _key(said))) in every and k not in done:
                done.add(k)
                lines.append(f"- `{where}` {said}")

    routes: dict[str, list[tuple[str, list]]] = {}
    for route, path, ws in got:
        routes.setdefault(route, []).append((path, ws))
    for route, shown in routes.items():
        paths = [p for p, _ in shown]
        lines += ["", f"## {route}", ""]
        if len(paths) > 1:
            lines += [f"_From {len(paths)} pages: {', '.join(paths[:6])}{' …' if len(paths) > 6 else ''}_", ""]
        seen: set[tuple[str, str]] = set()
        for _, ws in shown:
            heads: list[tuple[int, str]] = []  # the headings over what comes next, not written yet
            for level, where, said in ws:
                if level:
                    heads = [h for h in heads if h[0] < level] + [(level, said)]
                    continue
                if (k := (where, _key(said))) in every or k in seen:
                    continue
                seen.add(k)
                for lv, head in heads:
                    lines += ["", f"{'#' * (lv + 2)} {head}", ""]
                heads = []
                lines.append(f"- `{where}` {said}")
    if broken:
        lines += ["", "## Pages that didn't render", ""] + [f"- {p}: {why}" for p, why in broken]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)) + "\n"


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="golem-copy-") as tmp:
        with golem(Path(tmp)) as client:
            text = write(*read(client))
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(text)
        print(f"Wrote {sys.argv[1]}: {text.count(chr(10))} lines.")
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
