import { expect, it } from "vitest";
import { list{{plural.pascal}} } from "~/models/{{plural}}.server";
import { action } from "~/routes/{{plural}}.new";
import { formArgs } from "../support/args";

it("saves a {{name.words}} and shows it", async () => {
  const result = await action(formArgs("/{{plural}}/new", { title: "new one" }, {}));
  if (!(result instanceof Response)) throw new Error("expected a redirect");
  expect(result.status).toBe(302);
  const made = (await list{{plural.pascal}}()).find((one) => one.title === "new one");
  expect(result.headers.get("Location")).toBe(`/{{plural}}/${String(made?.id)}`);
});

it("says what's wrong with what's sent", async () => {
  const result = await action(formArgs("/{{plural}}/new", { title: "" }, {}));
  if (result instanceof Response) throw new Error("expected the form back with errors");
  expect(result.init?.status).toBe(400);
  expect(result.data.errors.title?.[0]).toBe("Give it a title.");
});
