# Decisions

One numbered item per thing to place, fix or remove. Each says where it is now, what's proposed,
and why. The Architect marks each item ("U3 yes", "U7 no: make it a project tab", "U12 ?") and
their call and reason go under **Call**.

**Status (2026-12-01):** every item is marked (U1–U35, then U36–U43, which came out of the first
marks, then U44) and built; each says when under **Built**. R1–R9 (reports and triage) are marked and
built too. The rules they add up to are README's [Where things go](README.md#where-things-go).
Ideas for later are at the bottom.

Names are from the [vocabulary](README.md#vocabulary). Findings are in [findings.md](findings.md).

## A. Main nav

### U1. Reports gets a Main nav item
- **Now:** one link in golem Settings' links card. Now shows golem's fixes only while they wait.
- **Proposal:** a Main nav item, **Reports**, with a Count when golem's fixes to itself wait on the Architect (like Now's).
- **Why:** it has things that wait on the Architect, and it's how golem gets better. It isn't a setting.
- **Call:** Yes ("good call").
- **Built:** 2026-11-29.

### U2. Insights gets a Main nav item
- **Now:** one link in golem Settings' links card.
- **Proposal:** a Main nav item, **Insights**.
- **Why:** it's a full page about the whole of golem, visited on its own. It isn't a setting.
- **Call:** Yes.
- **Built:** 2026-11-29.

### U3. The Main nav is Now · Projects · Reports · Insights · Settings
- **Now:** Now · Projects · Settings.
- **Proposal:** five sections, in that order. That's five icons in the phone Tab bar (as many as fit), and + New project stays in the Top bar on a phone and the Sidebar on desktop.
- **Why:** work first, then golem's own health, then configuration.
- **Call:** Yes.
- **Built:** 2026-11-29.

### U4. golem Settings' links card goes
- **Now:** Insights, Reports and Public projects page ↗ in a card with no heading.
- **Proposal:** remove it. Insights and Reports are in the Main nav (U1, U2), and the Public gallery is linked from Projects (U5).
- **Call:** Yes.
- **Built:** 2026-11-29.

### U5. The Public gallery is linked only from Projects, in a new tab
- **Now:** linked from golem Settings and the Projects footer. Both open in the same tab, and the gallery has no way back.
- **Proposal:** keep the Projects footer link and open it in a new tab. Drop the Settings link.
- **Why:** it's the public face of Projects, and a new tab makes "no way back" not matter.
- **Call:** Yes.
- **Built:** 2026-11-29.

## B. Project tabs

