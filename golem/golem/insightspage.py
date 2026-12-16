"""The Insights page (insights.py): time to live, what to fix next, where a change's time goes and how
much each step varies, then the usage. Trials: which mode won follows it (trialspage.across).

Built for one question, "what should golem get better at next?", so it opens with time to live and
the Fix next list, each suggestion with what it would save a change, its lever, the jobs that show
it, and (signed in) a button that files it as a report: for golem's triage to turn into a fix on a
golem dev's box, else to send to golem's maintainers from the Reports page. Below
that, the evidence: an average change's time as one bar, split into its steps, with the slowest
10%'s under it; then each step's time in every change, as dots on a log scale, so a step taking
seconds reads as clearly as one taking an hour, and the dots far out of line link to their jobs.
Then how the agent steps test: whether workers leave the whole suite to CI, as they're told, and
what that costs in CI failures.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

from . import fixnext, insights, projectpage
from .fixnext import LEVERS, Finding
from .insights import Report
from .pages import _hidden, _money
from .render import Markup, macros
from .store import Report as Filed
from .timeline import MEDIUM, SMALL, JobTime
from .watch import day, span

SHOWN = 5  # suggestions shown before "N more"
LOW, HIGH = 10, 3600  # the log scale's seconds, at least: 10s to an hour
TICKS = ((60, "1m"), (300, "5m"), (1200, "20m"), (3600, "1h"), (4 * 3600, "4h"), (12 * 3600, "12h"))
BAND_NAMES = {"small": f"Small (up to {SMALL} lines)", "medium": f"Medium (up to {MEDIUM})", "large": "Large", "": "Size not known"}

T = macros("insightspage.html")


def page(r: Report, days: int | None, signed_in: bool, filed: dict[str, Filed], now: datetime | None = None, dev: bool = True) -> Markup:
    """The page, above Trials. `filed`: the reports already filed from its suggestions, by key.
    `dev`: a golem dev's box, whose reports go to its triage (GOLEM_DEV)."""
    now = now or datetime.now(UTC)
    head = _windows(r, days)
    if not r.changes and not r.unshipped:
        return T.page(head, None)
    parts = [
        headline(r, days, now),
        fix_next(r.findings, len(r.changes), days, signed_in, filed, dev),
        anatomy(r.changes),
        spread(r.changes),
        tests(r, days),
        usage(r),
    ]
    return T.page(head, parts)


def _windows(r: Report, days: int | None) -> Markup:
    links = [
        (f"/insights?days={n}" if n else "/insights?days=all", n == days, label)
        for n, label in ((7, "7 days"), (30, "30 days"), (None, f"Since {day(r.reset)}" if r.reset else "All time"))
    ]
    return T.windows(links, day(r.reset) if r.reset and r.since == r.reset else "")


# --- time to live ----------------------------------------------------------------------------


def headline(r: Report, days: int | None, now: datetime) -> Markup:
    """Time to live: the median change's and the slowest 10%'s, how many, its trend, by size, and
    what isn't counted."""
    c = r.changes
    nums = {"typical": _s(insights.typical(c)), "slowest": _s(insights.slowest(c)), "n": len(c)} if c else None
    points = insights.trend(c, r.since, now, days)
    line = sparkline(points) if sum(1 for _, v, _ in points if v is not None) >= 2 else ""
    delta = None
    if r.before and c:
        was, is_ = insights.typical(r.before), insights.typical(c)
        delta = {"good": is_ < was, "by": _s(abs(is_ - was)), "word": "quicker" if is_ < was else "slower", "days": days,
                 "was": _s(was), "n": len(r.before)}  # fmt: skip
    sizes = []
    if len(by := insights.bands(c)) > 1 or (by and by[0][0]):
        sizes = [(BAND_NAMES[b], _s(m), n) for b, n, m in by]
    aside = []
    if waited := [x for x in c if x.waiting >= 1]:
        aside.append(f"{_s(sum(x.waiting for x in waited))} waiting on you along the way (check-ins, picks and questions), in "
                     f"{len(waited)} of {len(c)} changes")  # fmt: skip
    if r.unshipped:
        n = len(r.unshipped)
        aside.append(f"{n} more {'was' if n == 1 else 'were'} stopped or failed first, after {_s(sum(x.seconds for x in r.unshipped))} of golem's time")
    return T.headline(nums, line, delta, sizes, "; ".join(aside))


