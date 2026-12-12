import { signOut } from "~/auth/session.server";
import type { Route } from "./+types/logout";

// A form posts here to log out (`<Form method="post" action={href("/logout")}>`): never a link, so nothing logs you out by visiting a URL.
export async function action({ request }: Route.ActionArgs) {
  return signOut(request);
}
