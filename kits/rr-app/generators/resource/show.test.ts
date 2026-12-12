import { expect, it } from "vitest";
import { create{{name.pascal}}, get{{name.pascal}} } from "~/models/{{plural}}.server";
import { action, loader } from "~/routes/{{plural}}.$id";
import { formArgs, requestArgs } from "../support/args";

it("loads the {{name.words}}", async () => {
  const made = await create{{name.pascal}}({ title: "shown" });
  const id = String(made.id);
  const { {{name.camel}} } = await loader(requestArgs(`/{{plural}}/${id}`, {}, { id }));
  expect({{name.camel}}.title).toBe("shown");
});

it("is not found when there's no such {{name.words}}", async () => {
  await expect(loader(requestArgs("/{{plural}}/0", {}, { id: "0" }))).rejects.toMatchObject({ init: { status: 404 } });
});

it("deletes it", async () => {
  const made = await create{{name.pascal}}({ title: "gone" });
  const id = String(made.id);
  const result = await action(formArgs(`/{{plural}}/${id}`, {}, { id }));
  expect(result.headers.get("Location")).toBe("/{{plural}}");
  expect(await get{{name.pascal}}(made.id)).toBeUndefined();
});
