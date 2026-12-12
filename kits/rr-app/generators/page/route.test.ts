import { expect, it } from "vitest";
import { loader } from "~/routes/{{path}}";
import { requestArgs } from "../support/args";

it("loads what the page shows", async () => {
  // KIT-TODO: make what it shows (through its model) first, then check the loader has it.
  const loaded = await loader(requestArgs("{{path.example}}", {}, {{path.params.json}}));
  expect(loaded).toEqual({});
});
