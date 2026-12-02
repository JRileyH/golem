"""The Insights page (insights.py): time to live, what to fix next, where a change's time goes and how
much each step varies, then the usage. Trials: which mode won follows it (trialspage.across).

Built for one question, "what should golem get better at next?", so it opens with time to live and
the Fix next list, each suggestion with what it would save a change, its lever, the jobs that show
it, and (signed in) a button that files it as a report: for golem's triage to turn into a fix on a
golem dev's box, else to send to golem's maintainers from the Reports page. Below
that, the evidence: an average change's time as one bar, split into its steps, with the slowest
10%'s under it; then each step's time in every change, as dots on a log scale, so a step taking
seconds reads as clearly as one taking an hour, and the dots far out of line link to their jobs.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta
from html import escape

from . import fixnext, insights, projectpage
from .fixnext import LEVERS, Finding
from .insights import Report
from .pages import _hidden, _money
from .store import Report as Filed
from .timeline import MEDIUM, SMALL, JobTime
from .watch import day, span

SHOWN = 5  # suggestions shown before "N more"
LOW, HIGH = 10, 3600  # the log scale's seconds, at least: 10s to an hour
TICKS = ((60, "1m"), (300, "5m"), (1200, "20m"), (3600, "1h"), (4 * 3600, "4h"), (12 * 3600, "12h"))
BAND_NAMES = {"small": f"Small (up to {SMALL} lines)", "medium": f"Medium (up to {MEDIUM})", "large": "Large", "": "Size not known"}


def page(r: Report, days: int | None, signed_in: bool, filed: dict[str, Filed], now: datetime | None = None, dev: bool = True) -> str:
    """The page, above Trials. `filed`: the reports already filed from its suggestions, by key.
    `dev`: a golem dev's box, whose reports go to its triage (GOLEM_DEV)."""
    now = now or datetime.now(UTC)
    head = _windows(r, days)
    if not r.changes and not r.unshipped:
        return f"<section class=insights>{head}<p class=empty>golem hasn't finished a change in this window yet.</p></section>"
    return (
        f"<section class=insights>{head}"
        + headline(r, days, now)
        + fix_next(r.findings, len(r.changes), days, signed_in, filed, dev)
        + anatomy(r.changes)
        + spread(r.changes)
        + usage(r)
        + "</section>"
    )


def _windows(r: Report, days: int | None) -> str:
    links = "".join(
        f"<a href='/insights{f'?days={n}' if n else '?days=all'}'{' class=on' if n == days else ''}>{label}</a>"
        for n, label in ((7, "7 days"), (30, "30 days"), (None, f"Since {day(r.reset)}" if r.reset else "All time"))
    )
    out = f"<nav class=windows aria-label=Window>{links}</nav>"
    if r.reset and r.since == r.reset:
        out += f"<p class=hint>Counting only what golem finished since {day(r.reset)}, when Insights started over.</p>"
    return out


# --- time to live ----------------------------------------------------------------------------


def headline(r: Report, days: int | None, now: datetime) -> str:
    """Time to live: the median change's and the slowest 10%'s, how many, its trend, by size, and
    what isn't counted."""
    c = r.changes
    nums = (
        f"<div class=ttl-nums><div><b>{_s(insights.typical(c))}</b><span>typical change</span></div>"
        f"<div><b>{_s(insights.slowest(c))}</b><span>slowest 10%</span></div>"
        f"<div><b>{len(c)}</b><span>change{'s' if len(c) != 1 else ''}</span></div></div>"
    ) if c else "<p class=empty>None got as far as live, a preview or a pick in this window.</p>"
    points = insights.trend(c, r.since, now, days)
    line = sparkline(points) if sum(1 for _, v, _ in points if v is not None) >= 2 else ""
    delta = ""
    if r.before and c:
        was, is_ = insights.typical(r.before), insights.typical(c)
        word = "quicker" if is_ < was else "slower"
        delta = (f"<p class='delta {'good' if is_ < was else 'bad'}'>{'▼' if is_ < was else '▲'} {_s(abs(is_ - was))} {word} than the "
                 f"{days} days before ({_s(was)} typical, {len(r.before)} change{'s' if len(r.before) != 1 else ''})</p>")  # fmt: skip
    sizes = ""
    if len(by := insights.bands(c)) > 1 or (by and by[0][0]):
        sizes = "<ul class=sizes>" + "".join(
            f"<li><span>{escape(BAND_NAMES[b])}</span><b>{_s(m)}</b><small>{n} change{'s' if n != 1 else ''}</small></li>" for b, n, m in by
        ) + "</ul>"
    aside = []
    if waited := [x for x in c if x.waiting >= 1]:
        aside.append(f"{_s(sum(x.waiting for x in waited))} waiting on you along the way (check-ins, picks and questions), in "
                     f"{len(waited)} of {len(c)} changes")  # fmt: skip
    if r.unshipped:
        n = len(r.unshipped)
        aside.append(f"{n} more {'was' if n == 1 else 'were'} stopped or failed first, after {_s(sum(x.seconds for x in r.unshipped))} of golem's time")
    return (
        "<section class='card ttl'><h2>Time to live</h2>"
        "<p class=sub>How long golem takes over a change: from your request until it's live, its preview is up or it's ready "
        "for your pick, without the time it waits on you.</p>"
        f"{nums}{line}{delta}{sizes}"
        + (f"<p class=hint>Not counted: {escape('; '.join(aside))}.</p>" if aside else "")
        + "</section>"
    )