def sparkline(points: list[tuple[datetime, float | None, int]]) -> Markup:
    """The median time to live over the window, a dot a stretch with any changes."""
    known = [v for _, v, _ in points if v is not None]
    top = max(known) * 1.1 or 1
    w, h, n = 300, 48, len(points)
    x = lambda i: 4 + (w - 8) * (i / (n - 1) if n > 1 else 0.5)  # noqa: E731
    y = lambda v: h - 4 - (h - 8) * v / top  # noqa: E731
    dots = [(x(i), y(v), a, v, k) for i, (a, v, k) in enumerate(points) if v is not None]
    path = " ".join(f"{'M' if i == 0 else 'L'}{px:.1f},{py:.1f}" for i, (px, py, *_) in enumerate(dots))
    marks = [{"x": f"{px:.1f}", "y": f"{py:.1f}", "at": f"{a:%d %b}", "took": _s(v), "n": k} for px, py, a, v, k in dots]
    return T.sparkline(w, h, path, marks, f"{points[0][0]:%d %b}", f"{points[-1][0]:%d %b}")


# --- fix next --------------------------------------------------------------------------------


def fix_next(found: list[Finding], changes: int, days: int | None, signed_in: bool, filed: dict[str, Filed], dev: bool = True) -> Markup:
    if not found:
        empty = ("Nothing stands out: no check found time worth winning back." if changes >= 3
                 else f"Only {changes} change{'s' if changes != 1 else ''} so far: the checks need a few more to find a pattern.")  # fmt: skip
        return T.fix_next(empty, [], [], SHOWN + 1)
    items = [suggestion(f, days, signed_in, filed.get(f.key), dev) for f in found]
    return T.fix_next("", items[:SHOWN], items[SHOWN:], SHOWN + 1)


def suggestion(f: Finding, days: int | None, signed_in: bool, filed: Filed | None, dev: bool = True) -> Markup:
    """One suggestion. Its button files it as a report: for triage on a golem dev's box, else to
    send to golem's maintainers from the Reports page."""
    lever, where = LEVERS[f.lever]
    examples = [(projectpage.href(c.job), c.job.slug, c.job.title or c.job.request[:60], c.job.id) for c in f.examples]
    reported = filed.id if filed is not None and filed.state in ("new", "triaged") else None
    hidden = None
    if reported is None and signed_in:
        window = str(days) if days else "all"
        hidden = _hidden(action="report-insight", value=f"{window}:{f.key}", back=_back(days))
    return T.suggestion(f.title, _saves(f.minutes), f.detail, f.fix, lever, where, examples, reported, hidden, dev)


def _saves(minutes: float) -> str:
    return f"up to ~{_s(minutes * 60)} a change"


def _back(days: int | None) -> str:
    return f"/insights?days={days if days else 'all'}#fix-next"


# --- where a change's time goes --------------------------------------------------------------


def anatomy(changes: list[JobTime]) -> Markup | str:
    """An average change's time as one bar, split into what it went on, and the slowest 10%'s on the
    same scale; then a row a segment: its average, and the slowest 10%'s."""
    if not changes:
        return ""
    average = insights.anatomy(changes)
    tail = insights.slow_tail(changes)
    slow = dict(insights.anatomy(tail))
    widest = max(sum(v for _, v in average), sum(slow.values())) or 1
    bar = lambda parts: [(insights.group(k), f"{100 * v / widest:.2f}", insights.name(k), _s(v)) for k, v in parts if v >= 1]  # noqa: E731
    rows = [
        (insights.group(k), insights.name(k), _s(v), _s(slow.get(k, 0)))
        for k, v in average if v >= 1 or slow.get(k, 0) >= 1
    ]
    label = "slowest change" if len(tail) == 1 else f"slowest {len(tail)}"
    return T.anatomy(_s(sum(v for _, v in average)), bar(average), _s(sum(slow.values())), bar(slow.items()), rows, label)


