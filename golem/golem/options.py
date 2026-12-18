"""Options rounds: the Architect sees a few takes on something and picks one before it's built.

A request on a project's page that asks to see options ("I want a new art style, show me
three that are more chibi") starts a job on the Options workflow instead of the Change
one; so does picking the Options workflow. Its `options` step mocks each option up for real (screenshots,
and the files behind them, in docs/options/ on the job's branch) and returns them with
its verdict. The `choose` step, golem's own, posts them in the project's conversation as A, B,
C… with their pictures and waits for the Architect's reply. Their pick, with where its files are, goes
to the next step, which builds it. Asking for other options instead runs another round.

Whether a message wants options (prompts/request.md) and what a reply to them says
(prompts/pick.md) are cheap model calls; plain rules stand in when there's no model.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from . import plan
from .cards import DENY
from .config import Settings
from .harness import VERDICT_SCHEMA, Harness, model_env
from .store import Step

log = logging.getLogger(__name__)

LETTERS = "ABCDEF"
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}
IMAGES_SHOWN = 3  # an option's first few pictures are shown; the rest are just files
MAX_IMAGE_BYTES = 5 * 1024 * 1024
CALL_MODEL = "haiku"
# The options step's verdict: a step verdict, and when it's done, the options.
SCHEMA = {
    **VERDICT_SCHEMA,
    "properties": {
        **VERDICT_SCHEMA["properties"],
        "options": {
            "type": "array",
            "minItems": 2,
            "maxItems": len(LETTERS),
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "The option in a few words"},
                    "description": {"type": "string", "description": "One or two plain sentences: what it is, why pick it"},
                    "files": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Its files as paths from the repo root, the screenshots to show first",
                    },
                },
                "required": ["title", "description", "files"],
                "additionalProperties": False,
            },
        },
    },
}
# A design round (skills/design.md): its directions are the options, each with its own pages'
# pictures; and the doc they're all in, the pages they share, what else to decide, and a pick.
PAGES_SHOWN = 4  # pictures of the pages every direction shares (principles, logo sheet, decisions)
QUESTIONS = 8
MAX_DOC_BYTES = 10 * 1024 * 1024
DESIGN_SCHEMA = {
    **SCHEMA,
    "properties": {
        **SCHEMA["properties"],
        "doc": {"type": "string", "description": "The design doc: one self-contained HTML file, its path from the repo root"},
        "pages": {
            "type": "array",
            "maxItems": PAGES_SHOWN,
            "items": {"type": "string"},
            "description": "Pictures of the pages every direction shares, in order, as paths from the repo root",
        },
        "questions": {
            "type": "array",
            "maxItems": QUESTIONS,
            "items": {"type": "string"},
            "description": "What else there is to decide besides the direction, one question each, its choices by name, never by letter",
        },
        "recommendation": {"type": "string", "description": "Your pick in a sentence: the direction, and your answer to each question"},
        "skip": {"type": "string", "description": "Only if there's nothing to design: why, in a sentence, and no options"},
    },
}
# Agent steps that make options for a `choose` step to show, and the verdict each brings them in.
MAKERS = {"options": SCHEMA, "design": DESIGN_SCHEMA}
TITLE = {"type": "string", "description": "What it's about in 2 to 5 words, Title Case: 'Library View Redesign'"}
# With changes under way on a project that has room for another: which one the message is about.
REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"enum": ["pick", "more"]},
        "picked": {"type": "array", "items": {"enum": list(LETTERS)}},
    },
    "required": ["decision", "picked"],
    "additionalProperties": False,
}

# Without a model: a message that asks to see options, and replies that want other ones.
ASKS_RE = re.compile(
    r"\b(options?|alternatives?|variations?|mock ?ups?|choices)\b.*\b(pick|choose|decide|see|show|look)\b"
    r"|\b(pick|choose|decide|see|show|look)\b.*\b(options|alternatives|variations|mock ?ups|choices)\b"
    r"|\b(show|give) me (a few|some|two|three|four|five|\d)\b",
    re.I | re.S,
)
# Without a model: a question rather than a request phrased as one ("can you add…?").
QUESTION_RE = re.compile(
    r"^\s*(what|why|how|when|where|which|who|whose|is|are|was|were|does|do|did|has|have|should)\b|\?\s*$", re.I
)
REQUEST_RE = re.compile(r"^\s*((can|could|would|will) (you|u)|how about|what about)\b|\b(please|make|add|change|fix)\b", re.I)
LETTER_RE = re.compile(r"^\W*(?:[Oo]ption\s+)?([a-fA-F])\W*$|^\s*(?:[Oo]ption\s+)?([A-F])[,.:;!)\-]")
# Without a model: a message that asks for a whole new look (a design pass), not one change to it.
DESIGN_RE = re.compile(r"\b(redesign|design pass|re-?theme|rebrand|new look|look and feel|restyle)\b", re.I)
MORE_RE = re.compile(
    r"\b(none of (these|them|those)|(other|more|different|new) (options|ones|takes|ideas|directions)|another round|try again|start over"
    r"|something else)\b",
    re.I,
)


@dataclass
class Option:
    letter: str
    title: str
    description: str
    files: list[str]  # in the project's repo, from its root
    images: list[str]  # copies of its first pictures: file names in the job's options folder (folder())

    @property
    def where(self) -> str:
        """Its files in a few words: their folder, or the one file."""
        if len(self.files) == 1:
            return self.files[0]
        return f"{os.path.commonpath(self.files)}/" if self.files else ""


@dataclass
class Reply:
    more: bool  # the Architect wants other options instead
    picked: list[str]  # the letters the Architect chose, in their order; none leaves it to the worker


@dataclass
class Design:
    """What a design round brings besides its directions (the options)."""

    doc: str = ""  # the doc's copy: a file name in the job's options folder (folder())
    source: str = ""  # the doc in the repo, from its root
    pages: list[str] = field(default_factory=list)  # copies of the shared pages' pictures, in order
    questions: list[str] = field(default_factory=list)
    recommendation: str = ""
    skip: str = ""  # why there's nothing to design, when the step found nothing to


def folder(settings: Settings, job_id: int) -> Path:
    """Where copies of a job's option pictures are kept, for the conversation and the web app."""
    return settings.job_logs(job_id) / "options"


