import { defineConfig } from "drizzle-kit";

export default defineConfig({
  dialect: "sqlite",
  schema: "./app/db/schema",
  out: "./app/db/migrations",
  dbCredentials: { url: process.env["DATABASE_PATH"] ?? "data/app.db" },
});