def sparkline(points: list[tuple[datetime, float | None, int]]) -> str:
    """The median time to live over the window, a dot a stretch with any changes."""
    known = [v for _, v, _ in points if v is not None]
    top = max(known) * 1.1 or 1
    w, h, n = 300, 48, len(points)
    x = lambda i: 4 + (w - 8) * (i / (n - 1) if n > 1 else 0.5)  # noqa: E731
    y = lambda v: h - 4 - (h - 8) * v / top  # noqa: E731
    dots = [(x(i), y(v), a, v, k) for i, (a, v, k) in enumerate(points) if v is not None]
    path = " ".join(f"{'M' if i == 0 else 'L'}{px:.1f},{py:.1f}" for i, (px, py, *_) in enumerate(dots))
    marks = "".join(
        f"<circle cx='{px:.1f}' cy='{py:.1f}' r='3'><title>From {a:%d %b}: {_s(v)} typical, {k} change{'s' if k != 1 else ''}</title></circle>"
        for px, py, a, v, k in dots
    )
    first, last = points[0][0], points[-1][0]
    return (
        f"<figure class=trend><svg viewBox='0 0 {w} {h}' preserveAspectRatio=none role=img aria-label='Typical time to live over time'>"
        f"<path d='{path}'/>{marks}</svg><figcaption><span>{first:%d %b}</span><span>typical time to live</span>"
        f"<span>{last:%d %b}</span></figcaption></figure>"
    )


# --- fix next --------------------------------------------------------------------------------


def fix_next(found: list[Finding], changes: int, days: int | None, signed_in: bool, filed: dict[str, Filed], dev: bool = True) -> str:
    intro = ("<p class=sub>What cost golem time it needn't have, the most first. Each says about how much time to live fixing it "
             "would save a change, at most, and which lever it takes.</p>")  # fmt: skip
    if not found:
        empty = ("Nothing stands out: no check found time worth winning back." if changes >= 3
                 else f"Only {changes} change{'s' if changes != 1 else ''} so far: the checks need a few more to find a pattern.")  # fmt: skip
        return f"<section class='card fixnext'><h2>Fix next</h2>{intro}<p class=empty>{empty}</p></section>"
    items = [suggestion(f, days, signed_in, filed.get(f.key), dev) for f in found]
    more = ""
    if len(items) > SHOWN:
        more = f"<details><summary>{len(items) - SHOWN} more</summary><ol start={SHOWN + 1}>{''.join(items[SHOWN:])}</ol></details>"
    return f"<section class='card fixnext' id=fix-next><h2>Fix next</h2>{intro}<ol>{''.join(items[:SHOWN])}</ol>{more}</section>"


def suggestion(f: Finding, days: int | None, signed_in: bool, filed: Filed | None, dev: bool = True) -> str:
    """One suggestion. Its button files it as a report: for triage on a golem dev's box, else to
    send to golem's maintainers from the Reports page."""
    lever, where = LEVERS[f.lever]
    examples = " ".join(
        f"<a href='{projectpage.href(c.job)}' title='{escape(c.job.slug)}: {escape(c.job.title or c.job.request[:60])}'>#{c.job.id}</a>"
        for c in f.examples
    )
    report = ""
    if filed is not None and filed.state in ("new", "triaged"):
        report = f"<a class=filed href='/reports'>{'Reported for triage' if dev else 'Reported'} (#{filed.id})</a>"
    elif signed_in:
        window = str(days) if days else "all"
        report = (f"<form method=post action=/act class=inline>{_hidden(action='report-insight', value=f'{window}:{f.key}', back=_back(days))}"
                  f"<button>{'Report to triage' if dev else 'Report it'}</button></form>")  # fmt: skip
    return (
        f"<li><div class=fn-head><b>{escape(f.title)}</b><span class=saves>{_saves(f.minutes)}</span></div>"
        + "".join(f"<p>{escape(line)}</p>" for line in f.detail)
        + f"<p class=try><b>Try:</b> {escape(f.fix)}</p>"
        f"<div class=fn-foot><span class=lever title='{escape(where)}'>{escape(lever)}</span>"
        + (f"<span class=examples>{examples}</span>" if examples else "")
        + f"{report}</div></li>"
    )


def _saves(minutes: float) -> str:
    return f"up to ~{_s(minutes * 60)} a change"


def _back(days: int | None) -> str:
    return f"/insights?days={days if days else 'all'}#fix-next"


# --- where a change's time goes --------------------------------------------------------------


