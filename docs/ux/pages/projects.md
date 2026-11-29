# Projects

`/p` · section **Projects** · no Back link · `web.projects_list` → `now.projects` (now.py).
Main is widened to 78rem.

What it's for: every project at a glance, each opening its Project page.

## Today

```
Desktop                                           Phone: one column
┌───────────────────────┐ ┌───────────────────────┐
│ ▬ Leaf Peeper [Working]│ │ ▬ Birdsong    [Queued]│
│ Guess the tree from…   │ │ Learn birds by…       │
│ [Game] leaf-peeper… ↗  │ │ birds.<domain> ↗      │
│ Leaf Guessing Game     │ │ Streak Counter Change…│
│ Web app, claude-power… │ │ •set up ─ change ─ …  │
│ ✓set up ─ ✓spec ─ ▶mvp │ │                       │
└───────────────────────┘ └───────────────────────┘
 … one Project card each, active first, then by latest update
The public page of live projects ↗                       ← footer link
```

## Target

The page itself stays as it is. The footer link opens the Public gallery in a new tab (U5), and
it's the only link to the gallery in golem (the Settings one goes with U4).

```
 … Project cards …
The public page of live projects ↗          ← opens in a new tab
```

## Elements

1. **Project cards** (see [components.md](../components.md#project-card-projects)): screenshot, colour, name, Badge, summary, tag, site ↗, latest job with its Route strip.
2. **Footer link**: "The public page of live projects ↗" → Public gallery. It's marked ↗ but opens in the same tab.
3. **Empty state**: "No projects yet. Start one with **+ New project**."

## How you get here

The Main nav; ‹ Projects from a Project page and from New project; after deleting a project.

## Notes

- The Sidebar's Project list already lists every project on desktop, so on desktop this page mostly adds screenshots and each project's latest job.