# --- how much each step varies ---------------------------------------------------------------


def spread(changes: list[JobTime]) -> Markup | str:
    """Each segment's time in every change, a dot each on a log scale, with its median; the dots far
    out of line link to their jobs."""
    rows = insights.spread(changes)
    if len(changes) < 3 or not rows:
        return ""
    bands = [b for b in ("small", "medium", "large") if any(c.band == b for c in changes)]
    top = max(HIGH, max(v for _, values, _ in rows for _, v in values))
    at = lambda v: f"{100 * (math.log(max(v, LOW)) - math.log(LOW)) / (math.log(top) - math.log(LOW)):.1f}"  # noqa: E731
    ticks = [(at(t), label) for t, label in TICKS if t <= top]
    strips = []
    for k, values, usual in rows:
        dots = []
        whole, bands_usual = fixnext.baselines(values)
        for c, v in sorted(values, key=lambda x: x[1]):
            tip = f"#{c.job.id} {c.job.title or c.job.slug}{f' ({c.band})' if c.band else ''}: {_s(v)}"
            out = (base := fixnext.usual_for(c, whole, bands_usual)) is not None and fixnext.outlying(v, base)
            dots.append({"href": projectpage.href(c.job) if out else None, "band": c.band, "left": at(v), "tip": tip})
        strips.append({"name": insights.name(k), "median": at(usual), "dots": dots, "usual": _s(usual)})
    return T.spread(ticks, strips, bands)


# --- tests in agent steps ----------------------------------------------------------------------


def tests(r: Report, days: int | None) -> Markup | str:
    """Each stage's testing in its agent steps, beside the window before's: its time on tests, runs of
    everything CI runs (to be none), targeted runs, memory kills and timeouts; then how often CI failed."""
    rows = insights.tests(r.changes)
    if not rows:
        return ""
    before = {b.stage: b for b in insights.tests(r.before)}
    cells = []
    for row in rows:
        was = before.get(row.stage)
        pair = lambda f: (f(row), f(was) if was else None)  # noqa: E731
        cells.append((row.stage, row.steps, [
            pair(lambda x: _pct(x.share)),
            pair(lambda x: _per(x.everything)),
            pair(lambda x: _per(x.targeted)),
            pair(lambda x: str(x.oom)),
            pair(lambda x: str(x.timeouts)),
        ]))  # fmt: skip
    ci = f"CI failed, then a fix: {insights.ci_failed(r.changes)} of {len(r.changes)} changes"
    if r.before:
        ci += f" (the {days} days before: {insights.ci_failed(r.before)} of {len(r.before)})"
    kills_from = day(r.errors_since) if r.errors_since and r.errors_since > (r.since or "") else ""
    return T.tests(cells, ci, kills_from, any(row.everything is None for row in rows))


def _pct(share: float | None) -> str:
    return "—" if share is None else f"{round(100 * share)}%"


def _per(n: float | None) -> str:
    return "—" if n is None else f"{n:.1f}".removesuffix(".0")


# --- usage -----------------------------------------------------------------------------------


def usage(r: Report) -> Markup | str:
    u = insights.usage(r.changes)
    besides = " · ".join(f"{insights.BESIDES.get(k, k)} {_money(v)}" for k, v in sorted(r.besides.items(), key=lambda x: -x[1]) if v >= 0.01)
    if not u.total and not besides:
        return ""
    share = lambda rows: " · ".join(f"{k} {round(100 * v / u.total)}%" for k, v in rows[:4] if v / (u.total or 1) >= 0.03)  # noqa: E731
    kits = " · ".join(f"{k} {_money(v)} ({n})" for k, v, n in u.kits) if len(u.kits) > 1 else None  # one kit says nothing more
    return T.usage(_money(u.total), _money(u.per_change), share(u.stages) if u.stages else None,
                   share(u.models) if u.models else None, besides, kits)  # fmt: skip


def _s(seconds: float) -> str:
    return span(timedelta(seconds=seconds))
