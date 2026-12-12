import { expect, it } from "vitest";
import { createUser } from "~/models/users.server";
import { action, loader } from "~/routes/login";
import { formArgs, requestArgs } from "../support/args";

const sam = { email: "sam@example.com", password: "correct horse battery" };

it("logs in, and goes on to where it was asked to", async () => {
  await createUser(sam);
  const result = await action(formArgs("/login", { ...sam, next: "/somewhere" }));
  if (!(result instanceof Response)) throw new Error("expected a redirect");
  expect(result.headers.get("Location")).toBe("/somewhere");
  expect(result.headers.get("Set-Cookie")).toMatch(/^session=/);
});

it("refuses a wrong password, and never goes on to another site", async () => {
  await createUser({ ...sam, email: "kim@example.com" });
  const wrong = await action(formArgs("/login", { email: "kim@example.com", password: "not the password", next: "/" }));
  if (wrong instanceof Response) throw new Error("expected the form back");
  expect(wrong.init?.status).toBe(400);
  expect(await loader(requestArgs("/login?next=//evil.example"))).toEqual({ next: "/" });
});