def anatomy(changes: list[JobTime]) -> str:
    """An average change's time as one bar, split into what it went on, and the slowest 10%'s on the
    same scale; then a row a segment: its average, and the slowest 10%'s."""
    if not changes:
        return ""
    average = insights.anatomy(changes)
    tail = insights.slow_tail(changes)
    slow = dict(insights.anatomy(tail))
    widest = max(sum(v for _, v in average), sum(slow.values())) or 1
    bar = lambda parts: "".join(  # noqa: E731
        f"<i class='seg {insights.group(k)}' style='width:{100 * v / widest:.2f}%' title='{escape(insights.name(k))}: {_s(v)}'></i>"
        for k, v in parts if v >= 1
    )
    rows = "".join(
        f"<tr><th scope=row><i class='seg {insights.group(k)}'></i>{escape(insights.name(k))}</th><td>{_s(v)}</td><td>{_s(slow.get(k, 0))}</td></tr>"
        for k, v in average if v >= 1 or slow.get(k, 0) >= 1
    )
    label = "slowest change" if len(tail) == 1 else f"slowest {len(tail)}"
    return (
        "<section class='card anatomy'><h2>Where a change's time goes</h2>"
        "<p class=sub>The average change, in the order it meets each part, and the slowest 10% on the same scale.</p>"
        f"<div class=timebar-row><span>Average · {_s(sum(v for _, v in average))}</span><div class=timebar>{bar(average)}</div></div>"
        f"<div class=timebar-row><span>Slowest 10% · {_s(sum(slow.values()))}</span><div class=timebar>{bar(slow.items())}</div></div>"
        f"<table class=parts><thead><tr><th></th><th>average</th><th>{label}</th></tr></thead><tbody>{rows}</tbody></table>"
        "</section>"
    )


# --- how much each step varies ---------------------------------------------------------------


def spread(changes: list[JobTime]) -> str:
    """Each segment's time in every change, a dot each on a log scale, with its median; the dots far
    out of line link to their jobs."""
    rows = insights.spread(changes)
    if len(changes) < 3 or not rows:
        return ""
    bands = [b for b in ("small", "medium", "large") if any(c.band == b for c in changes)]
    top = max(HIGH, max(v for _, values, _ in rows for _, v in values))
    at = lambda v: 100 * (math.log(max(v, LOW)) - math.log(LOW)) / (math.log(top) - math.log(LOW))  # noqa: E731
    ticks = "".join(f"<span style='left:{at(t):.1f}%'>{label}</span>" for t, label in TICKS if t <= top)
    items = []
    for k, values, usual in rows:
        dots = []
        whole, bands_usual = fixnext.baselines(values)
        for c, v in sorted(values, key=lambda x: x[1]):
            tip = f"#{c.job.id} {c.job.title or c.job.slug}{f' ({c.band})' if c.band else ''}: {_s(v)}"
            if (base := fixnext.usual_for(c, whole, bands_usual)) is not None and fixnext.outlying(v, base):
                dots.append(f"<a class='dot out' href='{projectpage.href(c.job)}' style='left:{at(v):.1f}%' title='{escape(tip)}' aria-label='{escape(tip)}'></a>")
            else:
                dots.append(f"<i class='dot {c.band}' style='left:{at(v):.1f}%' title='{escape(tip)}'></i>")
        items.append(
            f"<li><span class=name>{escape(insights.name(k))}</span><div class=strip><i class=median style='left:{at(usual):.1f}%'></i>{''.join(dots)}</div>"
            f"<span class=val>{_s(usual)}</span></li>"
        )
    return (
        "<section class='card spread'><h2>How much each part varies</h2>"
        "<p class=sub>Each dot is one change's time in that part, on a log scale, colored by the change's size; the line is the "
        "median. A ringed dot is far out of line for a change that size: open it for its job.</p>"
        f"<div class=axis aria-hidden=true>{ticks}</div><ul class=strips>{''.join(items)}</ul>"
        + (f"<p class=key>{''.join(f'<span><i class={b}></i>{b}</span>' for b in bands)}</p>" if bands else "")
        + "</section>"
    )


# --- usage -----------------------------------------------------------------------------------


def usage(r: Report) -> str:
    u = insights.usage(r.changes)
    besides = " · ".join(f"{escape(insights.BESIDES.get(k, k))} {_money(v)}" for k, v in sorted(r.besides.items(), key=lambda x: -x[1]) if v >= 0.01)
    if not u.total and not besides:
        return ""
    share = lambda rows: " · ".join(f"{escape(k)} {round(100 * v / u.total)}%" for k, v in rows[:4] if v / (u.total or 1) >= 0.03)  # noqa: E731
    return (
        "<section class='card usage'><h2>Usage</h2>"
        "<p class=sub>Claude usage at API prices: the fair weight for how much of your allowance it took.</p>"
        f"<p><b>{_money(u.total)}</b> on these changes · <b>{_money(u.per_change)}</b> a typical change</p>"
        + (f"<p class=sub>By step: {share(u.stages)}</p>" if u.stages else "")
        + (f"<p class=sub>By model: {share(u.models)}</p>" if u.models else "")
        + (f"<p class=sub>Besides changes, in this window: {besides}</p>" if besides else "")
        + "</section>"
    )


def _s(seconds: float) -> str:
    return span(timedelta(seconds=seconds))
