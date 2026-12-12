import { integer, sqliteTable, text } from "drizzle-orm/sqlite-core";

export const {{plural.camel}} = sqliteTable("{{plural.snake}}", {
  id: integer().primaryKey({ autoIncrement: true }),
  // KIT-TODO: its columns; then the same fields in its model's schema (app/models/{{plural}}.server.ts).
  title: text().notNull(),
  createdAt: integer({ mode: "timestamp_ms" })
    .notNull()
    .$defaultFn(() => new Date()),
  updatedAt: integer({ mode: "timestamp_ms" })
    .notNull()
    .$defaultFn(() => new Date()),
});

export type {{name.pascal}} = typeof {{plural.camel}}.$inferSelect;
