"""A run at a glance: where its time went and what went wrong, read from its log.

The Architect should be able to tell what a worker is doing, and what's slowing it, without reading its
log: its time in a few buckets (tests, waiting, after its verdict, the rest of its work), what
it's on now, and a short list of things that shouldn't happen (a tool that isn't installed, a
command that hit its time limit, a run that went on after its verdict). Worked out once a run
ends and kept with it (store: runs.glance); a running step's, as its log grows (live.py).

A test run is a Bash command that starts a test runner (`test_run`), not one that merely names
one: a screenshot script importing Playwright, a heredoc writing a test file or `tail` of a test
log aren't. Each is the whole suite or only the tests it picks (a file, `-k`, `::`…), so Insights
can tell a worker running everything over and over from one rerunning what it's working on. Some
whole-suite runs run everything CI does, or every browser test (`everything`): a worker leaves
those to CI (workflows/stages/build.md), and Insights counts them.

Pure: events in (Claude Code's stream-json, as watch.py reads them), a Glance out.
"""

from __future__ import annotations

import json
import re
import shlex
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timedelta

from .watch import _short, _time, blocks, span

# How a glance tells test runs (test_run): 0 for one kept from before, which counted any command
# naming a test tool; 1 told whole-suite runs from targeted ones; 2 counts `everything` runs too.
VERSION = 2
VERDICT_TOOL = "StructuredOutput"
WAITING_TOOLS = {"Monitor", "TaskOutput", "BashOutput", "TaskStop", "KillShell", "KillBash"}
SUITE, SOME = "suite", "some"  # a test run of the whole suite, or of the tests it picks: a call's bucket, like "work"
SLEEP = re.compile(r"^\s*sleep\s+[\d.]+\s*$")
MISSING = re.compile(r"([\w.+-]+): command not found|\bsh: \d+: ([\w.+-]+): not found")  # bash's words, and dash's
TIMED_OUT = re.compile(r"^Command timed out after|did not complete within its \S+ timeout", re.M)  # Claude Code's words, not a test's
PUBLIC_KEYS = ("file_path", "path", "pattern", "skill", "description")  # what anyone may see (live.py)
FULL_KEYS = ("command", "file_path", "path", "pattern", "url", "query", "skill", "description")
AFTER_SHOWN = 30  # seconds after its verdict before it's worth a warning
CALL_CHARS = 90


@dataclass
class Glance:
    tests: float = 0.0  # seconds running tests (bin/test, Playwright, a test runner)
    waiting: float = 0.0  # sleeping, or watching or polling something it left running
    after: float = 0.0  # going on after Claude Code took its verdict
    work: float = 0.0  # everything else: reading, writing, building, thinking
    test_runs: int = 0
    full_test_runs: int = 0  # of them, runs of the whole suite; the rest picked some tests
    full_tests: float = 0.0  # seconds of `tests` running the whole suite
    everything_runs: int = 0  # of the whole-suite runs, those of everything CI runs or every browser test (VERSION 2)
    version: int = 0  # VERSION once read, so one kept from before (0) is known by its counts
    slowest: str = ""  # its longest call, in full (signed in)
    slowest_public: str = ""
    slowest_seconds: float = 0.0
    missing: list[str] = field(default_factory=list)  # commands that weren't installed
    timeouts: int = 0  # commands that hit their time limit
    compacted: int = 0  # times its context was compacted
    limited: int = 0  # usage limit warnings
    out_of_turns: int = 0
    now: str = ""  # while it runs: the call it's on, in full ("" thinking)
    now_public: str = ""
    now_seconds: float = 0.0  # how long it's been on it (or thinking)
    running: bool = False

    def to_json(self) -> str:
        return json.dumps({k: v for k, v in asdict(self).items() if v not in (0, 0.0, "", [], False)})

    @classmethod
    def from_json(cls, text: str | None) -> Glance | None:
        try:
            data = json.loads(text or "")
        except ValueError:
            return None
        if not isinstance(data, dict):
            return None
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})