def collect(raw: object, checkout: Path, dest: Path, prefix: str) -> list[Option]:
    """The options a worker returned, lettered in order, with copies of their first pictures
    in `dest` (named `<prefix>-<letter>-<n>`). Only files inside the checkout count."""
    root = checkout.resolve()
    found: list[Option] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict) or len(found) == len(LETTERS):
            continue
        letter = LETTERS[len(found)]
        files, images = [], []
        for name in item.get("files") or []:
            path = _inside(root, name)
            if path is None:
                continue
            files.append(path.relative_to(root).as_posix())
            if len(images) < IMAGES_SHOWN:
                _copy_image(path, dest, f"{prefix}-{letter.lower()}-{len(images) + 1}", images)
        title = str(item.get("title") or "").strip()[:80] or f"Option {letter}"
        found.append(Option(letter, title, str(item.get("description") or "").strip()[:500], files[:30], images))
    return found


def collect_design(raw: dict, checkout: Path, dest: Path, prefix: str) -> tuple[Design, str]:
    """A design round's doc and shared pages (copied to `dest` as `<prefix>-doc.html` and
    `<prefix>-p-<n>`), its questions and its pick; and what's wrong with it, or "". The doc is
    served from golem's own site, so it has to be one file that runs nothing (web.DOC_POLICY)."""
    root = checkout.resolve()
    skip = " ".join(str(raw.get("skip") or "").split())[:300]
    pages: list[str] = []
    for name in raw.get("pages") or []:
        path = _inside(root, name)
        if path is not None and len(pages) < PAGES_SHOWN:
            _copy_image(path, dest, f"{prefix}-p-{len(pages) + 1}", pages)
    design = Design(
        pages=pages,
        questions=[q for q in (" ".join(str(x).split())[:300] for x in (raw.get("questions") or [])[:QUESTIONS]) if q],
        recommendation=" ".join(str(raw.get("recommendation") or "").split())[:500],
        skip=skip,
    )
    if skip:
        return design, ""
    named = str(raw.get("doc") or "").strip()
    path = _inside(root, named) if named else None
    if path is None:
        return design, "The design step returned no doc: one self-contained HTML file in the repo, its path in `doc`."
    if path.suffix.lower() not in (".html", ".htm"):
        return design, f"The design doc {named} isn't an HTML file."
    if path.stat().st_size > MAX_DOC_BYTES:
        return design, f"The design doc {named} is over {MAX_DOC_BYTES // 2**20} MB: subset its fonts and shrink its pictures."
    text = path.read_text(errors="replace").lower()
    if "<script" in text or "http-equiv" in text:
        return design, f"The design doc {named} has a <script> or http-equiv: it has to run nothing (skills/design.md)."
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, dest / f"{prefix}-doc.html")
    design.doc, design.source = f"{prefix}-doc.html", path.relative_to(root).as_posix()
    return design, ""


