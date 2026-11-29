# New project

`/new` · section **Projects** (on desktop the Sidebar lights + New project instead) · page above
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

## Target

The page stays as it is, with three fixes:
- Workflow, Mode and Tag sit in the same grid as the Request box's Options (U11's note), so the selects line up.

```
│ ┌ A new project ─────────────────────────────────────┐ │
│ │ Name           [Tree Cards                       ] │ │
│ │ Address        [tree-cards ] its web address…      │ │
│ │ What it's for  [                                 ] │ │
│ │ Workflow       [Web app                        ▾]  │ │
│ │ Mode           [golem's default                ▾]  │ │
│ │ Tag            [None                           ▾]  │ │
│ │                                        [Start it]  │ │
│ └────────────────────────────────────────────────────┘ │
```

## Elements

1. **A new project** → `POST /new`: Name, Address (filled from the name until it's edited), What it's for, Workflow, Mode (hidden with no modes), Tag, **Start it**. Errors show inline (400). Success opens the new job's Job pane with a Toast.
2. **Adopt a repo golem didn't make** (a fold; it opens itself when there are errors) → `POST /new/adopt`: Repo, What it is, Name, Mode, Tag, **Adopt it**.

## How you get here

+ New project (Top bar on a phone, Sidebar on desktop), and the empty states on Now and
Projects.

## Notes

- Text typed into it survives the live refresh, focused or not, and the address still fills from the name after one (U30, U31).
