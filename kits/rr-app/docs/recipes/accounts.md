# Accounts: signing up, logging in, and data that's someone's own

`golem kit add auth` writes it all, tested: `users` and `sessions` tables, password
hashing (`node:crypto` scrypt), the session cookie, and `/signup`, `/login` and
`/logout`. Then:

1. **Its migration:** `npm run db:generate -- --name accounts`.
2. **Who's signed in, in the nav.** A loader in `app/root.tsx`, and the nav reads it:

   ```tsx
   import { Form, href, Link, useRouteLoaderData } from "react-router";
   import { signedIn } from "~/auth/session.server";

   export async function loader({ request }: Route.LoaderArgs) {
     const user = await signedIn(request);
     return { user: user ? { email: user.email } : null };
   }

   // in Layout (it also renders error pages, so the data may be missing):
   const user = useRouteLoaderData<typeof loader>("root")?.user;
   {user ? (
     <Form method="post" action={href("/logout")}>
       <button type="submit" className="text-muted hover:text-ink">Log out</button>
     </Form>
   ) : (
     <Link to={href("/login")} className="text-muted hover:text-ink">Log in</Link>
   )}
   ```

   Logging out is a form that posts, never a link: nothing logs someone out by visiting
   a URL.
3. **Pages that are someone's own** call `requireUser(request)` first, in the loader
   *and* the action: it sends anyone else to log in and back after.

   ```ts
   export async function loader({ request }: Route.LoaderArgs) {
     const user = await requireUser(request);
     return { lists: await listsFor(user.id) };
   }
   ```

4. **Data that's someone's own** has a `userId` column
   (`integer().notNull().references(() => users.id, { onDelete: "cascade" })`), and
   every model function takes the user's id and filters by it: `listsFor(userId)`,
   `getList(userId, id)`, `deleteList(userId, id)`. One that looks up a row by its id
   alone hands anyone anyone's data: a missing row and someone else's row are the same
   404.
5. **Tests.** Make the account with `createUser` and start its session with
   `startSession`; pass the cookie in the request:

   ```ts
   const user = await createUser({ email: "sam@example.com", password: "correct horse battery" });
   const cookie = `session=${await startSession(user!.id)}`;
   await loader(requestArgs("/lists", { headers: { Cookie: cookie } }));
   ```

   Test that someone else gets a 404 for a row that isn't theirs. The journey signs up
   through the form, as a person would.

Adding `userId` to a table that already has rows: give the column a default or let it
be null, then fill it in (the stack card's migrations section).
