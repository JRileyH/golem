import { expect, it } from "vitest";
import { addNote } from "~/models/notes.server";
import { loader } from "~/routes/notes._index";
import { requestArgs } from "../support/args";

it("loads the notes", async () => {
  await addNote({ text: "kept" });
  const { notes } = await loader(requestArgs("/notes"));
  expect(notes.map((note) => note.text)).toContain("kept");
});