def _inside(root: Path, name: object) -> Path | None:
    """A file a worker named, if it's in the checkout (`root`, resolved) and not git's."""
    path = (root / str(name)).resolve()
    if not path.is_relative_to(root) or not path.is_file() or ".git" in path.relative_to(root).parts:
        return None
    return path


def _copy_image(path: Path, dest: Path, stem: str, into: list[str]) -> bool:
    """Copy a picture to `dest` as `stem` and its type, and add its name to `into`, if it's one golem shows."""
    suffix = path.suffix.lower()
    if suffix not in IMAGE_TYPES or path.stat().st_size > MAX_IMAGE_BYTES:
        return False
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, dest / f"{stem}{suffix}")
    into.append(f"{stem}{suffix}")
    return True


def design_of(step: Step | None) -> Design | None:
    """The design round a step that made options brought, if it's a design step's."""
    return Design(**step.design) if step and step.design else None


def makes(step: Step) -> bool:
    """Whether a step makes options for the Architect to pick from: an options or design block's (its
    contract, engine.CONTRACTS), known once it's run by what it made, or by golem's names for them."""
    return step.kind == "agent" and (step.name in MAKERS or bool(step.options) or bool(step.design))


def shown(steps: list[Step], step: Step) -> tuple[Step | None, list[Option]]:
    """The step that made the options a step is about, and its options: itself, or for a
    `choose` step, the latest maker before it (none of its own if that round was skipped)."""
    if makes(step):
        return step, [Option(**o) for o in step.options]
    if step.kind != "choose":
        return None, []
    made = next((s for s in reversed(steps) if s.position < step.position and makes(s)), None)
    return made, [Option(**o) for o in made.options] if made else []


def is_image(name: str) -> bool:
    """A name `collect` could have given a copy, `<step>-<letter>-<n>.<image type>`, or
    `collect_design` a shared page's, `<step>-p-<n>.<image type>`."""
    stem, _, suffix = name.rpartition(".")
    return bool(re.fullmatch(r"\d+-[a-fp]-\d+", stem)) and f".{suffix}" in IMAGE_TYPES


def is_doc(name: str) -> bool:
    """A name `collect_design` could have given a design doc's copy: `<step>-doc.html`."""
    return bool(re.fullmatch(r"\d+-doc\.html", name))


def picked(reply: Reply, found: list[Option], said: str) -> str:
    """What the pick step says it got: in "Done so far" for the step that builds it."""
    chosen = [o for letter in reply.picked for o in found if o.letter == letter]
    quote = f" You said: “{_short(said)}”." if said else ""
    if not chosen:
        return f"You didn't pick one option, so the next step decides from what you said.{quote}"
    names = " and ".join(f"{o.letter} ({o.title})" for o in chosen)
    files = [f"{o.letter} in {o.where}" if len(chosen) > 1 else o.where for o in chosen if o.files]
    where = f" Files: {'; '.join(files)}." if files else ""
    return f"You picked {names}.{quote}{where}"


