# Decisions

One numbered item per thing to place, fix or remove. Each says where it is now, what's proposed,
and why. **Nothing here is decided yet**: the Architect marks each item ("U3 yes", "U7 no: make it
a project tab", "U12 ?") and their call and reason go under **Call**. Once the items are decided, the
target map at the bottom becomes the plan for the rebuild, and each page file gets a Target
wireframe.

Names are from the [vocabulary](README.md#vocabulary). Findings are in [findings.md](findings.md).

## A. Main nav

### U1. Reports gets a Main nav item
- **Now:** one link in golem Settings' links card. Now shows golem's fixes only while they wait.
- **Proposal:** a Main nav item, **Reports**, with a Count when golem's fixes to itself wait on the Architect (like Now's).
- **Why:** it has things that wait on the Architect, and it's how golem gets better. It isn't a setting.
- **Call:**

### U2. Insights gets a Main nav item
- **Now:** one link in golem Settings' links card.
- **Proposal:** a Main nav item, **Insights**.
- **Why:** it's a full page about the whole of golem, visited on its own. It isn't a setting.
- **Call:**

### U3. The Main nav is Now · Projects · Reports · Insights · Settings
- **Now:** Now · Projects · Settings.
- **Proposal:** five sections, in that order. That's five icons in the phone Tab bar (as many as fit), and + New project stays in the Top bar on a phone and the Sidebar on desktop.
- **Why:** work first, then golem's own health, then configuration.
- **Call:**

### U4. golem Settings' links card goes
- **Now:** Insights, Reports and Public projects page ↗ in a card with no heading.
- **Proposal:** remove it. Insights and Reports are in the Main nav (U1, U2), and the Public gallery is linked from Projects (U5).
- **Call:**

### U5. The Public gallery is linked only from Projects, in a new tab
- **Now:** linked from golem Settings and the Projects footer. Both open in the same tab, and the gallery has no way back.
- **Proposal:** keep the Projects footer link and open it in a new tab. Drop the Settings link.
- **Why:** it's the public face of Projects, and a new tab makes "no way back" not matter.
- **Call:**

## B. Project tabs

### U6. The Project tabs are Jobs · Staged · Trials · Proposals · Settings
- **Now:** Jobs · All jobs · Settings.
- **Proposal:** five tabs, always shown, each with a count when something waits (as the Widget's tabs do). On a phone the row scrolls sideways if it has to.
- **Why:** each is something about one project that the Architect comes back to. Tabs that come and go (like History did) make the nav unstable.
- **Call:**

### U7. All jobs folds into Jobs
- **Now:** a tab of its own, a second list of the same jobs.
- **Proposal:** the Jobs pane gets the search box and filters at its top. Searching or paging swaps the list in place. "Search all N jobs ›" goes, and `/p/<slug>/jobs` keeps working as the Jobs tab with a search.
- **Why:** one list of a project's jobs, not two.
- **Call:**

### U8. Staged: a project tab listing its staged changes
- **Now:** only the Widget lists them. A waiting one also shows as an Ask card.
- **Proposal:** a **Staged** tab: each staged change (building, ready, rebuilt, going live) with See it ↗, Promote, Drop, and its job. It's the same list as the Widget's Staged tab (`staged.item`). YOLO moves here as its setting ("Ships: staged / YOLO").
- **Why:** staged changes can be found from the project, not only from the live site, and the feature's setting sits with the feature.
- **Call:**

### U9. Trials: a project tab, with trial pages under the project
- **Now:** a list across projects, reached only from a footnote in golem Settings → Modes. A trial's page is at `/trials/<id>`.
- **Proposal:** a **Trials** tab listing that project's trials. A trial's page moves to `/p/<slug>/trials/<id>` and becomes the tab's detail, with the old address redirecting. The list across projects becomes a section of Insights ("Trials: which mode won").
- **Why:** you couldn't find a project's trials from the project. Comparing modes across projects is an insight, not a place to work.
- **Call:**

### U10. Proposals: a project tab with its proposals, decisions and settings
- **Now:** a fold on the Jobs pane; a Project settings card that mixes settings with "What you said lately"; and Now.
- **Proposal:** a **Proposals** tab with the open proposals (Proposal cards), then "What you decided", then its settings (how often, at most waiting, mode, kinds). The Jobs pane's fold becomes a one-line "golem proposes N ›" link to the tab. Now keeps them under Needs you.
- **Why:** everything about a project's proposals in one place, with the feature's settings beside it.
- **Call:**

## C. The Project page

### U11. The Request box: text and Ask, with its options folded
- **Now:** a text box, then four selects (Workflow, Mode, Compare with, Ship), then Ask.
- **Proposal:** the text box and **Ask** always shown. Workflow, Mode, Compare with and Ship sit in a fold, "Options", whose summary names any that aren't the default ("Options: Question, YOLO"). Ship is hidden when the project can't stage, and set aside when Compare with is set.
- **Why:** most requests change none of them, and the box is used mostly on a phone.
- **Call:**

### U12. Job controls only in the Job pane
- **Now:** Run next / Run last / Stop job on the Job pane head, in Project settings ("This job" cards), and as "Run <project> next" in the Sheet.
- **Proposal:** keep them on the Job pane head only. Remove the "This job" cards and the Sheet's Run next.
- **Why:** they're about one job, and a job's place is its Job pane.
- **Call:**

### U13. Project settings' "Jobs (n)" list goes
- **Now:** a third list of the project's jobs, with a count that can be wrong.
- **Proposal:** remove it.
- **Call:**

## D. The Sheet

### U14. Sheet controls return to the page the Sheet was opened on
- **Now:** every control lands on Now (`back=/#/steps/N`).
- **Proposal:** `back` = the page the Sheet is open on, plus `#/steps/N`, so the Sheet reopens where it was.
- **Call:**

### U15. A Pick in the Sheet returns to the job
- **Now:** it returns to the Jobs pane (on a phone, the job disappears).
- **Proposal:** it returns to the job's address.
- **Call:**

### U16. Links go to the job's address, not the `/jobs/<id>` redirect
- **Now:** the Widget ("Open ↗", "#N ↗") and Project settings → Proposals link to `/jobs/<id>`.
- **Proposal:** link straight to `/p/<slug>/jobs/<id>`, and keep the redirect for old links.
- **Call:**

## E. Now

### U17. Now's empty state comes first
- **Now:** "Nothing under way…" shows after Recently done.
- **Proposal:** show it at the top, above Recently done.
- **Call:**

### U18. One way of writing a job's workflow and mode
- **Now:** Now writes the mode's key ("claude-power"); Job rows write its name and hide the default.
- **Proposal:** everywhere, the mode's name, hidden when it's the default.
- **Call:**

### U19. The Architect's own 👍/👎 on golem's fixes isn't golem's news
- **Now:** written to golem's news on Now.
- **Proposal:** don't write it; Reports → What you decided keeps it. (The same as project proposals since Phase 0.)
- **Call:**

## F. golem Settings

### U20. golem Settings in four groups
- **Now:** nine cards in no particular order.
- **Proposal:** **This device** (signed in, notifications) · **Work** (pause all, parallel workers) · **golem** (version, upgrades) · **Defaults** (modes and Requests run in, tags). Each group is one card of setting rows (U27).
- **Call:**

### U21. "golem on your apps" goes
- **Now:** Widget: on/off for this device. Signing in already turns it on, and signing out turns it off.
- **Proposal:** remove it. The Widget shows wherever the Architect is signed in.
- **Why:** it's the same label as Project settings' widget switch, which means something else, and it's never needed.
- **Call:**

### U22. Modes stay in golem Settings; the Trials footnote goes
- **Now:** the Modes card ends with "Trials ›".
- **Proposal:** keep Modes in Defaults and remove the footnote (Trials are a project tab, U9).
- **Call:**

## G. Project settings

### U23. Project settings in groups
- **Now:** ten cards.
- **Proposal:** **How it runs** (default mode, changes at once, pause) · **golem's widget and lint** · **Tag** · **Name and address** · **Delete**. YOLO moves to Staged (U8), Proposals to their tab (U10), and the job cards and list go (U12, U13).
- **Call:**

### U24. The project's widget switch says what it does
- **Now:** "golem's widget", Widget: on/off. It decides whether lint requires the Widget on its pages.
- **Proposal:** label it **"Lint: widget on every page: on/off"**, with the text "Turn off for a project with no pages, like an API."
- **Call:**

## H. Reports

### U25. Reports: fixes waiting, then reports, then triage
- **Now:** fixes waiting · Triage · What you decided · reports.
- **Proposal:** fixes waiting · reports (with filters) · What you decided · Triage (its settings, last).
- **Why:** what needs the Architect first, then what happened. The feature's settings go last, on its own page.
- **Call:**

## I. Components

### U26. A feature's settings live on its page
- **Proposal (a rule):** a feature with a page or tab of its own keeps its settings there: Staged → YOLO, Proposals → how often and kinds, Reports → Triage. Settings pages hold only what's about the whole project or the whole of golem.
- **Call:**

### U27. Settings are setting rows in grouped cards
- **Now:** mostly one card per switch, each with a paragraph.
- **Proposal:** one card per group (U20, U23). Each setting is a row: label, a short hint, and the control on the right. Long explanations go into a fold "How it works".
- **Call:**

### U28. One Proposal card for projects and for golem itself
- **Now:** two components (Build it / Not this / Dismiss vs Take it / Not this).
- **Proposal:** one component; golem's own fixes use different button words and require "Why?" to turn one down.
- **Call:**

### U29. One Badge
- **Now:** `pages.badge` and `jobhistory.badge` differ.
- **Proposal:** one function, so All jobs (or the Jobs search, U7) words a job the same as everywhere else.
- **Call:**

## J. Bugs

### U30. The live refresh keeps text that hasn't been sent
- **Now:** typed text is wiped when anything changes, unless the field has focus at that moment (confirmed).
- **Proposal:** a field with text that hasn't been sent counts as being typed in, so its part isn't swapped.
- **Call:**

### U31. Page scripts survive a refresh
- **Now:** buttons wired up at load (Notifications, address fill, Cmd+Enter) can stop working after Main is swapped (from reading the code).
- **Proposal:** confirm it, then wire them by delegation (one listener on the document).
- **Call:**

### U32. "Looks good, carry on" only where the check-in can be skipped
- **Proposal:** show it only when the step can be skipped.
- **Call:**

## K. Wording

### U33. No more "from the status page"
- **Now:** "Skipped review, from the status page." in job Activity; "Sign in from the status page."
- **Proposal:** just "Skipped review.": the notice is already in the job's Activity, where only the Architect skips things. And "Sign in on golem's own pages."
- **Call:**

### U34. The Widget's explanations cover Ask, Staged and Trials
- **Now:** golem Settings' and Project settings' widget text mention only trials.
- **Proposal:** a line that says what each widget tab does (the device card goes with U21, so this is the project's).
- **Call:**

### U35. The Banner links to where you resume
- **Now:** "…until it's resumed (Settings)." with no link.
- **Proposal:** "(Settings)" links to golem Settings → Work.
- **Call:**

---

## The target, if every proposal is taken

```
golem.<domain>
├── Now  /                                  Needs you · Running · Up next · Recently done
├── Projects  /p                            cards; footer: Public gallery ↗ (new tab)
│     └── Project  /p/<slug>                Project tabs:
│           ├── Jobs        /p/<slug>                Jobs pane (Request box, search, list) + Job pane
│           │                /p/<slug>/jobs/<id>
│           ├── Staged ①    /p/<slug>/staged         its staged changes; Ships: staged / YOLO
│           ├── Trials      /p/<slug>/trials         its trials
│           │                /p/<slug>/trials/<id>   one trial: arms, pick
│           ├── Proposals ② /p/<slug>/proposals      open · what you decided · how often, kinds, mode
│           └── Settings    /p/<slug>/settings       How it runs · Widget and lint · Tag · Name · Delete
├── Reports ①  /reports                     fixes waiting · reports · what you decided · Triage
│     └── Fix page  /reports/proposals/<id>
├── Insights  /insights                     time, usage, findings · Trials: which mode won
└── Settings  /settings                     This device · Work · golem · Defaults (modes, tags)

+ New project  /new  (Top bar on a phone, Sidebar on desktop)
Sheet / Step page  /steps/<id>  (controls come back to where it was opened)
Widget on each site: Ask · Staged · Trials  (links go straight to the Job pane)
```
