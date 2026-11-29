# New project

`/new` · section **Projects** (the Sidebar lights up both Projects and + New project) · Back link
‹ Projects · signed in (otherwise it redirects to golem Settings with a Toast) ·
`web.new_page` → `newproject.page` (newproject.py).

What it's for: starting a project golem builds, or adopting a repo golem didn't make.

## Today

```
┌─ Top bar: ‹ Projects          New project ─────────────┐
│ ┌ A new project ─────────────────────────────────────┐ │ 1
│ │ Name it and say what it's for; golem writes…       │ │
│ │ Name     [Tree Cards                             ] │ │
│ │ Address  [tree-cards ] its web address and repo…   │ │
│ │ What it's for [                                  ] │ │
│ │               [                                  ] │ │
│ │ Workflow [Web app ▾]  Mode [golem's default ▾]     │ │
│ │ Tag [None ▾]                                       │ │
│ │                                        [Start it]  │ │
│ └────────────────────────────────────────────────────┘ │
│ ┌ ▸ Adopt a repo golem didn't make ──────────────────┐ │ 2  (fold)
│ │ Repo [mimic]  What it is (optional) […]            │ │
│ │ Name (optional) [From its README]  Mode  Tag       │ │
│ │                                        [Adopt it]  │ │
│ └────────────────────────────────────────────────────┘ │
└────────────────────────────────────────────────────────┘
```

## Elements

1. **A new project** → `POST /new`: Name, Address (filled from the name until it's edited), What it's for, Workflow, Mode (hidden with no modes), Tag, **Start it**. Errors show inline (400). Success opens the new job's Job pane with a Toast.
2. **Adopt a repo golem didn't make** (a fold; it opens itself when there are errors) → `POST /new/adopt`: Repo, What it is, Name, Mode, Tag, **Adopt it**.

## How you get here

+ New project (Top bar on a phone, Sidebar on desktop), and the empty states on Now and
Projects.

## Notes

- If anything changes while the Architect is typing, a field that has lost focus is wiped by the live refresh (seen in the local demo; see findings).
