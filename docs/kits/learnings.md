# Kits: what we've learned

A dated entry for each thing a kit's making or a bench run taught us: what we saw, what
we changed, and which kit version it went into. Newest first. The plan is
`README.md`, next to this file; when an entry changes the plan, change the plan too.

```
## 2026-12-12: <what we learned, in a line>

Saw: …
Changed: … (kit@version, or the plan's section)
```

## 2026-12-12: TypeScript 7 rules out typescript-eslint, for now

Saw: TypeScript 7.0 (the native compiler) is `latest` on npm (7.0.2). typescript-eslint
8.75 allows TypeScript below 6.1 only and crashes parsing with 7: it needs the old
compiler's JavaScript API, which 7 doesn't have. Oxlint's type-aware rules
(oxlint-tsgolint 7.x) run on 7's own checker and are stable.
Changed: `rr-app` lints with Oxlint; comments switching rules off became a kit rule,
not linter config.

## 2026-12-12: Drizzle 1.0 fixes migration conflicts, but it's an RC

Saw: Drizzle 1.0 (rc.6) keeps each migration in its own timestamped folder with no
journal, applies any migration a database hasn't had whatever its order, and
`drizzle-kit check` finds migrations on two branches that clash. It also has the
`node:sqlite` driver. Stable 0.45 has a journal file every migration edits, and no
`node:sqlite`. The docs for conflicts are written for PostgreSQL.
Changed: `rr-app` pins Drizzle's RC; a branch's own migrations are remade on top of
main's (`db:remake`) rather than merged.

## 2026-12-12: React Router's release pace, and the Remix name

Saw: React Router 8 shipped in June 2026, the first on a planned yearly major release,
with future flags for the next major's behaviour; 7 still gets security fixes. Remix 3
is a separate framework built on web APIs, moving away from React, so "Remix" in a
model's memory can mean React Router 7's predecessor or something else entirely.
Changed: the plan's upgrade job leans on future flags (a kit minor per flag), and
`rr-app`'s stack card opens with the import and naming corrections.
