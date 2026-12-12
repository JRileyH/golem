import { createHash, randomBytes } from "node:crypto";
import { and, eq, gt } from "drizzle-orm";
import { db } from "~/db/client.server";
import { sessions } from "~/db/schema/sessions";
import { users } from "~/db/schema/users";

export const SESSION_DAYS = 30;

function hash(id: string): string {
  return createHash("sha256").update(id).digest("base64url");
}

// A new session for the account: the id its cookie holds.
export async function startSession(userId: number): Promise<string> {
  const id = randomBytes(32).toString("base64url");
  await db.insert(sessions).values({ idHash: hash(id), userId, expiresAt: new Date(Date.now() + SESSION_DAYS * 86_400_000) });
  return id;
}

// Who a session is for, while it lasts.
export async function sessionUser(id: string): Promise<{ id: number; email: string } | undefined> {
  const [found] = await db
    .select({ id: users.id, email: users.email })
    .from(sessions)
    .innerJoin(users, eq(sessions.userId, users.id))
    .where(and(eq(sessions.idHash, hash(id)), gt(sessions.expiresAt, new Date())));
  return found;
}

export async function endSession(id: string): Promise<void> {
  await db.delete(sessions).where(eq(sessions.idHash, hash(id)));
}
