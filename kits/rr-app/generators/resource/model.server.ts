import { desc, eq } from "drizzle-orm";
import { z } from "zod";
import { db } from "~/db/client.server";
import { type {{name.pascal}}, {{plural.camel}} } from "~/db/schema/{{plural}}";

// What a {{name.words}} must be: checked here, so every way of saving one checks it the same.
// KIT-TODO: its fields, as its table's columns are.
export const {{name.pascal}}Fields = z.object({
  title: z.string().trim().min(1, "Give it a title.").max(200, "Keep it under 200 characters."),
});
export type {{name.pascal}}Fields = z.infer<typeof {{name.pascal}}Fields>;

export async function list{{plural.pascal}}(): Promise<{{name.pascal}}[]> {
  return db.select().from({{plural.camel}}).orderBy(desc({{plural.camel}}.createdAt), desc({{plural.camel}}.id));
}

export async function get{{name.pascal}}(id: number): Promise<{{name.pascal}} | undefined> {
  const [found] = await db.select().from({{plural.camel}}).where(eq({{plural.camel}}.id, id));
  return found;
}

export async function create{{name.pascal}}(input: {{name.pascal}}Fields): Promise<{{name.pascal}}> {
  const [made] = await db.insert({{plural.camel}}).values(input).returning();
  if (!made) throw new Error("The {{name.words}} wasn't saved.");
  return made;
}

export async function update{{name.pascal}}(id: number, input: {{name.pascal}}Fields): Promise<{{name.pascal}} | undefined> {
  const [changed] = await db
    .update({{plural.camel}})
    .set({ ...input, updatedAt: new Date() })
    .where(eq({{plural.camel}}.id, id))
    .returning();
  return changed;
}

export async function delete{{name.pascal}}(id: number): Promise<boolean> {
  const gone = await db.delete({{plural.camel}}).where(eq({{plural.camel}}.id, id)).returning({ id: {{plural.camel}}.id });
  return gone.length > 0;
}