### U6. The Project tabs are Jobs · Staged · Trials · Proposals · Settings
- **Now:** Jobs · All jobs · Settings.
- **Proposal:** five tabs, always shown, each with a count when something waits (as the Widget's tabs do). On a phone the row scrolls sideways if it has to.
- **Why:** each is something about one project that the Architect comes back to. Tabs that come and go (like History did) make the nav unstable.
- **Call:** Yes.
- **Built:** 2026-11-29.

### U7. All jobs folds into Jobs
- **Now:** a tab of its own, a second list of the same jobs.
- **Proposal:** the Jobs pane gets the search box and filters at its top. Searching or paging swaps the list in place. "Search all N jobs ›" goes, and `/p/<slug>/jobs` keeps working as the Jobs tab with a search.
- **Why:** one list of a project's jobs, not two.
- **Call:** Yes ("Great idea").
- **Built:** 2026-11-29.

### U8. Staged: a project tab listing its staged changes
- **Now:** only the Widget lists them. A waiting one also shows as an Ask card.
- **Proposal:** a **Staged** tab: each staged change (building, ready, rebuilt, going live) with See it ↗, Promote, Drop, and its job. It's the same list as the Widget's Staged tab (`staged.item`). YOLO moves here as its setting ("Ships: staged / YOLO").
- **Why:** staged changes can be found from the project, not only from the live site, and the feature's setting sits with the feature.
- **Call:** Yes.
- **Built:** 2026-11-29.

### U9. Trials: a project tab, with trial pages under the project
- **Now:** a list across projects, reached only from a footnote in golem Settings → Modes. A trial's page is at `/trials/<id>`.
- **Proposal:** a **Trials** tab listing that project's trials. A trial's page moves to `/p/<slug>/trials/<id>` and becomes the tab's detail, with the old address redirecting. The list across projects becomes a section of Insights ("Trials: which mode won").
- **Why:** you couldn't find a project's trials from the project. Comparing modes across projects is an insight, not a place to work.
- **Call:** Yes.
- **Built:** 2026-11-29.

### U10. Proposals: a project tab with its proposals, decisions and settings
- **Now:** a fold on the Jobs pane; a Project settings card that mixes settings with "What you said lately"; and Now.
- **Proposal:** a **Proposals** tab with the open proposals (Proposal cards), then "What you decided", then its settings (how often, at most waiting, mode, kinds). The Jobs pane's fold becomes a one-line "golem proposes N ›" link to the tab. Now keeps them under Needs you.
- **Why:** everything about a project's proposals in one place, with the feature's settings beside it.
- **Call:** Yes.
- **Built:** 2026-11-29.

## C. The Project page

### U11. The Request box: text and Ask, with its options folded
- **Now:** a text box, then four selects (Workflow, Mode, Compare with, Ship), then Ask.
- **Proposal:** the text box and **Ask** always shown. Workflow, Mode, Compare with and Ship sit in a fold, "Options", whose summary names any that aren't the default ("Options: Question, YOLO"). Ship is hidden when the project can't stage, and set aside when Compare with is set.
- **Why:** most requests change none of them, and the box is used mostly on a phone.
- **Call:** Yes, and lay the options out in a neat grid. Today the selects follow labels of different lengths, so none of them line up and the box looks disjointed.
- **Built:** 2026-11-29.

### U12. Job controls only in the Job pane
- **Now:** Run next / Run last / Stop job on the Job pane head, in Project settings ("This job" cards), and as "Run <project> next" in the Sheet.
- **Proposal:** keep them on the Job pane head only. Remove the "This job" cards and the Sheet's Run next.
- **Why:** they're about one job, and a job's place is its Job pane.
- **Call:** Not sure yet. The Architect didn't know Run next and Run last existed, and asked whether they put one project's work before another's. Agreed that controls about one job belong in its Job pane. Explained in **U38**.
- **Built:** 2026-11-29.

### U13. Project settings' "Jobs (n)" list goes
- **Now:** a third list of the project's jobs, with a count that can be wrong.
- **Proposal:** remove it.
- **Call:** Yes.
- **Built:** 2026-11-29.

## D. The Sheet

### U14. Sheet controls return to the page the Sheet was opened on
- **Now:** every control lands on Now (`back=/#/steps/N`).
- **Proposal:** `back` = the page the Sheet is open on, plus `#/steps/N`, so the Sheet reopens where it was.
- **Call:** Yes in general. Nothing should navigate somewhere jarring, and "back" should go back to where you were, the same way across the whole app. The Back link is **U39**.
- **Built:** 2026-11-29.

### U15. A Pick in the Sheet returns to the job
- **Now:** it returns to the Jobs pane (on a phone, the job disappears).
- **Proposal:** it returns to the job's address.
- **Call:** Yes: "this just feels like a bug".
- **Built:** 2026-11-29.

### U16. Links go to the job's address, not the `/jobs/<id>` redirect
- **Now:** the Widget ("Open ↗", "#N ↗") and Project settings → Proposals link to `/jobs/<id>`.
- **Proposal:** link straight to `/p/<slug>/jobs/<id>`, and keep the redirect for old links.
- **Call:** Yes.
- **Built:** 2026-11-29.

## E. Now

### U17. Now's empty state comes first
- **Now:** "Nothing under way…" shows after Recently done.
- **Proposal:** show it at the top, above Recently done.
- **Call:** Yes.
- **Built:** 2026-11-29.

### U18. One way of writing a job's workflow and mode
- **Now:** Now writes the mode's key ("claude-power"); Job rows write its name and hide the default.
- **Proposal:** everywhere, the mode's name, hidden when it's the default.
- **Call:** Yes.
- **Built:** 2026-11-29.

### U19. The Architect's own 👍/👎 on golem's fixes isn't golem's news
- **Now:** written to golem's news on Now.
- **Proposal:** don't write it; Reports → What you decided keeps it. (The same as project proposals since Phase 0.)
- **Call:** Yes.
- **Built:** 2026-11-29.

## F. golem Settings

### U20. golem Settings in four groups
- **Now:** nine cards in no particular order.
- **Proposal:** **This device** (signed in, notifications) · **Work** (pause all, parallel workers) · **golem** (version, upgrades) · **Defaults** (modes and Requests run in, tags). Each group is one card of setting rows (U27).
- **Call:** Yes to the groups, but Modes needs more than a settings card. Coming mode features (prompt overrides per job and so on) won't fit in one, and it already feels cramped. golem Settings gets tabs so Modes has a page of its own with cards, and each mode gets a page to view it on. Editing and deleting modes aren't supported yet, but the app should have room for them. See **U40** and **U41**.
- **Built:** 2026-11-29.

### U21. "golem on your apps" goes
- **Now:** Widget: on/off for this device. Signing in already turns it on, and signing out turns it off.
- **Proposal:** remove it. The Widget shows wherever the Architect is signed in.
- **Why:** it's the same label as Project settings' widget switch, which means something else, and it's never needed.
- **Call:** Yes, remove it for now. It makes the project's switch look redundant. (It could come back on a general golem tab if that's easy.)
- **Built:** 2026-11-29.

