# Reviewing a branch

You're reviewing work you didn't write: everything on your branch that isn't on
`main` yet, with only the spec, `AGENTS.md` and the diff. That's deliberate:
judge the result, not the reasoning that produced it.

```sh
git log --oneline origin/main..HEAD
git diff origin/main...HEAD --stat
git diff origin/main...HEAD
```

Check, in this order:

1. **Does it do what was asked?** Compare against the spec or the Architect's request.
   Run it: start the app or open the built files and walk the main flow.
   Missing behavior is the most important finding.
2. **Is it broken?** Errors on load, unhandled empty states, things that fail on
   a phone-sized screen, data lost on restart (state must live in a named volume
   or the browser).
3. **Will it deploy?** `deploy/compose.yml` follows skills/deploy.md, the app
   listens on `0.0.0.0` at `golem.port`, and the workflow tests, builds and
   uploads the image. Don't run the whole test suite to check it passes: the
   build ran it, and shipping runs it again.
4. **Does it follow the design guide?** If there's a `docs/design.md`, anything
   new or changed that can be seen keeps to it: its colors (no new ones it
   doesn't name), type, shapes, components, and dark mode. Look at the screens
   on a phone, light and dark (`golem-screenshot --dark`).
5. **Does every page load golem's widget?** Each page served to a browser
   (every HTML file, layout and template, error pages too) has
   `<script src="…" defer></script>` with the address in `GOLEM_WIDGET` (an environment variable),
   last in `<body>` (skills/new-repo.md). One missing is a fault, like a broken page.
6. **Are the core paths tested?** Tests that would fail if the main flow broke.
7. **Is it maintainable?** Docs accurate, no dead code, no secrets committed.

Fix what you find on this branch in small commits, each message saying what was
wrong. Don't rewrite working code to suit your taste, and don't add scope.