def merged(glances: list[Glance]) -> Glance | None:
    """A step's runs as one (a run that ran out of turns and its wrapup, say)."""
    if not glances:
        return None
    out = Glance(version=min(g.version for g in glances))
    for g in glances:
        for name in ("tests", "waiting", "after", "work", "test_runs", "full_test_runs", "full_tests", "everything_runs", "timeouts",
                     "compacted", "limited", "out_of_turns"):
            setattr(out, name, getattr(out, name) + getattr(g, name))
        out.missing = sorted(set(out.missing) | set(g.missing))
        if g.slowest_seconds > out.slowest_seconds:
            out.slowest, out.slowest_public, out.slowest_seconds = g.slowest, g.slowest_public, g.slowest_seconds
        if g.running:
            out.now, out.now_public, out.now_seconds, out.running = g.now, g.now_public, g.now_seconds, True
    return out


class Reading:
    """Reads a run's events as they come, and says at any point how it's gone so far."""

    def __init__(self, mask: Callable[[str], str] = lambda text: text):
        self.mask = mask
        self.started: datetime | None = None
        self.last: datetime | None = None  # the latest event
        self.verdict_at: datetime | None = None
        self.ended = False
        self.open: dict[str, tuple[str, str, str, datetime | None]] = {}  # calls under way: id -> (bucket, full, public, since)
        self.spans: list[tuple[float, float, str]] = []  # finished calls: (start, end, bucket), seconds into the run
        self.verdicts: set[str] = set()
        self.slowest: tuple[float, str, str] = (0.0, "", "")
        self.g = Glance(version=VERSION)

    def read(self, event: dict) -> None:
        at = _time(event.get("timestamp"))
        if at:
            self.started = self.started or at
            self.last = at
        content = blocks(event)
        nested = bool(event.get("parent_tool_use_id"))  # a subagent's: its time is in its parent's call
        match event.get("type"):
            case "assistant":
                for b in content:
                    if b.get("type") != "tool_use":
                        continue
                    name, data = str(b.get("name") or ""), b.get("input") if isinstance(b.get("input"), dict) else {}
                    if name == VERDICT_TOOL:
                        self.verdicts.add(str(b.get("id")))
                    elif not nested:
                        bucket = _bucket(name, data)
                        self.g.test_runs += bucket in (SUITE, SOME)
                        self.g.full_test_runs += bucket == SUITE
                        self.g.everything_runs += bucket == SUITE and everything(str(data.get("command") or ""))
                        full, public = self.mask(_call(name, data, FULL_KEYS)), self.mask(_call(name, data, PUBLIC_KEYS))
                        self.open[str(b.get("id"))] = (bucket, full, public, at)
            case "user":
                for b in content:
                    if b.get("type") != "tool_result":
                        continue
                    key, text = str(b.get("tool_use_id")), _text(b.get("content"))
                    if key in self.verdicts and not b.get("is_error") and self.verdict_at is None:
                        self.verdict_at = at
                    self.g.missing = sorted(set(self.g.missing) | {a or b for a, b in MISSING.findall(text)})
                    self.g.timeouts += bool(TIMED_OUT.search(text))
                    if key in self.open:
                        bucket, full, public, since = self.open.pop(key)
                        if since and at:
                            self._span(since, at, bucket, full, public)
            case "system" if event.get("subtype") == "compact_boundary":
                self.g.compacted += 1
            case "rate_limit_event" if isinstance(info := event.get("rate_limit_info"), dict) and info.get("status") not in (None, "allowed"):
                self.g.limited += 1
            case "result":
                self.ended = True
                self.g.out_of_turns += event.get("subtype") == "error_max_turns"

    def _span(self, since: datetime, until: datetime, bucket: str, full: str, public: str) -> None:
        start, end = self._at(since), self._at(until)
        self.spans.append((start, end, bucket))
        if end - start > self.slowest[0]:
            self.slowest = (end - start, full, public)

    def _at(self, at: datetime) -> float:
        return (at - self.started).total_seconds() if self.started else 0.0

    def glance(self, now: datetime | None = None) -> Glance:
        """How it's gone: up to `now` for a run still going, else up to its last event."""
        g = Glance(**{f.name: getattr(self.g, f.name) for f in fields(Glance)})
        g.missing = list(self.g.missing)
        if self.started is None:
            return g
        end_at = now if now and not self.ended else self.last
        end = self._at(end_at) if end_at else 0.0
        spans = list(self.spans)
        for bucket, _, _, since in self.open.values():  # calls still going count up to now
            if since:
                spans.append((self._at(since), end, bucket))
        cut = self._at(self.verdict_at) if self.verdict_at else end

        def within(*kinds: str) -> float:
            return _union([(a, min(b, cut)) for a, b, k in spans if k in kinds and a < cut])

        tests, busy = within(SUITE, SOME), within(SUITE, SOME, "waiting")
        g.tests, g.full_tests, g.waiting = tests, within(SUITE), max(busy - tests, 0.0)
        g.after = max(end - cut, 0.0) if self.verdict_at else 0.0
        g.work = max(cut - busy, 0.0)
        g.slowest_seconds, g.slowest, g.slowest_public = self.slowest
        if now and not self.ended:
            g.running = True
            if self.open:
                _, full, public, since = list(self.open.values())[-1]
                g.now, g.now_public = full, public
                g.now_seconds = (now - since).total_seconds() if since else 0.0
            elif self.last:
                g.now_seconds = (now - self.last).total_seconds()
            if g.now_seconds > g.slowest_seconds and g.now:
                g.slowest_seconds, g.slowest, g.slowest_public = g.now_seconds, g.now, g.now_public
        return g


