"""`golem`: what a worker can ask of golem from its shell, a subcommand each.

    golem report KIND IMPACT "what happened, in the past tense" [--detail TEXT | --detail -]
    golem deploy status | logs [service] [tail]
    golem memory show NAME | for PATH | search WORDS… | flag NAME "why"
    golem tests PATH…   (the tests to run for the files you changed)
    golem kit [list | choose KEY --why "…" | docs [TOPIC] | add GENERATOR ARGS… | changes --since V | selftest KEY]
    golem inbox   (Claude Code's hook runs it after each tool call: the Architect's notes sent mid-step)

Each subcommand is a `Command` in COMMANDS: its name, a line of help, its arguments and what
it does. Nothing a command does needs golem's web app or database: `report`, `memory` and `kit
choose` write to files golem reads after the run. Shaped so each could become an MCP tool.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from . import deploy_cli, generators, inbox, kits, kitselftest, memory, reports, testsfor
from .config import _platform


@dataclass(frozen=True)
class Command:
    name: str
    help: str
    configure: Callable[[argparse.ArgumentParser], None]
    run: Callable[[argparse.Namespace, Mapping[str, str]], int]


# --- golem report ---------------------------------------------------------------

REPORT_ABOUT = """\
Tell whoever improves golem about something golem itself did that got in your way: its
instructions, tools, environment or flow, not the project you're building. Report it when it
blocked you, cost you real time or turns, or golem told you something wrong. Ordinary hard work
isn't a report, and at most two are kept from a step."""


def configure_report(parser: argparse.ArgumentParser) -> None:
    parser.description = REPORT_ABOUT
    parser.epilog = "kinds:\n" + "\n".join(f"  {k:<13} {h}" for k, h in reports.KIND_HELP.items())
    parser.add_argument("kind", choices=reports.KINDS)
    parser.add_argument(
        "impact", choices=reports.IMPACTS, help="blocked: you couldn't go on without a workaround; costly: it cost real time or turns; minor"
    )
    parser.add_argument("summary", help=f"one line, at most {reports.SUMMARY_CHARS} characters: what happened to you, in the past tense, "
                        "as it'd follow \"Worker on job 87:\" (\"couldn't test in a browser: chromium is missing\")")
    parser.add_argument(
        "--detail", default="", help="what happened, what it cost you, what would have helped (- reads it from stdin)"
    )


