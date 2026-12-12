import { integer, sqliteTable, text } from "drizzle-orm/sqlite-core";
import { users } from "./users";

// A signed-in browser: its cookie holds a random id, and only that id's hash is kept here.
export const sessions = sqliteTable("sessions", {
  idHash: text().primaryKey(),
  userId: integer()
    .notNull()
    .references(() => users.id, { onDelete: "cascade" }),
  expiresAt: integer({ mode: "timestamp_ms" }).notNull(),
});
