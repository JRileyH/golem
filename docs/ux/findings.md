# Findings (2026-11-28)

The audit of the app as it is. Each finding is backed by code (file:line) or a screenshot of the
local demo. The decision pass (`decisions.md`) turns these into proposals.

## Buried: important things with no nav entry

| Thing | Only way in today |
| --- | --- |
| **Insights** | golem Settings → links card (home.py:45) |
| **Reports** (and golem's fixes to itself) | golem Settings → links card; Now only while fixes wait |
| **Trials** (the list) | a footnote at the end of golem Settings → Modes, "Trials ›" (home.py:82) |
| **A project's trials** | nowhere: arms are Job rows; the list has no project filter |
| **A project's staged changes** | only the Widget's Staged tab, on the live site |
| **The Fix page** | right after a 👍, or Reports → What you decided |

## Duplicated

| Thing | Places |
| --- | --- |
| Job controls (Run next, Run last, Stop job) | Job pane head (projectpage.py:176); Project settings → This job (conversation.py, pages.job_controls); Sheet → Run <project> next |
| Job lists | Jobs pane; All jobs; Project settings → Jobs (n), whose count is taken from the latest 500 jobs across projects (web.py:242) |
| "Widget: on/off" | golem Settings (a cookie on this device, home.py:53) vs Project settings (whether lint requires it, conversation.py:191): same label, different meaning |
| Proposal cards | project proposals (Build it / Not this / Dismiss) vs golem's fixes (Take it / Not this): two components for one idea |
| Workflow and mode words | Now writes the mode's raw key, "claude-power" (now.py:63); Job rows write its name and hide the default (projectpage.py:145) |
| Badges | `pages.badge` vs `jobhistory.badge` |

## Mixed-up pages

- **golem Settings** mixes this device (Signed in, Notifications, golem on your apps), golem's running (All work, Parallel workers, version), defaults (Modes, Tags), and links to four pages that aren't settings.
- **Project settings** is ten cards. Two of them aren't settings (This job, Jobs (n)). Proposals is half settings and half a record of decisions. Pause sits inside "How golem works on it".
- **Now**'s empty state comes after Recently done.

## Dead ends and redirects

- The **Public gallery** has no way back into golem, and its two links are marked ↗ but open in the same tab (home.py:47, now.py:159).
- `/jobs/<id>` is a redirect still linked from the Widget (widget.py:101, 166) and Project settings → Proposals (conversation.py:95).
- The Banner says "(Settings)" without linking there (pages.py:139).
- The Sidebar lights up two items on New project (Projects and + New project).

## Bugs

| Bug | Status | Where |
| --- | --- | --- |
| **The live refresh wipes typed text.** A page without regions (Now, New project, golem Settings, Reports, Insights, Projects) replaces all of Main when anything changes, unless a field has focus *at that moment*. Type into New project → What it's for, tap the page title, and change anything from another device: the text is gone | **Fixed** 2026-11-29 (U30): a field holding unsent text counts as being typed in. Checked in the local demo | pages.py `typing` |
| Script hooks bound once at load stop working after that refresh: Notifications buttons and status, New project's address fill, Cmd+Enter and auto-grow on reply boxes | **Fixed** 2026-11-29 (U31): send boxes and New project's address fill listen on the document; golem Settings' notifications row sits outside its refreshing parts. Checked in the local demo | pages.py SCRIPT, newproject.SLUG_SCRIPT, home.general |
| **Every Sheet control lands on Now.** Skip, Undo skip, model/effort, Add context, Run next and Create a report post `back=/#/steps/N`, which is Now, even from a Project page | From the code | pages.py:474 |
| A Pick in the Sheet returns to the Project page's Jobs pane, not the job, so on a phone the job is gone | From the code | pages.py:455 |
| The Ship select shows where it's ignored: questions, trials, projects that can't stage | From the code | projectpage.ask_form; bot.py:191 |
| "Looks good, carry on" doesn't check whether the check-in can be skipped | From the code | pages.py:339 |

## Wording left from older designs

- ", from the status page" ends notices in job Activity ("Skipped review, from the status page."; control.py:42, 124, 139, 185, 282; engine.py:366). "Status page" is the web app's old name.
- "Sign in from the status page." (the cross-site sign-in refusal, web.py).
- golem's own 👍/👎 on its fixes is written to golem's news on Now (control.py, `chat.heard(STATUS…)`).
- The Widget's explanations, on golem Settings and Project settings, mention only trials, not Ask and Staged.
- Internal names that no longer match: `main id=lanes`, `?part=lanes`, `conversation.py` (it now holds Project settings).

## Removed already (Phase 0, 2026-11-28)

- **History**: a project's old conversation, every job's Activity again. The notes that belong to no job (pause/resume, 👍/👎, proposal kinds) aren't written any more (4238d28).
- **Set up previews**: a one-time fix for apps made before staged changes (74d68f5).
- **Chat leftovers**: `/inbox`, `/say`, the composer slot and its scroll-to-latest button, five unused functions, unused icons and CSS (77c7637).

## Fixed in the rebuild

| Finding | Fixed by | When |
| --- | --- | --- |
| Insights and Reports had no nav entry | Main nav items of their own, Reports with a Count (U1–U3) | 2026-11-29 |
| golem Settings linked to pages that aren't settings | its links card is gone (U4) | 2026-11-29 |
| The Public gallery was a dead end | linked only from Projects, in a new tab (U5) | 2026-11-29 |
| The Banner said "(Settings)" without a link | it links to Settings → All work (U35) | 2026-11-29 |
| The Sidebar lit two items on New project | only + New project (U39's frame work) | 2026-11-29 |
| The Back link went up, not back | it goes where the Architect came from (U39) | 2026-11-29 |
| Proposals were a fold, a settings card and Now | a Proposals tab with its decisions and settings (U10) | 2026-11-29 |
| A project's staged changes were listed only in the Widget | a Staged tab, with YOLO as its setting (U8) | 2026-11-29 |
| No list of a project's trials; the list across projects behind a Modes footnote | a Trials tab with trial pages under it; Insights → Trials: which mode won (U9, U22) | 2026-11-29 |
| Two lists of a project's jobs (Jobs pane, All jobs), with two Badges | one list with its search on the Jobs tab; one Badge (U7, U29) | 2026-11-29 |
| Job controls in three places | the Job pane head only, as Move to front / back of queue (U12, U38) | 2026-11-29 |
| Project settings' Jobs (n), a third list | gone (U13) | 2026-11-29 |
| Every Sheet control landed on Now; a Pick lost the job on a phone | they come back to the page under the Sheet; a Pick to the job (U14, U15) | 2026-11-29 |
| Links to the `/jobs/<id>` redirect | straight to the Job pane (U16) | 2026-11-29 |
| The Ship select showed where it's ignored | in the Request box's Options, only where the project can be staged, set aside for a trial (U11) | 2026-11-29 |
| "Looks good, carry on" skipped the check-in | Approve: the Architect's answer, recorded as approved (U32, U43) | 2026-11-29 |
| Project settings was ten cards, two of them not settings | five groups of setting rows; the widget switch says it's about lint (U23, U24) | 2026-11-29 |
| golem Settings mixed this device, golem's running and defaults; Modes cramped in one card | Settings tabs: General (This device · Work · golem), Modes with a page per mode, Tags; "golem on your apps" gone (U20, U21, U40, U41) | 2026-11-29 |
| Now's empty state after Recently done; its raw mode keys; the Architect's 👍/👎 in golem's news | empty state first; modes by name as Job rows say them; decisions only on Reports (U17, U18, U19) | 2026-11-29 |
| Reports put Triage's settings before the reports; two Proposal cards | fixes waiting · reports · what you decided · Triage; one Proposal card (U25, U28) | 2026-11-29 |
| The live refresh wiped typed text; hooks bound at load died after a refresh | unsent text counts as typing; hooks on the document (U30, U31) | 2026-11-29 |
| ", from the status page" in job Activity; "Sign in from the status page." | "Skipped review."; "Sign in on golem's own pages." (U33) | 2026-11-29 |
