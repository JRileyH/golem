import { expect, it } from "vitest";
import { listNotes } from "~/models/notes.server";
import { action } from "~/routes/notes.new";
import { formArgs } from "../support/args";

it("saves a note and goes back to the list", async () => {
  const result = await action(formArgs("/notes/new", { text: "remember this" }));
  if (!(result instanceof Response)) throw new Error("expected a redirect");
  expect(result.status).toBe(302);
  expect(result.headers.get("Location")).toBe("/notes");
  expect((await listNotes()).map((note) => note.text)).toContain("remember this");
});

it("says what's wrong with an empty note", async () => {
  const result = await action(formArgs("/notes/new", { text: "" }));
  if (result instanceof Response) throw new Error("expected the form back with errors");
  expect(result.init?.status).toBe(400);
  expect(result.data.errors.text?.[0]).toBe("Write something first.");
});
