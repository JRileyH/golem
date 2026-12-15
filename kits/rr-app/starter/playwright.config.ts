import { defineConfig, devices } from "@playwright/test";

// Other projects' servers run on the same machine, so the port comes from PORT when it's set.
const port = Number(process.env["PORT"] ?? 4173);
// BASE_URL runs the browser tests against a site that's up already (the live one, to record what
// it does); without it they run against the built app, started here on an empty database.
const base = process.env["BASE_URL"];
// Under golem (GOLEM_SLOT), one browser at a time: golem and every worker share one memory cap.
const golem = process.env["GOLEM_SLOT"] !== undefined;

export default defineConfig({
  testDir: "tests",
  testMatch: ["e2e/**/*.spec.ts", "behavior/**/*.spec.ts"],
  forbidOnly: Boolean(process.env["CI"]),
  retries: process.env["CI"] ? 1 : 0,
  ...(golem ? { workers: 1 } : {}),
  use: { baseURL: base ?? `http://127.0.0.1:${port}` },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  ...(base
    ? {}
    : {
        webServer: {
          command: "npm run start",
          url: `http://127.0.0.1:${port}/healthz`,
          reuseExistingServer: !process.env["CI"],
          env: { PORT: String(port), DATABASE_PATH: ":memory:" },
        },
      }),
});