def of(events: list[dict], mask: Callable[[str], str] = lambda text: text) -> Glance:
    """A finished run's glance, from all its events."""
    reading = Reading(mask)
    for event in events:
        reading.read(event)
    return reading.glance()


# --- in words ----------------------------------------------------------------------------


def times(g: Glance) -> str:
    """Where its time went, the buckets that had any: "tests 3m (2 whole suite, 5 targeted) · after
    its verdict 4m · work 2m"."""
    parts = []
    if g.tests >= 1:
        parts.append(f"tests {_span(g.tests)}" + (f" ({runs(g)})" if g.test_runs > 1 else ""))
    if g.waiting >= 1:
        parts.append(f"waiting {_span(g.waiting)}")
    if g.after >= 1:
        parts.append(f"after its verdict {_span(g.after)}")
    if g.work >= 1:
        parts.append(f"work {_span(g.work)}")
    return " · ".join(parts)


def runs(g: Glance) -> str:
    """Its test runs: "2 whole suite, 5 targeted", "3 whole suite", or "7 runs" for a glance kept
    from before they were told apart."""
    if g.version < VERSION:
        return f"{g.test_runs} run{'s' if g.test_runs != 1 else ''}"
    picked = g.test_runs - g.full_test_runs
    return ", ".join(p for p in (f"{g.full_test_runs} whole suite" if g.full_test_runs else "", f"{picked} targeted" if picked else "") if p)


def warnings(g: Glance) -> list[str]:
    """What went wrong that shouldn't have, most costly first."""
    found = []
    if g.after >= AFTER_SHOWN:
        found.append(f"went on {_span(g.after)} after its verdict")
    if g.out_of_turns:
        found.append("ran out of turns")
    if g.timeouts:
        found.append(f"{g.timeouts} command{'s' if g.timeouts > 1 else ''} hit the time limit")
    if g.missing:
        found.append(f"not installed: {', '.join(g.missing[:6])}")
    if g.limited:
        found.append("hit the usage limit")
    if g.compacted:
        found.append("its context filled and was compacted" + (f" ×{g.compacted}" if g.compacted > 1 else ""))
    return found


def doing(g: Glance, signed_in: bool) -> str:
    """While it runs: "now: npx playwright test for 2m", or "now: thinking for 20s"."""
    if not g.running:
        return ""
    what = (g.now if signed_in else g.now_public) or ("thinking" if not g.now else "a tool")
    return f"now: {what} for {_span(g.now_seconds)}"


def slowest(g: Glance, signed_in: bool) -> str:
    what = g.slowest if signed_in else g.slowest_public
    return f"slowest: {what} ({_span(g.slowest_seconds)})" if what and g.slowest_seconds >= 60 else ""


# --- reading calls ---------------------------------------------------------------------


def _bucket(name: str, data: dict) -> str:
    if name in WAITING_TOOLS:
        return "waiting"
    if name == "Bash":
        command = str(data.get("command") or "")
        if SLEEP.match(command):
            return "waiting"
        return test_run(command) or "work"
    return "work"


# --- what a command runs ---------------------------------------------------------------

