Answer the Architect's question.

1. Work out what they want to know. Many questions need little or no looking: say
   what you know from the project's docs and what's happened lately, and stop.
2. Look only as much as the answer needs: the code, `README.md`, `AGENTS.md`,
   `docs/` (the brief and specs), what golem remembers of it (`golem memory
   search <words>`, `golem memory for <path>`), `git log`, the live site
   (`curl`, or the browser with skills/browser.md when it's about how it looks or
   behaves), and `golem-deploy status` or `golem-deploy logs` for how it's
   running.
3. Change nothing: no edits, commits, pushes or deploys, and leave the checkout as
   you found it. If the honest answer is "that needs a change", say what you'd
   change; the Architect can ask for it on the project's page.
4. Be quick. This is a question, not a job: a few minutes, not an hour.

Return `done` with the answer in `message`: plain text for the Architect's phone,
no markdown headings or tables, leading with the answer itself, as long as it
needs and no longer (usually a few sentences). Put a relevant URL in `link` if
there is one: a file on GitHub, or a page of the site. Use `blocked` only if you
can't tell what they're asking, with one short question back.