def again(reply: Reply, found: list[Option], said: str, design: bool) -> str:
    """What the pick step says when the Architect wants another round: what they said, and what
    they settled on if they did ("B, but more icons"), for the next round's step."""
    quote = f"“{_first_line(said)}”"
    chosen = [o for letter in reply.picked for o in found if o.letter == letter]
    if chosen:
        names = " and ".join(f"{o.letter} ({o.title})" for o in chosen)
        files = "; ".join(o.where for o in chosen if o.where)
        return f"You settled on {names}{f' ({files})' if files else ''} and asked for another round: {quote}"
    return f"You asked for another round: {quote}" if design else f"You asked for other options: {quote}"


def _first_line(text: str, limit: int = 200) -> str:
    line = text.strip().splitlines()[0] if text.strip() else ""
    return line if len(line) <= limit else line[: limit - 1] + "…"


# --- reading the Architect --------------------------------------------------------------------


def asks_for_options(text: str) -> bool:
    """Without a model: whether a message asks to see options before anything's built."""
    return bool(ASKS_RE.search(text))


def plain_reply(text: str, letters: list[str]) -> Reply:
    """Without a model: a reply that's a letter ("B", "b, but bigger eyes") picks it; one that
    wants other options asks for more; anything else goes to the next step as it is."""
    match = LETTER_RE.match(text.strip())
    letter = (match.group(1) or match.group(2)).upper() if match else ""
    if letter in letters:
        return Reply(False, [letter])
    return Reply(bool(MORE_RE.search(text)), [])


def asks_a_question(text: str) -> bool:
    """Without a model: whether a message asks something rather than for something."""
    return bool(QUESTION_RE.search(text)) and not REQUEST_RE.search(text)


@dataclass
class Request:
    """What a request on a project's page asks for, and the title of the job it starts."""

    workflow: str  # the workflow it's for, by key
    title: str  # "" without a model: plan.title falls back to the Architect's words
    # Its part of the Architect's message, when the message held asks of several kinds (pieces);
    # "" for all of it.
    words: str = ""


@dataclass(frozen=True)
class Kind:
    """A workflow a project's message can be for: its key, whether it only looks (a question:
    builds nothing), what it's for in the Architect's words, and whether it stops for their pick
    (options, a design pass: `asks_you` in its file)."""

    key: str
    looks: bool
    ingest: str
    asks_you: bool = False

    @property
    def rank(self) -> int:
        """Where its job goes among those one message made (pieces): a question first, as it
        answers in minutes; then what waits on the Architect's pick, while they're still about,
        and so a new look lands before a change made on the old one; then the rest."""
        return 0 if self.looks else 1 if self.asks_you else 2


def pieces(verdict: dict, kinds: list[Kind]) -> list[Request]:
    """The jobs one message is, from the request call's verdict: one per kind of ask, never two of
    one kind (their words joined), in golem's order (Kind.rank), not the call's. A message of one
    kind is one job with all of the Architect's words; so is one the call split without saying
    which words go where, as the job that builds (a question inside a change is the change's).
    [] if the verdict names nothing golem has."""
    by_key = {k.key: k for k in kinds}
    found: dict[str, Request] = {}
    for job in verdict.get("jobs") or []:
        if not isinstance(job, dict) or job.get("workflow") not in by_key:
            continue
        key, words = job["workflow"], str(job.get("words") or "").strip()
        if key in found:
            found[key].words = f"{found[key].words}\n\n{words}".strip()
        else:
            found[key] = Request(key, plan.clean_title(job.get("title")), words)
    asked = sorted(found.values(), key=lambda r: by_key[r.workflow].rank)
    if len(asked) > 1 and all(r.words for r in asked):
        return asked
    one = next((r for r in asked if not by_key[r.workflow].looks), asked[0] if asked else None)
    return [Request(one.workflow, one.title)] if one else []