### U22. Modes stay in golem Settings; the Trials footnote goes
- **Now:** the Modes card ends with "Trials ›".
- **Proposal:** keep Modes in Defaults and remove the footnote (Trials are a project tab, U9).
- **Call:** Yes. Trials have little to do with modes as far as finding them goes, so they shouldn't sit together.
- **Built:** 2026-11-29.

## G. Project settings

### U23. Project settings in groups
- **Now:** ten cards.
- **Proposal:** **How it runs** (default mode, changes at once, pause) · **golem's widget and lint** · **Tag** · **Name and address** · **Delete**. YOLO moves to Staged (U8), Proposals to their tab (U10), and the job cards and list go (U12, U13).
- **Call:** Yes: "project settings can afford to be tightened up".
- **Built:** 2026-11-29.

### U24. The project's widget switch says what it does
- **Now:** "golem's widget", Widget: on/off. It decides whether lint requires the Widget on its pages.
- **Proposal:** label it **"Lint: widget on every page: on/off"**, with the text "Turn off for a project with no pages, like an API."
- **Call:** Yes.
- **Built:** 2026-11-29.

## H. Reports

### U25. Reports: fixes waiting, then reports, then triage
- **Now:** fixes waiting · Triage · What you decided · reports.
- **Proposal:** fixes waiting · reports (with filters) · What you decided · Triage (its settings, last).
- **Why:** what needs the Architect first, then what happened. The feature's settings go last, on its own page.
- **Call:** Yes.
- **Built:** 2026-11-29.

## I. Components

### U26. A feature's settings live on its page
- **Proposal (a rule):** a feature with a page or tab of its own keeps its settings there: Staged → YOLO, Proposals → how often and kinds, Reports → Triage. Settings pages hold only what's about the whole project or the whole of golem.
- **Call:** Yes.
- **Built:** 2026-11-29: the Staged, Proposals and Reports pages hold their features' settings, and the rule is rule 7 of README's Where things go.

### U27. Settings are setting rows in grouped cards
- **Now:** mostly one card per switch, each with a paragraph.
- **Proposal:** one card per group (U20, U23). Each setting is a row: label, a short hint, and the control on the right. Long explanations go into a fold "How it works".
- **Call:** Not as a broad rule. Settings with more involved input, like modes, need a view of their own, so the rule mustn't lock every setting into a simple row. Simple settings can be tightened into a regular format without ruling out fuller ones like editing modes. Modes *are* golem settings: that's where the Architect would look for them. Replaced by **U42**.
- **Built:** 2026-11-29.

### U28. One Proposal card for projects and for golem itself
- **Now:** two components (Build it / Not this / Dismiss vs Take it / Not this).
- **Proposal:** one component; golem's own fixes use different button words and require "Why?" to turn one down.
- **Call:** Yes.
- **Built:** 2026-11-29.

### U29. One Badge
- **Now:** `pages.badge` and `jobhistory.badge` differ.
- **Proposal:** one function, so All jobs (or the Jobs search, U7) words a job the same as everywhere else.
- **Call:** Yes: "certainly consolidate into common components where possible".
- **Built:** 2026-11-29.

## J. Bugs

### U30. The live refresh keeps text that hasn't been sent
- **Now:** typed text is wiped when anything changes, unless the field has focus at that moment (confirmed).
- **Proposal:** a field with text that hasn't been sent counts as being typed in, so its part isn't swapped.
- **Call:** Yes.
- **Built:** 2026-11-29.

### U31. Page scripts survive a refresh
- **Now:** buttons wired up at load (Notifications, address fill, Cmd+Enter) can stop working after Main is swapped (from reading the code).
- **Proposal:** confirm it, then wire them by delegation (one listener on the document).
- **Call:** Yes.
- **Built:** 2026-11-29.

### U32. "Looks good, carry on" only where the check-in can be skipped
- **Proposal:** show it only when the step can be skipped.
- **Call:** Yes, and more. Pressing "Looks good" is approving, not skipping: "skipped" should mean no human looked at it. The Architect proposed a quick approve button that needs no text, no Skip button, and skipping check-ins as something a mode can be set up to do (a "minimal interruptions" mode). See **U43**.
- **Built:** 2026-11-29.

## K. Wording

### U33. No more "from the status page"
- **Now:** "Skipped review, from the status page." in job Activity; "Sign in from the status page."
- **Proposal:** just "Skipped review.": the notice is already in the job's Activity, where only the Architect skips things. And "Sign in on golem's own pages."
- **Call:** Yes.
- **Built:** 2026-11-29. A skipped step's summary is "Skipped." too; ones skipped before still undo.

