import { describe, expect, it } from "vitest";
import { addNote, listNotes, NewNote } from "~/models/notes.server";

describe("notes", () => {
  it("lists the newest first", async () => {
    await addNote({ text: "first" });
    await addNote({ text: "second" });
    const texts = (await listNotes()).map((note) => note.text);
    expect(texts.indexOf("second")).toBeLessThan(texts.indexOf("first"));
  });

  it("refuses an empty note", () => {
    expect(NewNote.safeParse({ text: "   " }).success).toBe(false);
  });
});