async def read_request(harness: Harness, settings: Settings, text: str, kinds: list[Kind], fallback: str = "",
                       aside: str = "") -> list[Request]:  # fmt: skip
    """Which workflows a request is for (`kinds`, by what each is for: a change, options to pick
    from first, a design pass, only an answer…): almost always one, but a message with asks of
    several kinds is a job for each (pieces). The same call names the jobs it starts. Without a
    model, one of golem's built-ins by rule, on the request's words alone; anything else is the
    `fallback`. `aside`: for the model, after the words (where it was asked: pointing.aside)."""
    by_key = {k.key: k for k in kinds}
    if settings.harness != "fake" and kinds:
        job = {
            "type": "object",
            "properties": {"workflow": {"enum": list(by_key)}, "title": TITLE, "words": {"type": "string"}},
            "required": ["workflow", "title", "words"],
            "additionalProperties": False,
        }
        listed = "\n".join(
            f"  - `{k.key}`{' (only looks: builds nothing)' if k.looks else ''}: {' '.join(k.ingest.split()) or '(no description)'}"
            for k in kinds
        )
        jobs = {"type": "array", "items": job, "minItems": 1, "maxItems": len(kinds)}
        schema = {"type": "object", "properties": {"jobs": jobs}, "required": ["jobs"], "additionalProperties": False}
        values = {"$workflows": listed, "$request": text.strip() + aside}
        v = await _ask(harness, settings, "request", values, schema)
        if v and (asked := pieces(v, kinds)):
            return asked
    keys = {k.key for k in kinds}
    for key, fits in (("design", lambda t: DESIGN_RE.search(t)), ("options", asks_for_options), ("question", asks_a_question)):
        if key in keys and fits(text):
            return [Request(key, "")]
    return [Request(fallback or next((k.key for k in kinds if not k.looks), ""), "")]


async def read_reply(harness: Harness, settings: Settings, text: str, found: list[Option], questions: list[str] = ()) -> Reply:
    """What the Architect's reply to some options says: a pick, or a wish for other options (another
    round). A design round's `questions` are what else it asked: the Architect's answers ride along."""
    letters = [o.letter for o in found]
    if settings.harness != "fake" and text.strip():
        listed = "\n".join(f"{o.letter}: {o.title}. {o.description}" for o in found)
        asked = "\n".join(f"{n}. {q}" for n, q in enumerate(questions, start=1)) or "(none)"
        v = await _ask(harness, settings, "pick", {"$options": listed, "$questions": asked, "$reply": text.strip()}, REPLY_SCHEMA)
        if v and v.get("decision") in ("pick", "more"):
            chosen = [str(x).upper() for x in v.get("picked") or []]
            return Reply(v["decision"] == "more", [x for x in dict.fromkeys(chosen) if x in letters])
    return plain_reply(text, letters)


async def read_choice(harness: Harness, settings: Settings, text: str, outputs: list[dict]) -> str:
    """Which of a check-in block's outputs the Architect's reply means (prompts/classify.md): each has a
    name and when to take it. The first if there's no model or the call fails."""
    names = [o["name"] for o in outputs]
    if settings.harness == "fake" or not text.strip():
        return names[0]
    choices = "\n".join(f"- `{o['name']}`: {o.get('about') or o['name']}" for o in outputs)
    schema = {"type": "object", "properties": {"choice": {"enum": names}}, "required": ["choice"], "additionalProperties": False}
    found = await _ask(harness, settings, "classify", {"$choices": choices, "$reply": text}, schema)
    return found["choice"] if found and found.get("choice") in names else names[0]


async def _ask(harness: Harness, settings: Settings, name: str, values: dict[str, str], schema: dict) -> dict | None:
    """One cheap structured call with prompts/<name>.md; None if it didn't work out."""
    prompt = (settings.process_dir / "prompts" / f"{name}.md").read_text()
    for key, value in values.items():
        prompt = prompt.replace(key, value)
    cwd = settings.state_dir / "triage"
    cwd.mkdir(parents=True, exist_ok=True)
    try:
        result = await harness.run(
            cwd=cwd,
            prompt=prompt,
            model=CALL_MODEL,
            max_turns=3,
            log_path=cwd / f"{name}.jsonl.gz",
            env=model_env(DENY),
            schema=schema,
            label=name,
        )
    except Exception:
        log.exception("%s call failed", name)
        return None
    if result.outcome != "verdict" or not isinstance(result.verdict, dict):
        log.warning("%s call: %s %s", name, result.outcome, result.error)
        return None
    return result.verdict


def _short(text: str, limit: int = 200) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"