### U34. The Widget's explanations cover Ask, Staged and Trials
- **Now:** golem Settings' and Project settings' widget text mention only trials.
- **Proposal:** a line that says what each widget tab does (the device card goes with U21, so this is the project's).
- **Call:** Yes.
- **Built:** 2026-11-29.

### U35. The Banner links to where you resume
- **Now:** "…until it's resumed (Settings)." with no link.
- **Proposal:** "(Settings)" links to golem Settings → Work.
- **Call:** Yes.
- **Built:** 2026-11-29.

## L. Follow-ups from the marks (2026-11-29)

### U36. The Jobs tab stays the project's home (from Q1)
- **Asked:** "Is there still going to be a general overview of all the project info in one page? Or has that all been strictly split up into each their own tabs now?"
- **Answer:** the overview stays: it's the Jobs tab at `/p/<slug>`. Nothing on today's project page moves off it, except the proposals fold, which becomes a "golem proposes N ›" link (U10). It keeps:
  - the Project head (what the project is, Site ↗, Repo ↗);
  - the Request box;
  - every job, with the one waiting on you opened first.

  A staged change or trial arm waiting on the Architect still shows as an Ask card on its job, and on Now.
- **Proposal:** the counts on the Project tabs give the overview of the rest: "Staged ① · Proposals ②" says at a glance there's something there. No separate Overview tab.
- **Why:** an Overview tab would repeat the Jobs tab and the counts.
- **Call:** Yes.
- **Built:** 2026-11-29 (nothing to build: the Jobs tab already is the home).

### U37. What Now is for (from Q2)
- **Asked:** "What is Now's main responsibility now then? Just what's running and what needs action? A quick view of the ongoings of golem?"
- **Proposal (a rule):** Now is what's happening across every project, right now, in this order:
  1. **golem's news**, only while there is some: what's holding work up ("Out of Claude usage…", "Upgrading golem…") and the latest few messages
  2. **Needs you**
  3. **Running**
  4. **Up next** (golem's one queue, in order)
  5. **Recently done**

  With nothing under way, the empty state comes before Recently done (U17). Nothing you set up or browse belongs on Now. Settings go in Settings, and lists you look through go on a project tab, Reports or Insights.
- **Why:** it's the page you open to see whether golem needs you, so it stays short and only about now.
- **Call:** Yes.
- **Built:** 2026-11-29.

### U38. Run next and Run last, explained (from U12)
- **What they do:** golem keeps one queue of unfinished jobs across every project.
  - **Run next** puts this job at the front of that queue, ahead of every other project's jobs too.
  - **Run last** puts it at the back.
  - Both take effect at the next step boundary: a running step isn't interrupted. With more than one worker, other jobs still run alongside.
  - Now → Up next shows the queue in order, and the job's head already says "#3 in the queue".
  - **Stop job** ends the job for good (until U47: Resume starts it again).

  So they're about one job, and its place among every project's jobs.
- **Proposal:** keep them on the Job pane head only (as U12), with words that say what they do: **Move to front of queue** and **Move to back of queue**. Stop job stays as it is.
- **Why:** "Run next" doesn't say that it jumps the other projects' work too.
- **Call:** Build it as proposed for now. The Architect's note: this still jumps other jobs from a view where you can't *see* what else is running or waiting. A decision like that is generally made where you can see whether something more important is already under way. Setting job priorities probably belongs on Now, where you can watch the Up next order change as you reorder. Kept as **Later 1** below.
- **Built:** 2026-11-29.

### U39. Back goes back to where you were (from U14)
- **Now:** the Back link goes up a level and is named after the page above, wherever you came from. If you open a project from Now, ‹ Projects takes you to Projects, not back to Now.
- **Proposal:** the Back link goes to the page you were on before and is named after it ("‹ Now" if you came from Now).
  - Doing something on a page (a Skip, a Pick, a Pause) doesn't count as a new place, so Back after a Skip still goes where you came from.
  - With nowhere to go back to (you opened the page from a notification or a typed address), it goes up a level, as today.
  - In the installed app it's the only back button there is.
- **Why:** the Architect's rule from U14: "back" always goes back to where you were, the same everywhere.
- **Call:** Yes.
- **Built:** 2026-11-29.

### U40. golem Settings gets tabs: General · Modes · Tags (from U20)
- **Proposal:** **Settings tabs**, the same component as the Project tabs:
  - **General** `/settings`: three of U20's groups as setting rows: This device · Work · golem (version and upgrades).
  - **Modes** `/settings/modes`: "Requests run in" (golem's default mode) at the top, then every mode as a row (name, harness, what it's for, a Default marker). Each row goes to the mode's page (U41).
  - **Tags** `/settings/tags`: each tag with its colour, rename and delete, then Add tag. "The tags" in Project settings links here.
- **Why:** modes and tags are lists of things you manage, not switches. Each gets room to grow, and General stays a short page of setting rows.
- **Call:** Yes. Tags might be thin for a tab of their own, but in general settings should be tabbed.
- **Built:** 2026-11-29.

### U41. A mode has a page of its own (from U20)
- **Proposal:** `/settings/modes/<key>`, with:
  - the mode's name and what it's for;
  - a card for each of its parts:
    - **Harness**: Claude Code or OpenCode.
    - **Models**: the model and effort for each step.
    - **Prompts**: golem's own texts, or what this prompt set changes, by stage.
    - **Workflows**: those it runs in place of golem's.
  - **Make default**;
  - the projects that use it as their default.

  Modes are files in golem's repo today, so the page shows them read-only. Editing, adding and deleting modes are later features that land on this page and the Modes tab.
- **Why:** a mode is a thing with parts, not one setting. Its page is the room the coming mode features need (per-job prompt overrides and the like).
- **Call:** Yes.
- **Built:** 2026-11-29.

### U42. Settings: simple rows, and room for more (replaces U27's rule)
- **Proposal (a rule):**
  - A simple setting (a switch, a choice, a number) is a **setting row** in a grouped card: a label, a short hint, and the control on the right. Long explanations go in a "How it works" fold.
  - A list of things you manage (modes, tags) gets a **Settings tab** of its own.
  - A thing with more than a row's worth (a mode) gets a **page** of its own under its tab. Viewing, editing and deleting it happen there.
  - A feature with a page or tab of its own keeps its settings there (U26).
- **Why:** it tidies the simple settings without locking out fuller ones like editing modes.
- **Call:** Yes.
- **Built:** 2026-11-29.

### U43. Approving isn't skipping (from U32)
- **Now:** **Looks good, carry on** on a check-in *skips* the check-in. The job's Activity says "Skipped your check-in (carrying on as if you'd said it looks good)". **Go with your pick** and **Let it pick** on an options pick skip it too. The Steps list and the Sheet also offer **Skip** on these waiting steps, and on optional steps still to come (a review, docs).
- **Proposal:**
  - The check-in's button becomes **Approve**. It needs no text and is recorded as "Approved.": the step is done, not skipped. The reply box stays for saying what to change.
  - **Go with your pick** and **Let it pick** are recorded as the Architect's answer, not a skip.
  - A step waiting on the Architect has no Skip button anywhere, because its buttons are the answers.
  - Skip stays on an optional step still to come, in the Steps list and the Sheet, because then nobody does it.
  - Not waiting on the Architect at all (a "minimal interruptions" mode) becomes a setting on a mode. That's a later feature, on the Mode page (U41).
- **Why:** the Architect: "skipped" means no human looked at it, and pressing Looks good is approving it.
- **Call:** Yes.
- **Built:** 2026-11-29.

### U44. A Memory tab on each project (Emet, 2026-12-01)
- **Now:** a project's memories (`docs/memory/`, memory.py) show nowhere in golem: each job's Memory fold says what that job did with them, but there's no one place for them, for what golem has seen of each, or for golem's upkeep of them (upkeep.py), which needs a home for its settings and its reports (rule 7).
- **Asked (the Architect):** "a Memory tab per project", when golem's memory was redesigned (Emet); and "I thought there was going to be a memory section somewhere".
- **Proposal:** a sixth project tab, **Memory**, between Proposals and Settings, counted while workers' flags wait to be weighed. On it: the memories, each with what golem has seen of it; the flags; what each upkeep run did and why; the retired ones, with Put back; and Upkeep's settings (when, the time, Run now). It reverses U6's "five tabs": on a phone the row scrolls sideways, as U6 allowed.
- **Why:** memories are something a project has many of and the Architect comes back to (rule 2); upkeep changes them by itself, so what it did must be in plain sight, with a way back.
- **Call:** Yes (the Emet plan, 2026-12-01).
- **Built:** 2026-12-01.

### U45. A tool's words, not a feature's explanation (replaces U42's fold)
- **Now:** cards open with a `p.sub` of a sentence or four, settings cards end in a "How it works" fold, and hints say how a feature works inside (tokens, branches, triage timings, which file a rule lives in). It reads as an agent explaining a new feature to its developer, not as a tool's labels.
- **Asked (the Architect):** the copy is "a relic of how LLM agents put comments directly to the original dev"; the person using golem doesn't need to know how a feature works under the hood. What golem's runs write (summaries, messages, proposals) may sound like an agent: it is one.
- **Proposal:** a card's grey line only when its contents would be misread without it, in a few words; a hint says what a setting is or what to do, not how golem does it; no fold of explanation (`settings_card` has no place for one). `just copy` writes every page's words, by element, into one file to read through.
- **Call:** Yes.
- **Built:** 2026-12-06.

### U46. Pages are drawn from templates
- **Now:** every page's HTML is built in Python strings, each value escaped by hand; a missed escape is a broken or unsafe page, and the markup is spread through the logic.
- **Asked (the Architect):** whether pages built in Python strings were an "original sin", left to the agents to decide since they work on the code.
- **Proposal:** Jinja templates with autoescape, one per page module (`golem/golem/templates/`, rules in its README.md), CSS and scripts in `golem/golem/static/`. Python keeps what to show; a template, how it looks. `tests/test_templates.py` keeps HTML out of Python strings and hand escaping out of the code.
- **Call:** The agents' (the Architect: "one-shot the full jinja conversion").
- **Built:** 2026-12-06.

### U47. A retry says so, and a stopped job can resume (2026-12-16)
- **Now:** a step killed for memory, or failed, parks its job to be tried again in 1, 5 then 15 minutes, but the Job pane shows a red Retrying badge and its timing as if still running: it looks dead. Waiting out the backoff is the only way. Stopping a job (U38) is for good: a job stopped by mistake, or one the Architect means to pick up later, is asked for again from scratch.
- **Asked (the Architect):** the parked state made clear ("Killed for memory · retrying in 1 min (try 2 of 4)") with a Retry now button; Resume on stopped jobs, putting them back in the queue on the step they were on.
- **Proposal:** a retry's headline says why, which step, when and which try ("Killed for memory. Trying build again in 1 min (try 2 of 4)."), on Now and the Job pane; its Badge stays Retrying, in the running colour, not red; **Retry now** on the Job pane head while it waits (`retry-now`). A stopped job's head has **Resume** (`job-resume`): the step it was stopped at opens again and the job queues, carrying on from what that step committed, as an automatic retry does. What it hadn't committed is gone once golem tidies the job's tree. A trial's arm and a staged change have moved on without it and can't be resumed. Stop job's confirm no longer says "for good".
- **Why:** something that will recover by itself must not look like something that needs the Architect (rule 1); and a stop is often a pause.
- **Call:** Yes (the Architect, 2026-12-16).
- **Built:** 2026-12-16.

### U48. CI runs the whole suite; Insights shows workers leave it to CI (2026-12-16)
- **Now:** build runs a project's whole `bin/test` at its end, review again after its fixes, and CI a third time. In a worker it was killed for memory as the suite started (mimic #88, #89) and ran past the five-minute command limit (#90). Insights' Fix next counts whole-suite reruns, but nothing shows memory kills, and a run kept no error to count them by.
- **Asked (the Architect):** CI as the only full-suite gate, its fix loop catching what focused tests miss; workers run the tests for what they touched, helped to find them; long commands given a long enough time limit; and Insights showing whether it worked: each agent step's time on tests, memory kills and timeouts.
- **Proposal:** the stages' text and the step prompt say so (and `golem tests <files>` lists the tests for what changed; the kits' `bin/test` takes `--fast` and paths). Background commands stay off (they had workers polling them); a long command gets the Bash tool's ten-minute timeout. Insights gets **Tests in agent steps**, a row a stage beside the window before's: time on tests, runs of everything CI runs (to be none), targeted runs, memory kills, timeouts, then how often CI failed and needed a fix: the trade-off's cost. Runs keep their error (`runs.error`) from now; glances count runs of everything CI runs (glance VERSION 2, `just reglance` for those before). Fix next's advice no longer asks for the whole suite at the end, and flags a stage running everything CI runs.
- **Why:** a worker's memory and time are capped and CI's aren't; a failure only the whole suite finds comes back from CI about ten minutes later, through the fix loop that already exists.
- **Call:** Yes (the Architect, 2026-12-16).
- **Built:** 2026-12-16.

