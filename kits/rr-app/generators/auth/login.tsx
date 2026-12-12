import { data, Form, href, Link, redirect, useNavigation } from "react-router";
import { checkCredentials, Credentials } from "~/models/users.server";
import { safeNext, signedIn, signIn } from "~/auth/session.server";
import { Button } from "~/components/ui/Button";
import { Field } from "~/components/ui/Field";
import type { Route } from "./+types/login";

export function meta() {
  return [{ title: "Log in" }];
}

export async function loader({ request }: Route.LoaderArgs) {
  const next = new URL(request.url).searchParams.get("next");
  if (await signedIn(request)) throw redirect(safeNext(next));
  return { next: safeNext(next) };
}

export async function action({ request }: Route.ActionArgs) {
  const form = await request.formData();
  const next = form.get("next");
  const parsed = Credentials.safeParse({ email: form.get("email"), password: form.get("password") });
  const user = parsed.success ? await checkCredentials(parsed.data) : undefined;
  if (!user) return data({ error: "That email and password don't match an account." }, { status: 400 });
  return signIn(user.id, typeof next === "string" ? next : null);
}

export default function LogInPage({ loaderData, actionData }: Route.ComponentProps) {
  const saving = useNavigation().state === "submitting";
  return (
    <section className="mx-auto max-w-sm space-y-6">
      <h1 className="text-2xl font-semibold">Log in</h1>
      <Form method="post" className="space-y-4">
        <input type="hidden" name="next" value={loaderData.next} />
        <Field label="Email" name="email" type="email" autoComplete="email" required />
        <Field label="Password" name="password" type="password" autoComplete="current-password" required error={actionData?.error} />
        <Button type="submit" disabled={saving}>
          {saving ? "Logging in…" : "Log in"}
        </Button>
      </Form>
      <p className="text-sm text-muted">
        New here?{" "}
        <Link to={href("/signup")} className="font-medium text-brand hover:underline">
          Sign up
        </Link>
      </p>
    </section>
  );
}
