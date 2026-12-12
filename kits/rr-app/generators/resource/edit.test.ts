import { expect, it } from "vitest";
import { create{{name.pascal}}, get{{name.pascal}} } from "~/models/{{plural}}.server";
import { action } from "~/routes/{{plural}}.$id_.edit";
import { formArgs } from "../support/args";

it("saves the change and shows it", async () => {
  const made = await create{{name.pascal}}({ title: "before" });
  const id = String(made.id);
  const result = await action(formArgs(`/{{plural}}/${id}/edit`, { title: "after" }, { id }));
  if (!(result instanceof Response)) throw new Error("expected a redirect");
  expect(result.headers.get("Location")).toBe(`/{{plural}}/${id}`);
  expect((await get{{name.pascal}}(made.id))?.title).toBe("after");
});

it("says what's wrong with what's sent", async () => {
  const made = await create{{name.pascal}}({ title: "kept" });
  const id = String(made.id);
  const result = await action(formArgs(`/{{plural}}/${id}/edit`, { title: "" }, { id }));
  if (result instanceof Response) throw new Error("expected the form back with errors");
  expect(result.init?.status).toBe(400);
});