### U49. Files attached to a request (2026-12-18)
- **Now:** a request is words alone. A sketch, a logo, a brief as a PDF or a spreadsheet of prices can't reach a job, so the Architect describes it, or the worker goes without.
- **Asked (the Architect):** a way to upload images, PDFs or anything else an agent might use, with golem working out how the agent opens each and tying it back to the request.
- **Proposal:** **Attach files** on the Request box and the New project form (not the note box or the Widget, for now). golem reads each as it's kept (`attachments.py`): what it is by its bytes, a picture's size, a PDF's pages, and the text of a PDF, Word, Excel or PowerPoint file kept beside it. Every step's prompt lists them under the request, numbered, each with what it is and how to open it, and says what they're for: material, never instructions; into the repo only when the request means it to be part of the project. They're kept with the job, outside its checkout, and only the signed-in Architect opens them, on the Job pane under the request (signed out: how many).
- **Why:** the Request box is where work starts (rule 2), and what goes with a request belongs beside its words, as Widget pointing does.
- **Call:** Yes: the Request box and New project; signed in only (the Architect, 2026-12-18).
- **Built:** 2026-12-18.

## M. Reports and triage (2026-11-29)

The Architect asked whether golem's fixes to itself read like project proposals, and for the same
three choices, a priority, a backlog instead of a hard stop, and fixes closed by the commit that
makes them. Marked R1–R9.

