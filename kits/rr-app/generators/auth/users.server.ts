import { eq } from "drizzle-orm";
import { z } from "zod";
import { hashPassword, verifyPassword } from "~/auth/password.server";
import { db } from "~/db/client.server";
import { users } from "~/db/schema/users";

// What signing up or logging in takes: checked here, so every way in checks the same.
export const Credentials = z.object({
  email: z.email({ error: "Enter your email address." }).transform((email) => email.toLowerCase()),
  password: z.string().min(10, "Use at least 10 characters.").max(200, "Keep it under 200 characters."),
});
export type Credentials = z.infer<typeof Credentials>;

// Who's signed in, as pages may see them: never the password's hash.
export type SignedIn = { id: number; email: string };

// The new account, or undefined when the email has one already.
export async function createUser(input: Credentials): Promise<SignedIn | undefined> {
  const [made] = await db
    .insert(users)
    .values({ email: input.email, passwordHash: await hashPassword(input.password) })
    .onConflictDoNothing()
    .returning({ id: users.id, email: users.email });
  return made;
}

// The account these credentials are for, or undefined if they're wrong.
export async function checkCredentials(input: Credentials): Promise<SignedIn | undefined> {
  const [found] = await db.select().from(users).where(eq(users.email, input.email));
  if (!found || !(await verifyPassword(input.password, found.passwordHash))) return undefined;
  return { id: found.id, email: found.email };
}
