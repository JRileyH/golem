import { expect, it } from "vitest";
import { action } from "~/routes/logout";
import { formArgs } from "../support/args";

it("logs out and forgets the cookie", async () => {
  const result = await action(formArgs("/logout", {}));
  expect(result.headers.get("Location")).toBe("/");
  expect(result.headers.get("Set-Cookie")).toMatch(/^session=; Max-Age=0/);
});