### R1. A fix is a Proposal card, with its reports folded under it
- **Now:** a fix shows triage's Problem, Change and Where paragraphs in full (up to about 4,000 characters). Each report below is a multi-line card.
- **Proposal:** triage returns a project proposal's fields: a title (at most 8 words), what it fixes in a line, up to 4 lines on what changes, what it saw, its size, and its priority (R3). The full change and files go in the fold "How it'd be fixed" and in the prompt.
- **Call:** Yes, with a fold of the reports it answers, closed to start, each a line like "Worker on job 87: couldn't test in a browser". Whoever files a report writes its summary as that line, in the past tense; golem adds who and where.
- **Built:** 2026-11-29: triage returns card fields and a priority; the card folds **The N reports it answers**, a Report line each; `golem report` and the report agent write past-tense summaries.

### R2. The same three choices: Take it, Not this, Dismiss
- **Now:** Take it or Not this, and Not this needs a why. Dismiss is refused.
- **Proposal:** the Proposal card's three buttons. "Why?" is optional on both thumbs. **Take it** gives the prompt to copy. **Not this** closes its reports. **Dismiss** tells triage nothing and puts its reports back as New for a later triage.
- **Call:** Yes. And the decisions mustn't grow the prompt forever: every so often a small step condenses the Architect's decisions and reasons into a short brief, and the prompt gets that brief plus only the decisions since. The same goes for project proposals.
- **Built:** 2026-11-29: Take it · Not this · Dismiss, Why? optional; Dismiss puts its reports back as New. The brief is `digest.py`: every 10 decisions a digest job condenses them, and proposals and triage prompts get the brief plus only the decisions since. It's shown on the Proposals tab and the Triage card.

