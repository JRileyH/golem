import { desc } from "drizzle-orm";
import { z } from "zod";
import { db } from "~/db/client.server";
import { type Note, notes } from "~/db/schema/notes";

// What a new note must be: checked here, so every way of adding one checks it the same.
export const NewNote = z.object({
  text: z.string().trim().min(1, "Write something first.").max(500, "Keep it under 500 characters."),
});
export type NewNote = z.infer<typeof NewNote>;

export async function listNotes(): Promise<Note[]> {
  return db.select().from(notes).orderBy(desc(notes.createdAt), desc(notes.id));
}

export async function addNote(input: NewNote): Promise<Note> {
  const [note] = await db.insert(notes).values({ text: input.text }).returning();
  if (!note) throw new Error("The note wasn't saved.");
  return note;
}
