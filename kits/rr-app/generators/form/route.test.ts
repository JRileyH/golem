import { expect, it } from "vitest";
import { action } from "~/routes/{{path}}";
import { formArgs } from "../support/args";

it("saves what's sent", async () => {
  const result = await action(formArgs("{{path.example}}", { name: "something" }, {{path.params.json}}));
  if (!(result instanceof Response)) throw new Error("expected a redirect");
  expect(result.status).toBe(302);
  // KIT-TODO: check it was saved, through its model.
});

it("says what's wrong with what's sent", async () => {
  const result = await action(formArgs("{{path.example}}", { name: "" }, {{path.params.json}}));
  if (result instanceof Response) throw new Error("expected the form back with errors");
  expect(result.init?.status).toBe(400);
  expect(result.data.errors.name?.[0]).toBe("Fill this in.");
});
