import { mkdirSync } from "node:fs";
import { dirname } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { drizzle } from "drizzle-orm/node-sqlite";
import { migrate } from "drizzle-orm/node-sqlite/migrator";

// The app's one database: SQLite in data/ (the `data` volume when deployed), or in memory
// for tests (DATABASE_PATH=:memory:). It's brought up to date with every migration it
// hasn't had before anything uses it.
const path = process.env["DATABASE_PATH"] ?? "data/app.db";
if (path !== ":memory:") mkdirSync(dirname(path), { recursive: true });

const client = new DatabaseSync(path);
client.exec("PRAGMA journal_mode = WAL; PRAGMA foreign_keys = ON; PRAGMA busy_timeout = 5000;");

export const db = drizzle({ client });

migrate(db, { migrationsFolder: "app/db/migrations" });
