import { defineConfig } from "vitest/config";

export default defineConfig({
  resolve: { tsconfigPaths: true },
  test: {
    include: ["tests/**/*.test.{ts,tsx}"],
    environment: "node",
    // Each test file gets its own module graph, so its own fresh database in memory.
    env: { DATABASE_PATH: ":memory:" },
    // Under golem (GOLEM_SLOT), two test files at a time: golem and every worker share one memory cap.
    ...(process.env["GOLEM_SLOT"] === undefined ? {} : { maxWorkers: 2 }),
  },
});
