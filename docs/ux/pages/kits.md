# Kits (golem Settings → Kits, and a Kit page)

`/settings/kits` · section **Settings** · Settings tab **Kits** · no Back link ·
`web.kits_page` → `kitspage.tab`. `/settings/kits/<key>` · page above ‹ Kits ·
`web.kit_page` → `kitspage.page`. Read by anyone; installing and removing need sign-in.

What it's for: the kits a new project can be built on (docs/kits/), golem's own and the
ones the Architect installed, and installing one. A kit is a list the Architect manages,
so it's a Settings tab, and one kit is more than a row's worth, so it has a page (rule 8,
like Modes). A project's own kit, its version and moving it are on its Project settings.

## Today

```
┌─ Top bar:                         Kits ──────────────────┐
├─ General  Modes  [Kits]  Tags ───────────────────────────┤
│ ┌ Kits ────────────────────────────────────────────────┐ │ 1
│ │ What a new project can be built on: …                │ │
│ │ React Router app  golem's                            │ │
│ │   rr-app 0.1.0 · A web app with pages, forms … · 3 p…│ │
│ │ None  golem's                                        │ │
│ └──────────────────────────────────────────────────────┘ │
│ ┌ Install a kit ───────────────────────────────────────┐ │ 2
│ │ [https://github.com/you/your-kit] [v1.0.0] [Install] │ │
│ └──────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────┘

┌─ Top bar: ‹ Kits             React Router app ───────────┐
│ ┌ React Router app                       rr-app 0.1.0 ┐  │ 3
│ │ About · For · where it came from · [Remove]          │ │
│ ├ Projects on it ──────────────────────────────────────┤ │ 4
│ ├ Versions it pins ────────────────────────────────────┤ │ 5
│ ├ Generators ──────────────────────────────────────────┤ │ 6
│ └ Changelog ───────────────────────────────────────────┘ │ 7
└──────────────────────────────────────────────────────────┘
```

## Elements

| # | Element | What | Action |
| --- | --- | --- | --- |
| 1 | **Kits** | Each kit: its name (to its page), golem's or installed, key, version, what it's for, how many projects are on it. A kit that can't be read says why above it | — |
| 2 | **Install a kit** (signed in) | A git repo's https address and a tag: golem clones it at the tag, checks it as it checks its own kits, and keeps a copy pinned to the commit (`kits.install`). The same key again replaces it: its new version | `kit-install` |
| 3 | **Head** | About, For, and where it came from (golem's own, or repo, tag and commit); Remove, for an installed kit no project is on | `kit-remove` |
| 4 | **Projects on it** | Each, to its Project settings | — |
| 5 | **Versions it pins** | Each package and its exact version | — |
| 6 | **Generators** | Each, and what it makes | — |
| 7 | **Changelog** | This version's section, and the whole changelog in a Fold | — |

## How you get here

The Settings tabs; a kit's name on the Kits tab. Built 2026-12-12 (K7 in docs/kits/).
