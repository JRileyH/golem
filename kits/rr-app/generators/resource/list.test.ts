import { expect, it } from "vitest";
import { create{{name.pascal}} } from "~/models/{{plural}}.server";
import { loader } from "~/routes/{{plural}}._index";
import { requestArgs } from "../support/args";

it("loads the {{plural.words}}", async () => {
  const made = await create{{name.pascal}}({ title: "kept" });
  const { {{plural.camel}} } = await loader(requestArgs("/{{plural}}", {}, {}));
  expect({{plural.camel}}.map((one) => one.id)).toContain(made.id);
});
