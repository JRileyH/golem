import { defineConfig, devices } from "@playwright/test";

// Other projects' servers run on the same machine, so the port comes from PORT when it's set.
const port = Number(process.env["PORT"] ?? 4173);

export default defineConfig({
  testDir: "tests/e2e",
  forbidOnly: Boolean(process.env["CI"]),
  retries: process.env["CI"] ? 1 : 0,
  use: { baseURL: `http://127.0.0.1:${port}` },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: "npm run start",
    url: `http://127.0.0.1:${port}/healthz`,
    reuseExistingServer: !process.env["CI"],
    env: { PORT: String(port), DATABASE_PATH: ":memory:" },
  },
});