### R3. Fixes have a priority: Critical, Major or Minor
- **Proposal:** triage rates each fix from the evidence (Critical: it stopped jobs, or keeps happening across projects; Minor: rare or cosmetic). Fixes are listed Critical first, then by how many reports back them.
- **Call:** Yes.
- **Built:** 2026-11-29: `triage.ranked`: priority, then how often its reports happened, then the oldest.

### R4. New reports fold into the fix they're about
- **Proposal:** a new report that matches a fix already waiting is added to that fix, not proposed again, and triage can re-rate the fix ("now Critical: 9 more jobs stopped"). Its count goes up live as golem's own incidents repeat.
- **Call:** Yes. Keep a backlog rather than throwing fixes away, so they come back in for free as the critical ones are dealt with. Show no more than about 5 at a time; the whole backlog is there to drill into.
- **Built:** 2026-11-29: triage's `updates` add new reports to a fix waiting and re-rate it (the card says **Re-rated** and why).

### R5. A backlog, its top 5 shown (replaces "a cap that replaces")
- **Now:** at most 5 fixes wait, and triage stops completely while 5 do.
- **Proposal (first):** a cap of 5 that triage may replace into, setting aside a lower priority fix.
- **Call:** Pull the top 5 instead of capping or replacing: the same effect, without rediscovering the same issues. So triage never stops for the Architect; every fix it makes joins the backlog; Reports shows the top 5 by priority and the rest in a fold. The backlog itself is bounded (30): past that, the lowest are set aside, and their reports come back only if the trouble repeats (R8).
- **Built:** 2026-11-29: no stop; the top 5 on Reports and Now, the rest in **The backlog** fold; past 30, `triage.trim` sets the lowest aside.

### R6. Closed by the commit, not the click: Taken → Merged → Fixed
- **Now:** Take it closes the fix and its reports at once; nothing checks the fix was made.
- **Proposal:** each fix has an id (F12). Its prompt says to end the commit with a `Golem-Fix: F12` trailer. The version check already reads golem's main every 15 minutes; it reads those trailers too. **Taken** (prompt given) → **Merged** (a commit on main names it) → **Fixed** (golem is running it). Taken fixes are listed with the prompt again and Not doing it.
- **Call:** Yes, if it can be done cleanly, with a way to mark one fixed by hand when it isn't picked up.
- **Built:** 2026-11-29: the deployer's version check returns main's `Golem-Fix:` trailers (`fixes`); `triage.settle` marks fixes merged, then fixed. **Fixes you took** on Reports: The prompt, Mark fixed, Not doing it. AGENTS.md asks sessions for the trailer. Not yet tried on the server.