# What may come before a test runner in a simple command: VAR=value, shell words, and commands
# that run the rest (timeout 590, /usr/bin/time -f "…", uv run --with X, npx, python -m…).
PREFIX = re.compile(
    r"(?:[A-Za-z_]\w*=(?:\"[^\"]*\"|'[^']*'|\S*)"
    r"|then|do|else|elif|if|while|until|!|\{|nohup|exec|command|env|xvfb-run(?:\s+-\w+)*"
    r"|timeout(?:\s+-\S+(?:\s+\d[\w.]*(?=\s+\d))?)*\s+\d[\w.]*"
    r"|(?:\S*/)?time(?:\s+(?:-[fo]\s+(?:\"[^\"]*\"|'[^']*'|\S+)|--?[\w-]+(?:=\S+)?))*"
    r"|uv\s+run(?:\s+(?:--(?:with|with-requirements|with-editable|python|project|directory|extra|group|package|env-file)\s+\S+|-p\s+\S+|--?[\w-]+(?:=\S+)?))*"
    r"|npx(?:\s+--?[\w-]+)*|bunx|(?:npm|pnpm|yarn|bun)(?:\s+(?:exec|dlx|run|x))?(?:\s+--)?"
    r"|(?:\S*/)?python[\d.]*(?:\s+-(?!m\b)[A-Za-z]+)*\s+-m"
    r")(?=\s|$)\s*"
)
# A test runner, at the start of what's left. Playwright counts only as `playwright test`.
RUNNER = re.compile(
    r"(?:(?:\S*/)?(?:bin/test|pytest|py\.test|vitest|jest)|(?:\S*/)?playwright\s+test|(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?(?:test(?::\S*)?|e2e)"
    r"|npm\s+t|(?:go|cargo|deno)\s+test|node(?:\s+--?[\w-]+(?:=\S+)?)*?\s+--test)(?![\w./-])"
)
SHELL = re.compile(r"(?:\S*/)?(?:ba|z)?sh(?:\s+-\w+)*?\s+-\w*c\w*\s+([\"'])(.*)\1", re.S)  # bash -c "…", read inside
HEREDOC = re.compile(r"(?<!<)<<(?!<)-?[ \t]*([\"']?)([A-Za-z_][\w.-]*)\1")
REDIRECT = re.compile(r"\d*(?:>>?|<|&>)&?\s*(?:\"[^\"]*\"|'[^']*'|[^\s<>]+)")
PICKS = {"-k", "-t", "-g", "--grep", "-run", "--run", "--testNamePattern", "--testPathPattern", "--lf", "--last-failed", "--failed",
         "--only-failed", "--onlyChanged", "--changed", "--findRelatedTests", "--sw", "--stepwise"}  # fmt: skip # options that pick tests
TAKES = {"-c", "--config", "-n", "--numprocesses", "-p", "--rootdir", "--basetemp", "-o", "--override-ini", "--maxfail", "--timeout",
         "--workers", "-j", "-w", "--project", "--retries", "--shard", "--output", "--tb", "--durations", "--cov", "--cov-report",
         "--junitxml", "--maxWorkers", "--max-workers", "--outputFile", "--reporter", "--browser", "-m", "--trace", "--repeat-each",
         "-count", "-timeout", "-parallel", "--import-mode", "--log-level", "--environment", "--pool"}  # fmt: skip # options taking a value
WHOLE = {"", ".", "...", "./...", "test", "tests", "./test", "./tests", "run"}  # arguments that still mean everything (`vitest run`)
BROWSER_DIRS = {"tests/e2e", "tests/behavior", "e2e", "tests/journeys"}  # where a project's browser tests live: all of one is the browser tier
BROWSER_RUNNER = re.compile(r"playwright\s+test|(?<![\w:])e2e$")  # runners that run only browser tests (`npm run e2e`)


def test_run(command: str) -> str:
    """What a Bash command runs of the project's tests: SUITE if it runs the whole suite at least
    once, SOME if it only runs tests it picks, "" if it starts no test runner at all."""
    found = ""
    for part in _parts(command):
        kind = _runs(part)
        if kind == SUITE:
            return SUITE
        found = found or kind
    return found


def everything(command: str) -> bool:
    """Whether a Bash command runs everything CI does (`bin/test` with nothing picked and no
    `--fast`) or every browser test (`playwright test`, `npm run e2e`, or a runner given only the
    browser tests' folders): what a worker leaves to CI."""
    for part in _parts(command):
        for runner, args in _runner(part):
            words, options = _targets(args)
            if options & PICKS:
                continue
            if words and all(w.removeprefix("./").rstrip("/") in BROWSER_DIRS for w in words):
                return True
            if _picks(args):
                continue
            if (runner.endswith("bin/test") and "--fast" not in options) or BROWSER_RUNNER.search(runner):
                return True
    return False


