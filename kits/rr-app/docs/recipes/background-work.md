# Work that happens later: reminders, digests, cleaning up

The app is one Node process with SQLite, and there's no separate worker: work that
happens later is a table of what's due and a timer in the server that does it.

1. **A table of jobs** (`golem kit add resource job jobs`, then trim it): what to do
   (`kind`), its data (`text({ mode: "json" })`), when (`runAt`, `timestamp_ms`), and
   `doneAt` (null until it's done). A job is queued by inserting a row: in the same
   action as what caused it, so they happen together or not at all.
2. **The model does a job, tested like any model:** `dueJobs(now)` and
   `runJob(job)`, where `runJob` marks it done in the same transaction as what it
   changes, so a job done twice changes nothing twice.
3. **The timer** is a helper, `app/lib/timer.server.ts`, started from
   `app/entry.server.tsx`'s module scope with a guard so it starts once:

   ```ts
   let started = false;
   export function startTimer() {
     if (started || process.env["VITEST"]) return;
     started = true;
     setInterval(() => void runDue(new Date()).catch(console.error), 60_000).unref();
   }
   ```

   `npx react-router reveal entry.server` makes the entry file, once: delete its last
   parameter, `loadContext`, which it never uses (the compiler refuses unused ones),
   then import and call `startTimer()` at its top. Each tick runs
   what's due and logs what failed; a failed job stays not done and is tried next tick,
   so `runJob` gives up (marks it done, with the error) after a few tries.
4. **Time:** store UTC, show it in the person's time zone in the browser
   (`Intl.DateTimeFormat`). A daily digest at someone's 8 a.m. needs their time zone
   kept with their account.

Email: the app has no mail server. Sending mail needs a provider's HTTP API and a key,
which the Architect sets up: ask in your message rather than building a mailer.
