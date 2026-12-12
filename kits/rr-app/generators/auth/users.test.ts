import { expect, it } from "vitest";
import { checkCredentials, createUser, Credentials } from "~/models/users.server";

const sam = { email: "sam@example.com", password: "correct horse battery" };

it("makes an account once per email, and knows its password", async () => {
  const made = await createUser(sam);
  expect(made?.email).toBe("sam@example.com");
  expect(await createUser({ ...sam, password: "another password" })).toBeUndefined();
  expect(await checkCredentials(sam)).toEqual(made);
  expect(await checkCredentials({ ...sam, password: "wrong password!" })).toBeUndefined();
});

it("takes an email in any case, and refuses a short password", () => {
  expect(Credentials.parse({ ...sam, email: "Sam@Example.com" }).email).toBe("sam@example.com");
  expect(Credentials.safeParse({ ...sam, password: "short" }).success).toBe(false);
});
