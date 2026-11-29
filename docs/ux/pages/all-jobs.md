# All jobs

`/p/<slug>/jobs` · section **Projects** · Back link ‹ <Project> · project tab **All jobs** ·
`web.project_jobs_page` → `jobhistory.form` + `jobhistory.results` (jobhistory.py). Region:
found.

What it's for: searching and filtering every job a project has had.

## Today

```
┌─ Top bar: ‹ Tree Cards        Tree Cards: all jobs ┐
├─ Project tabs:  Jobs  [All jobs]  Settings ────────┤
│ ┌ Search ────────────────────────────────────────┐ │ 1
│ │ [Words from its title or request, or its #] [Search]
│ │ State [Any ▾]   Workflow [Any ▾]   Clear       │ │
│ └────────────────────────────────────────────────┘ │
│ 1–50 of 120 jobs                                   │ 2
│ ┌ All jobs rows ─────────────────────────────────┐ │ 3
│ │ Grams and Cups               [Live]            │ │
│ │ Change · #9 · 3 Nov                            │ │
│ │ …                                              │ │
│ └────────────────────────────────────────────────┘ │
│ ‹ Newer                                  Older ›   │ 4
└────────────────────────────────────────────────────┘
```

## Target

**Gone** (U7). Its search and filters move to the top of the Jobs pane on the Jobs tab
([project.md](project.md#target)), and its rows become the Jobs pane's list, with the one Badge
(U29). `/p/<slug>/jobs` redirects to the Jobs tab, keeping any search.

## Elements

1. **Search card** (a GET form): the words box, **State** (Any, Under way, Done, Failed, Stopped; it submits on change), **Workflow** (Any + the workflows this project's jobs have run), and **Clear** once the search is narrowed.
2. **Count**: "N jobs" / "N jobs of total" / "1–50 of N found".
3. **Rows**: title → the job's Job pane, a Badge (`jobhistory.badge`; Not picked for a passed-over trial arm), "workflow · #id · date", and an excerpt when the match is in the request.
4. **Pager**: ‹ Newer / Older ›, 50 per page.
5. **Empty states**: "No jobs yet." / "No jobs match."

## How you get here

The All jobs project tab, and "Search all N jobs ›" on the Jobs pane. Nothing else.

## Notes

- It's a second job list beside the Jobs pane's. Project settings has a third ("Jobs (n)").
