import { expect, it } from "vitest";
import { endSession, sessionUser, startSession } from "~/models/sessions.server";
import { createUser } from "~/models/users.server";

it("knows who a session is for until it ends", async () => {
  const user = await createUser({ email: "kit@example.com", password: "correct horse battery" });
  if (!user) throw new Error("expected an account");
  const id = await startSession(user.id);
  expect(await sessionUser(id)).toEqual(user);
  expect(await sessionUser("not-a-session")).toBeUndefined();
  await endSession(id);
  expect(await sessionUser(id)).toBeUndefined();
});