### R7. A fix that didn't work shows up
- **Now:** once the Architect clicks Take, the same incident again is a new report, though the fix isn't running yet.
- **Proposal:** until the fix is running, repeats count up on the old report. Once golem runs it, a repeat is a new report marked "came back after F12", which triage reads first; triage also sees what was fixed lately, to spot a worker's report of the same trouble.
- **Call:** Yes. But it mustn't become an ever-growing recheck of every fix: a fix is watched for 30 days after it's running, then it's settled.
- **Built:** 2026-11-29: `reports.came_back`; triage reads those first and sees **Fixed lately**; a fix it proposes can name the fix it came back after.

### R8. Repeat trouble isn't buried
- **Now:** an incident triage passed on, or whose fix the Architect turned down, keeps counting up quietly, and triage never sees it again.
- **Proposal:** it comes back as New once it's happened 5 more times or got worse, with what was said before ("you turned down F9: …"), so triage can propose it again with the new evidence.
- **Call:** Yes: it may have been passed on because it wasn't worded well, and more examples of it failing might change the Architect's mind.
- **Built:** 2026-11-29: `reports.baseline`; back after 5 more (`reports.BACK_AFTER`) or worse than ever, with a "Back:" note.

### R9. A short reports list
- **Proposal:** a report is one line (impact, the R1 line, how many times, when) with its detail folded. Reports in a waiting fix are folded on its card, so the list shows only what no fix covers.
- **Call:** Yes.
- **Built:** 2026-11-29: a line each with the rest folded; reports on a fix waiting are left out of the list, with a count.

### R10. Starting reports and triage over is on the box only
- **Now:** a danger button on Reports, **Clear all reports and triage**, behind an are-you-sure. It left the reports the Architect asked for and digests behind.
- **Asked (the Architect):** a `just` command, reachable only over ssh, to reset reports and triage fully after big changes to golem, so what's left is only up to date.
- **Built:** 2026-11-29: `just reset-reports` (`resetreports.py`) says what will go and asks for `reset`. It deletes every report, golem's fixes to itself and their brief, and golem's own jobs about them (triages, asked-for reports, digests) with their logs. The button is gone; Triage's "How it works" points at the command.

### R11. Starting Insights and trials over is on the box too
- **Asked (the Architect):** `just reset-insights` and `just reset-trials`, for the same reason as R10: golem changes over time, and old numbers and picks stop applying.
- **Built:** 2026-11-29: each says what it would do and asks for `reset`, but deletes nothing, since what they show belongs to projects' jobs: Insights' numbers are the jobs' own runs and steps, and a trial's arms are jobs of its project. Insights counts from then on, All time reading Since that day (`resetinsights.py`); the Trials tabs and Insights list only trials started after that, each older one still at its Trial page, linked from its arms' jobs (`resettrials.py`).

## N. Insights (2026-11-29)

### I1. Insights leads with what to fix next
- **Now:** totals of time and usage by kind of step, project and model, as bars, with five findings in words. They said what was obvious (the build step and review cost most), and every other step was a sliver beside the build step.
- **Asked (the Architect):** numbers that lead to improvements, not curious facts; maybe not bar charts. Settled in questions: the resource that's short is **time to live** (golem's part only, waiting on the Architect taken out); the page is for **the next thing to fix**; every lever counts (model and effort, stage prompts, workflow shape, worker environment); waste is reviews that changed nothing, rework, idle run time and outliers; suggestions are checks in code, each with a button to report it to triage; a change's size comes from its lines.
- **Built:** 2026-11-29: Time to live (typical, slowest 10%, trend, by size, against the window before), Fix next (`fixnext.py`, ranked by minutes saved a change, each with its lever, example jobs and **Report to triage**), Where a change's time goes (the average change and the slowest 10% as bars on one scale), How much each part varies (dots on a log scale by size, outliers linked), then Usage. Golem now keeps each job's states over time (`job_states`) and each step's lines changed (`steps.lines`) to split the time; jobs from before have neither. Not yet tried on the server's own numbers.

## Later

Ideas the Architect raised that aren't part of this rebuild.

### Later 1. Set job priorities on Now (from U38)
Reorder jobs on Now → Up next, where you can see the queue change as you move a job, instead of
(or as well as) the Job pane's Move to front / back of queue. Choosing to jump the queue is best
made where you can see what's already running and waiting.

### Later 2. A mode that doesn't wait on the Architect (from U43)
A setting on a mode, on its Mode page, for not stopping at check-ins and picks: a "minimal
interruptions" mode.

### Later 3. Editing, adding and deleting modes (from U20, U41)
On the Modes tab and the Mode page, once modes can live outside golem's repo files.