def _runs(part: str) -> str:
    """What a simple command runs: SUITE if any runner it starts runs the whole suite, SOME if
    they only run tests they pick, "" if it starts none."""
    kinds = {SOME if _picks(args) else SUITE for _, args in _runner(part)}
    return SUITE if SUITE in kinds else SOME if SOME in kinds else ""


def _runner(part: str, depth: int = 0) -> list[tuple[str, str]]:
    """The test runners a simple command starts, and their arguments: its prefixes taken off
    until a runner starts it (or `bash -c "…"` does, read inside), or nothing does."""
    while part:
        if m := RUNNER.match(part):
            return [(m.group(0), part[m.end() :])]
        if depth < 2 and (m := SHELL.match(part)):
            return [r for p in _parts(m.group(2)) for r in _runner(p, depth + 1)]
        m = PREFIX.match(part)
        if not m or not m.end():
            return []
        part = part[m.end() :]
    return []


def _targets(args: str) -> tuple[list[str], set[str]]:
    """A runner's arguments: the words that aren't options, and the options' names. Redirections
    and options' values are neither."""
    text = REDIRECT.sub(" ", args)
    try:
        words = shlex.split(text)
    except ValueError:
        words = text.split()
    targets, options, value = [], set(), False  # value: the word before takes this one
    for w in words:
        if value:
            value = False
            continue
        if w.startswith("-") and w != "-":
            name = w.split("=", 1)[0]
            options.add(name)
            value = "=" not in w and name in TAKES
            continue
        targets.append(w)
    return targets, options


def _picks(args: str) -> bool:
    """Whether a runner's arguments pick tests (a file or folder, -k, ::, --lf…) rather than
    running the whole suite."""
    words, options = _targets(args)
    return bool(options & PICKS) or any("::" in w or w.rstrip("/") not in WHOLE for w in words)


def _parts(command: str) -> list[str]:
    """A command's simple commands: split at && || ; | & ( ) and newlines outside quotes, with
    heredoc bodies and comments left out."""
    text = _without_heredocs(command.replace("\\\n", " "))
    out: list[str] = []
    word: list[str] = []
    quote, i = "", 0
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "\\" and quote == '"':
                word.append(text[i : i + 2])
                i += 2
                continue
            quote = "" if ch == quote else quote
            word.append(ch)
        elif ch in "'\"":
            quote = ch
            word.append(ch)
        elif ch == "\\":
            word.append(text[i : i + 2])
            i += 2
            continue
        elif ch == "#" and (not word or word[-1].isspace()):  # a comment, to the end of the line
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
            continue
        elif ch in ";\n()|" or (ch == "&" and text[i - 1 : i] not in (">", "<") and text[i + 1 : i + 2] != ">"):
            out.append("".join(word))
            word = []
            i += 2 if text[i : i + 2] in ("&&", "||") else 1
            continue
        else:
            word.append(ch)
        i += 1
    out.append("".join(word))
    return [p.strip() for p in out if p.strip()]


def _without_heredocs(text: str) -> str:
    """The command without its heredocs' bodies: what `cat > t.py <<'EOF'` writes isn't run."""
    out: list[str] = []
    ends: list[str] = []
    for line in text.split("\n"):
        if ends:
            if line.strip() == ends[0]:
                ends.pop(0)
            continue
        out.append(line)
        ends = [m.group(2) for m in HEREDOC.finditer(line)]
    return "\n".join(out)


def _call(name: str, data: dict, keys: tuple[str, ...]) -> str:
    for key in keys:
        if isinstance(data.get(key), str) and data[key].strip():
            return _short(data[key], CALL_CHARS) if name == "Bash" and key == "command" else _short(f"{name} {data[key]}", CALL_CHARS)
    return name


def _text(content) -> str:
    if isinstance(content, list):
        return "\n".join(str(b.get("text", "")) for b in content if isinstance(b, dict))
    return str(content or "")


def _union(spans: list[tuple[float, float]]) -> float:
    total, reach = 0.0, None
    for a, b in sorted(s for s in spans if s[1] > s[0]):
        if reach is None or a > reach:
            total += b - a
            reach = b
        elif b > reach:
            total += b - reach
            reach = b
    return total


def _span(seconds: float) -> str:
    return span(timedelta(seconds=seconds))
