import { expect, it } from "vitest";
import { loader } from "~/routes/healthz";
import { requestArgs } from "../support/args";

it("answers ok", async () => {
  const response = loader(requestArgs("/healthz"));
  expect(response.status).toBe(200);
  expect(await response.text()).toBe("ok");
});
