# Public gallery

`/projects` on golem's host, and `/` on `projects.<domain>` · `web.projects_page` →
`gallery.page` (gallery.py). It has no frame, no sign-in and its own styles, and is publicly
cached for 60 s.

What it's for: a showcase of every live project, for anyone.

## Today

```
┌──────────────────────────────────────────────────────────┐
│ <org>                                                    │
│ Projects                                                 │
│ Games, apps and experiments, built and shipped by AI…    │
│ [All] [Game] [Other]                (when 2+ groups)     │
│ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐       │
│ │ screenshot   │ │ screenshot   │ │  T           │       │
│ │ Game         │ │ App          │ │ …            │       │
│ │ Tree Cards   │ │ Recipe Scaler│ │              │       │
│ │ tagline…     │ │ …            │ │              │       │
│ │ [Play →]     │ │ [Use →]      │ │              │       │
│ │ Updated 2d   │ │              │ │              │       │
│ └──────────────┘ └──────────────┘ └──────────────┘       │
│ 6 live · made with ☻ Golem                               │
└──────────────────────────────────────────────────────────┘
```

## Target

The gallery itself stays as it is. It's linked only from the Projects page's footer, which
opens it in a new tab, so "no way back" doesn't matter (U5). golem Settings' link goes (U4).

## How you get here

golem Settings → "Public projects page ↗", and the Projects page's footer link. Both are
marked ↗ but open in the same tab, and the gallery has **no way back** into golem.
