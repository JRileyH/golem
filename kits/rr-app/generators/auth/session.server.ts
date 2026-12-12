import { createCookie, href, redirect } from "react-router";
import { endSession, SESSION_DAYS, sessionUser, startSession } from "~/models/sessions.server";
import type { SignedIn } from "~/models/users.server";

// The session cookie holds a random id, unguessable on its own: nothing to sign.
const cookie = createCookie("session", {
  httpOnly: true,
  sameSite: "lax",
  path: "/",
  secure: process.env.NODE_ENV === "production",
  maxAge: SESSION_DAYS * 24 * 60 * 60,
});

async function sessionId(request: Request): Promise<string | undefined> {
  const value: unknown = await cookie.parse(request.headers.get("Cookie"));
  return typeof value === "string" && value ? value : undefined;
}

// Who's signed in, if anyone.
export async function signedIn(request: Request): Promise<SignedIn | undefined> {
  const id = await sessionId(request);
  return id ? sessionUser(id) : undefined;
}

// Who's signed in; anyone else goes to log in, and comes back here after.
export async function requireUser(request: Request): Promise<SignedIn> {
  const user = await signedIn(request);
  if (!user) {
    const url = new URL(request.url);
    throw redirect(`${href("/login")}?next=${encodeURIComponent(url.pathname + url.search)}`);
  }
  return user;
}

// Signed in as the account, then on to `next` (a path on this site only).
export async function signIn(userId: number, next: string | null): Promise<Response> {
  return redirect(safeNext(next), { headers: { "Set-Cookie": await cookie.serialize(await startSession(userId)) } });
}

export async function signOut(request: Request): Promise<Response> {
  const id = await sessionId(request);
  if (id) await endSession(id);
  return redirect(href("/"), { headers: { "Set-Cookie": await cookie.serialize("", { maxAge: 0 }) } });
}

// Only somewhere on this site: never on to another site after logging in.
export function safeNext(next: string | null): string {
  return next?.startsWith("/") && !next.startsWith("//") ? next : href("/");
}
