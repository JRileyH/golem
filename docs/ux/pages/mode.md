# Mode page

**New** (U41, pending). `/settings/modes/<key>` · section **Settings** · Settings tab **Modes** lit ·
Back link: where you came from, else ‹ Modes (U39, pending) · read-only while modes are files in
golem's repo (`modes.py`).

What it's for: everything one mode is, in one place: the room the coming mode features
(editing, per-job prompt overrides, a mode that doesn't wait on the Architect) will fill.

## Target

```
┌─ Top bar: ‹ Modes                 Claude power ──────────┐
├─ Settings tabs:   General  [Modes]   Tags ───────────────┤
│ ┌ Claude power  [default] ─────────────────────────────┐ │ 1
│ │ How golem has always worked. Claude Code, with Opus  │ │
│ │ wherever judgment counts and Sonnet for the scaffold │ │
│ │ and the docs.                                        │ │
│ │                                     [Make default]   │ │   only when it isn't
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Harness ─────────────────────────────────────────────┐ │ 2
│ │ Claude Code                                          │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Models: Claude power models ─────────────────────────┐ │ 3
│ │ Every step                  opus · high              │ │
│ │ spec                        opus · xhigh             │ │
│ │ scaffold                    sonnet · medium          │ │
│ │ review                      opus · xhigh             │ │
│ │ docs                        sonnet · medium          │ │
│ │ … one row per entry, then stage: plan, build, …      │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Prompts: golem's own ────────────────────────────────┐ │ 4
│ │ golem's own texts, nothing changed.                  │ │
│ │ (another set: ▸ Told to every agent step;            │ │
│ │  ▸ spec: Goal  ▸ build: Checks  … one per change)    │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Workflows ───────────────────────────────────────────┐ │ 5
│ │ golem's own.   (or: Web app → Web app, lean)         │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Used by ─────────────────────────────────────────────┐ │ 6
│ │ Requests that don't ask for a mode run in it.        │ │
│ │ The default for: Tree Cards, Birdsong                │ │
│ └──────────────────────────────────────────────────────┘ │
│ (later: Edit, Delete; not waiting on you, U43)           │
└──────────────────────────────────────────────────────────┘
```

## Elements

1. **Head**: the name, a Default marker, what it's for (`about`), and **Make default** (`default-mode`) when it isn't golem's default.
2. **Harness**: Claude Code or OpenCode.
3. **Models**: its model config by name, then one row per entry: every step (`*`), a step by name, or a stage (`stage:<stage>`), with the model and effort.
4. **Prompts**: its prompt set by name. golem's own set says nothing's changed; another lists what's told to every agent step (`instructions`) and each part it changes, folded.
5. **Workflows**: the workflows it runs in place of golem's, or "golem's own".
6. **Used by**: whether requests run in it by default, and the projects whose default it is (each → its Project settings).

## How you get here

A row on the Modes tab. Mode names elsewhere (a Job row's mode, a trial's arms) could link here
later.
