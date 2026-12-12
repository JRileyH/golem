import { expect, it } from "vitest";
import { action } from "~/routes/signup";
import { formArgs } from "../support/args";

const fields = { email: "new@example.com", password: "correct horse battery" };

it("makes the account and signs it in", async () => {
  const result = await action(formArgs("/signup", fields));
  if (!(result instanceof Response)) throw new Error("expected a redirect");
  expect(result.headers.get("Location")).toBe("/");
  expect(result.headers.get("Set-Cookie")).toMatch(/^session=/);
});

it("says what's wrong", async () => {
  const short = await action(formArgs("/signup", { ...fields, email: "other@example.com", password: "short" }));
  if (short instanceof Response) throw new Error("expected the form back with errors");
  expect(short.data.errors.password?.[0]).toBe("Use at least 10 characters.");
  await action(formArgs("/signup", { ...fields, email: "taken@example.com" }));
  const taken = await action(formArgs("/signup", { ...fields, email: "taken@example.com" }));
  if (taken instanceof Response) throw new Error("expected the form back with errors");
  expect(taken.data.errors.email?.[0]).toMatch(/log in instead/);
});
