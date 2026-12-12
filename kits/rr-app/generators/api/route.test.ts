import { expect, it } from "vitest";
import { action, loader } from "~/routes/{{path}}";
import { requestArgs } from "../support/args";

function post(body: string) {
  return requestArgs("{{path.example}}", { method: "POST", body, headers: { "Content-Type": "application/json" } }, {{path.params.json}});
}

it("answers", async () => {
  const response = await loader(requestArgs("{{path.example}}", {}, {{path.params.json}}));
  expect(response.status).toBe(200);
  // KIT-TODO: what it should answer with.
});

it("takes what's sent", async () => {
  const response = await action(post(JSON.stringify({ name: "something" })));
  expect(response.status).toBe(200);
});

it("refuses what it can't take", async () => {
  expect((await action(post("not json"))).status).toBe(400);
});