def run_report(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    path, run = env.get("GOLEM_REPORTS", ""), env.get("GOLEM_RUN", "")
    if not path or not run:
        print("golem report only works inside one of golem's agent steps (GOLEM_REPORTS and GOLEM_RUN aren't set).", file=sys.stderr)
        return 1
    summary = args.summary.strip()
    if "\n" in summary or len(summary) > reports.SUMMARY_CHARS:
        print(f"The summary is one line of at most {reports.SUMMARY_CHARS} characters: put the rest in --detail.", file=sys.stderr)
        return 2
    detail = sys.stdin.read() if args.detail == "-" else args.detail
    try:
        made = reports.make(args.kind, args.impact, summary, detail)
    except reports.Invalid as e:
        print(f"golem report: {e}", file=sys.stderr)
        return 2
    if filed(path, run) >= reports.MAX_PER_RUN:
        print(
            f"You've filed {reports.MAX_PER_RUN} reports in this step, as many as golem keeps: "
            "report only what cost you most.",
            file=sys.stderr,
        )
        return 1
    with open(path, "a") as out:  # one write, so reports never interleave
        out.write(json.dumps({**made, "run": run}) + "\n")
    cut = f" Its detail was cut to {reports.DETAIL_CHARS} characters." if len(detail.strip()) > reports.DETAIL_CHARS else ""
    print(f"Filed. golem reads it in once this step ends.{cut}")
    return 0


def filed(path: str, run: str) -> int:
    """The reports already filed in this run."""
    try:
        with open(path) as f:
            return sum(1 for line in f if _run_of(line) == run)
    except FileNotFoundError:
        return 0


def _run_of(line: str) -> str:
    try:
        return str(json.loads(line).get("run", ""))
    except (ValueError, AttributeError):
        return ""


# --- golem deploy ---------------------------------------------------------------


def configure_deploy(parser: argparse.ArgumentParser) -> None:
    parser.description = deploy_cli.__doc__.replace("golem-deploy", "golem deploy")
    parser.add_argument("what", nargs=argparse.REMAINDER, help="status | logs [service] [tail]")


def run_deploy(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    return deploy_cli.main(args.what)


# --- golem memory ---------------------------------------------------------------

MEMORY_ABOUT = """\
What golem remembers about working here (skills/memory.md): this project's memories, in its
docs/memory/, and golem's from every project. Your prompt lists those every step should know;
the rest are each about one part of the code. Read one before you do what it's about."""
MAX_FLAGS = 5  # per run: a memory wrong enough to flag is worth saying why


def configure_memory(parser: argparse.ArgumentParser) -> None:
    parser.description = MEMORY_ABOUT
    sub = parser.add_subparsers(dest="do", metavar="WHAT", required=True)
    sub.add_parser("show", help="a memory in full").add_argument("name")
    sub.add_parser("for", help="the memories about files or folders, in full: name all you're about to change, and read them first").add_argument(
        "paths", nargs="+", metavar="path"
    )
    sub.add_parser("search", help="memories (and retired ones) by every word: look before you write one").add_argument("words", nargs="+")
    flag = sub.add_parser("flag", help="say a memory was wrong or misled you: golem's upkeep weighs it")
    flag.add_argument("name")
    flag.add_argument("why", help="what's wrong with it, in a sentence or two")


def _memories(env: Mapping[str, str]) -> tuple[dict[str, str], list[memory.Entry]]:
    """Each tier's memory folder, and every memory in them, this project's first."""
    folders = {"project": env.get("GOLEM_MEMORY_PROJECT", ""), "golem": env.get("GOLEM_MEMORY_GOLEM", "")}
    tiers = {tier: memory.load(Path(f), tier) if f else [] for tier, f in folders.items()}
    return folders, [e for tier in memory.TIERS for e in tiers[tier]]


def run_memory(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    folders, every = _memories(env)
    retired = _retired(env.get("GOLEM_MEMORY_RETIRED", ""))
    if args.do == "show":
        found = memory.find(every, args.name)
        if found is None:
            gone = next(((t, r[args.name]) for t, r in retired.items() if args.name in r), None)
            if gone:
                print(f"{args.name} was retired on {gone[1].get('retired_at', '')[:10]}: {gone[1].get('why', '')}\n"
                      f"It said: {gone[1].get('summary', '')}")  # fmt: skip
                return 0
            print(f"No memory called {args.name}. `golem memory search <words>` finds one by what it says.", file=sys.stderr)
            return 1
        _log(env, [{"do": "show", "tier": found.tier, "name": found.name}])
        print(memory.render(found), end="")
        return 0
    if args.do == "for":  # every file a worker is about to change, in one call: each call costs it a turn
        paths = list(dict.fromkeys(_in_repo(p, folders["project"]) for p in args.paths))
        about = {e.name: [p for p in paths if memory.about(e, p)] for e in every}
        found = [e for e in every if about[e.name]]
        bare = [p for p in paths if not any(p in about[e.name] for e in found)]
        if found:
            _log(env, [{"do": "for", "tier": e.tier, "name": e.name, "path": " ".join(about[e.name])} for e in found])
            print(f"{len(found)} {'memory is' if len(found) == 1 else 'memories are'} about {', '.join(p for p in paths if p not in bare)}:\n")
            print("\n---\n\n".join(memory.render(e) for e in found), end="")
        if bare:
            print(("\n" if found else "") + f"No memory is about {', '.join(bare)}.")
        return 0
    if args.do == "search":
        words = " ".join(args.words)
        found = memory.search(every, words)
        lines = [f"{e.tier}/{e.name} ({e.kind}, {e.scope}): {e.gist}" for e in found]
        lines += [f"retired {tier}/{name}: {r.get('summary', '')} (retired because: {r.get('why', '')})"
                  for tier, rs in retired.items() for name, r in rs.items()
                  if all(w in f"{name} {r.get('summary', '')} {r.get('why', '')}".lower() for w in words.lower().split())]  # fmt: skip
        print("\n".join(lines) if lines else f"No memory says {words!r}.")
        return 0
    found = memory.find(every, args.name)  # flag
    if found is None:
        print(f"No memory called {args.name} to flag.", file=sys.stderr)
        return 1
    if not env.get("GOLEM_MEMORY_LOG") or not env.get("GOLEM_RUN"):
        print("golem memory flag only works inside one of golem's agent steps (GOLEM_MEMORY_LOG and GOLEM_RUN aren't set).", file=sys.stderr)
        return 1
    why = " ".join(args.why.split())
    if not why:
        print("Say why it's wrong.", file=sys.stderr)
        return 2
    if _flags(env) >= MAX_FLAGS:
        print(f"You've flagged {MAX_FLAGS} memories in this step, as many as golem keeps.", file=sys.stderr)
        return 1
    _log(env, [{"do": "flag", "tier": found.tier, "name": found.name, "why": why[:2000]}])
    print("Flagged: golem's upkeep weighs it. If you're sure it's wrong and how, fix the memory too.")
    return 0


# --- golem tests ---------------------------------------------------------------

TESTS_ABOUT = """\
The tests to run for the files you changed: the ones a memory says check them, the ones named
after them, the ones importing them, and the browser journeys that mention them (a guess). Name
every file you changed in one call. It runs nothing: run what it lists, and leave the whole
suite to CI, which runs it once golem pushes."""


def configure_tests(parser: argparse.ArgumentParser) -> None:
    parser.description = TESTS_ABOUT
    parser.add_argument("paths", nargs="+", metavar="path", help="the files you changed")


def run_tests(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    folders, every = _memories(env)
    root = Path(folders["project"]).parent.parent if folders["project"] else testsfor.repo_root(Path.cwd())
    paths = list(dict.fromkeys(_in_repo(p, str(root / "docs" / "memory")) for p in args.paths))
    found = testsfor.find(root, paths, every)
    print(testsfor.render(paths, found, on_kit=(root / ".golem" / "kit.json").is_file()), end="")
    return 0


def _in_repo(path: str, project: str) -> str:
    """A path as the memories name theirs: relative to the repo (the folder holding docs/memory/)."""
    if not project:
        return path
    root, at = Path(project).parent.parent, Path(path)
    full = at if at.is_absolute() else Path.cwd() / at
    try:
        return os.path.normpath(full.relative_to(root)).replace(os.sep, "/")
    except ValueError:
        return path


def _retired(path: str) -> dict[str, dict[str, dict]]:
    try:
        found = json.loads(Path(path).read_text()) if path else {}
    except (OSError, ValueError):
        return {}
    return {t: r for t, r in found.items() if isinstance(r, dict)} if isinstance(found, dict) else {}


def _log(env: Mapping[str, str], lines: list[dict]) -> None:
    """What the run asked of golem's memory, for golem to read once the step ends. Nothing in a
    shell that isn't one of golem's steps."""
    path, run = env.get("GOLEM_MEMORY_LOG", ""), env.get("GOLEM_RUN", "")
    if not path or not run:
        return
    with open(path, "a") as out:  # one write, so lines never interleave
        out.write("".join(json.dumps({**line, "run": run}) + "\n" for line in lines))


def _flags(env: Mapping[str, str]) -> int:
    try:
        with open(env["GOLEM_MEMORY_LOG"]) as f:
            return sum(1 for line in f if _run_of(line) == env["GOLEM_RUN"] and '"do": "flag"' in line)
    except FileNotFoundError:
        return 0


# --- golem kit ------------------------------------------------------------------

KIT_ABOUT = """\
The kit this project is built on (golem's kits/): how its code is laid out, the exact versions it
pins and their APIs as they are. With no subcommand, the kit's map and rules, as every step is told
them. A new project on Auto chooses its kit in its plan step, once."""


def configure_kit(parser: argparse.ArgumentParser) -> None:
    parser.description = KIT_ABOUT
    sub = parser.add_subparsers(dest="do", metavar="WHAT")
    sub.add_parser("list", help="golem's kits, and what each is for")
    choose = sub.add_parser("choose", help="choose a new project's kit (its plan step, on Auto): golem lays its starter down next")
    choose.add_argument("key")
    choose.add_argument("--why", required=True, help="one line: why this kit fits what the Architect asked for")
    docs = sub.add_parser("docs", help="the kit's docs: the list, or one in full (`stack` is its versions and their APIs)")
    docs.add_argument("topic", nargs="?", default="")
    docs.add_argument("--kit", default="", help="another kit's docs: to read one before choosing it")
    changes = sub.add_parser("changes", help="the kit's changelog after a version, oldest first: what an upgrade follows")
    changes.add_argument("--since", required=True, help="the version the project was on (main's .golem/kit.json)")
    test = sub.add_parser("selftest", help="prove a kit: its starter and every generator, through golem's lint and bin/test (needs Node)")
    test.add_argument("key")
    test.add_argument("--into", default="", help="an empty folder to build it in (a new temporary one otherwise)")
    test.add_argument("--no-test", action="store_true", help="stop after golem's lint: don't run bin/test")
    add = sub.add_parser("add", help="write one of the kit's generators' files: `golem kit add form scores.new` (`golem kit` lists them)")
    add.add_argument("generator")
    add.add_argument("values", nargs=argparse.REMAINDER, help="its arguments, in order, then any --flag")


def project_root(start: Path) -> Path | None:
    """The checkout a worker is in: the nearest folder up with the kit's `.golem/kit.json`."""
    return next((d for d in (start, *start.parents) if (d / ".golem" / "kit.json").is_file()), None)


def run_add(kit: kits.Kit, args: argparse.Namespace) -> int:
    gen = kit.generators.get(args.generator)
    if gen is None:
        print(f"The {kit.key} kit has no generator {args.generator}. Its generators: {', '.join(kit.generators) or 'none'}.", file=sys.stderr)
        return 2
    root = project_root(Path.cwd())
    if root is None:
        print("Run it in the project's checkout: no .golem/kit.json here or above.", file=sys.stderr)
        return 1
    try:
        given = gen.parse(list(args.values))
        written = generators.write(root, gen.plan(given))
    except generators.GeneratorError as e:
        print(str(e), file=sys.stderr)
        return 2
    print("Wrote:\n" + "\n".join(f"  {p}" for p in written))
    if text := gen.next_for(given):
        print(f"\nNext: {text}")
    if gen.recipe:
        print(f"Read first: golem kit docs {gen.recipe}")
    return 0


def run_docs(found: dict[str, kits.Kit], key: str, topic: str) -> int:
    if not key:
        print("This project has no kit yet: name one (`golem kit docs stack --kit rr-app`; `golem kit list` lists them).", file=sys.stderr)
        return 1
    kit = found.get(key)
    if kit is None:
        print(f"golem has no kit called {key}. Its kits: {', '.join(found)}.", file=sys.stderr)
        return 2
    if not topic:
        print("\n".join(f"golem kit docs {t}" for t in kit.docs()) or f"The {kit.key} kit has no docs.")
        return 0
    text = kit.doc(topic)
    if text is None:
        print(f"The {kit.key} kit has no doc {topic}. Its docs: {', '.join(kit.docs()) or 'none'}.", file=sys.stderr)
        return 1
    print(text, end="")
    return 0


def run_kit(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    if env.get("GOLEM_KITS"):
        own, *installed = [Path(f) for f in env["GOLEM_KITS"].split(os.pathsep) if f]
        kits.use(own)
        kits.installed_in(installed[0] if installed else None)
    try:
        found = kits.load()
    except kits.KitError as e:
        print(f"golem's kits can't be read: {e}", file=sys.stderr)
        return 1
    key = env.get("GOLEM_KIT", "")
    if args.do == "list":
        for kit in found.values():
            print(f"{kit.key}: {kit.name} ({kit.version})\n  {kit.about}\n  For: {kit.for_}\n")
        return 0
    if args.do == "choose":
        switching = bool(env.get("GOLEM_KIT_SWITCH"))  # a switch-kits job chooses the kit it moves to
        if key and not switching:
            print(f"This project is already on {key}: a project's kit is chosen once, and changes only by a switch-kits job.", file=sys.stderr)
            return 1
        if args.key not in found:
            print(f"golem has no kit called {args.key}. Its kits: {', '.join(found)}.", file=sys.stderr)
            return 2
        if switching and (args.key == key or found[args.key].starter is None):
            said = "it's on that one already" if args.key == key else f"{args.key} has no starter to rebuild it on"
            print(f"A switch moves a project to another kit with a starter: {said}.", file=sys.stderr)
            return 2
        why = " ".join(args.why.split())
        if not env.get("GOLEM_KIT_CHOICE"):
            print("golem kit choose only works inside one of golem's agent steps (GOLEM_KIT_CHOICE isn't set).", file=sys.stderr)
            return 1
        if not why:
            print("Say why this kit fits, in a line (--why).", file=sys.stderr)
            return 2
        kits.write_choice(Path(env["GOLEM_KIT_CHOICE"]), args.key, why[:300])
        chosen = found[args.key]
        then = "choose its stack: `golem kit docs stack --kit none`." if chosen.key == kits.NONE else f"golem lays the {chosen.name} starter down after this step."
        if switching:
            then = f"golem lays the {chosen.name} starter down in place of the old code once the Architect says go."
        print(f"Chosen: {chosen.key}. {then} Choosing again before then replaces it.")
        return 0
    if args.do == "selftest":
        if args.key not in found:
            print(f"golem has no kit called {args.key}. Its kits: {', '.join(found)}.", file=sys.stderr)
            return 2
        root = Path(args.into) if args.into else Path(tempfile.mkdtemp(prefix=f"kit-{args.key}-"))
        problems = kitselftest.run(found[args.key], root, _platform(), test=not args.no_test)
        for p in problems:
            print(f"✗ {p}", file=sys.stderr)
        print(f"{'✗' if problems else '✓'} {found[args.key].label}: " + (f"{len(problems)} problem(s)" if problems else "proven") + f" (in {root})")
        return 1 if problems else 0
    if args.do == "docs":
        return run_docs(found, args.kit or key, args.topic)
    if not key:
        print("This project has no kit yet: a new project's plan step chooses one (`golem kit list`, then `golem kit choose`).")
        return 0
    kit = found.get(key)
    if kit is None:
        print(f"This project is on {key}, a kit this golem doesn't have.", file=sys.stderr)
        return 1
    if args.do == "add":
        return run_add(kit, args)
    if args.do == "changes":
        if not kits.VERSION_RE.match(args.since):
            print(f"{args.since} isn't a version (major.minor.patch).", file=sys.stderr)
            return 2
        print(kits.changes_since(kit, args.since) or f"Nothing in {kit.key}'s changelog after {args.since}: golem has {kit.version}.")
        return 0
    if kit.key == kits.NONE:
        print("This project is kit-less: build it as its AGENTS.md says it's built, with the shape every golem project has "
              "(skills/new-repo.md). `golem kit docs stack` says how a kit-less project picks its stack.")
        return 0
    pinned = env.get("GOLEM_KIT_VERSION", "")
    note = f" (this project's starter was {pinned})" if pinned and pinned != kit.version else ""
    print(f"{kit.name} ({kit.label}){note}\n\n{kit.instructions or kit.about}\n")
    if kit.generators:
        print("Generators (each writes new files, with their tests, and never overwrites):\n")
        for gen in kit.generators.values():
            print(f"  {gen.usage()}\n    {gen.about}\n    When: {gen.when}")
            for a in gen.args:
                print(f"    {a.usage()}: {a.about}")
        print()
    if kit.docs():
        print("Docs: " + ", ".join(f"`golem kit docs {t}`" for t in kit.docs()))
    return 0


# --- golem inbox ---------------------------------------------------------------


def configure_inbox(parser: argparse.ArgumentParser) -> None:
    parser.description = (
        "Claude Code runs this after each of your tool calls: it hands you any note the Architect sent "
        "while you work on this step. You never need to run it yourself."
    )


def run_inbox(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    folder = env.get("GOLEM_INBOX", "")
    notes = inbox.take(Path(folder)) if folder else []
    if notes:
        print(inbox.hook_output(notes))
    return 0  # nothing to hear is no error: the hook runs after every tool call


COMMANDS = (
    Command("report", "report something golem did that got in your way", configure_report, run_report),
    Command("deploy", "your project's deployment: what's live, and its logs", configure_deploy, run_deploy),
    Command("memory", "what golem remembers about working here: show, for a file, search, flag", configure_memory, run_memory),
    Command("tests", "the tests to run for the files you changed: name them all in one call", configure_tests, run_tests),
    Command("kit", "the kit this project is built on: its map, its docs; on a new project, choose it", configure_kit, run_kit),
    Command("inbox", "(run for you after each tool call) the Architect's notes sent while you work", configure_inbox, run_inbox),
)


def main(argv: list[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="golem", description="What a worker can ask of golem.")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)
    for command in COMMANDS:
        sub.add_parser(command.name, help=command.help, formatter_class=argparse.RawDescriptionHelpFormatter).set_defaults(
            run=command.run
        )
        command.configure(sub.choices[command.name])
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:  # a bad argument, or --help: argparse has said why
        return e.code if isinstance(e.code, int) else 2
    return args.run(args, os.environ if env is None else env)


if __name__ == "__main__":
    sys.exit(main())
