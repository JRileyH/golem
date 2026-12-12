import { data, Form, href, Link, redirect, useNavigation } from "react-router";
import { z } from "zod";
import { signedIn, signIn } from "~/auth/session.server";
import { Button } from "~/components/ui/Button";
import { Field } from "~/components/ui/Field";
import { createUser, Credentials } from "~/models/users.server";
import type { Route } from "./+types/signup";

type Errors = { email?: string[] | undefined; password?: string[] | undefined };

export function meta() {
  return [{ title: "Sign up" }];
}

export async function loader({ request }: Route.LoaderArgs) {
  if (await signedIn(request)) throw redirect(href("/"));
  return {};
}

export async function action({ request }: Route.ActionArgs) {
  const form = await request.formData();
  const parsed = Credentials.safeParse({ email: form.get("email"), password: form.get("password") });
  if (!parsed.success) {
    const errors: Errors = z.flattenError(parsed.error).fieldErrors;
    return data({ errors }, { status: 400 });
  }
  const user = await createUser(parsed.data);
  if (!user) {
    const errors: Errors = { email: ["There's an account with that email already: log in instead."] };
    return data({ errors }, { status: 400 });
  }
  return signIn(user.id, href("/"));
}

export default function SignUpPage({ actionData }: Route.ComponentProps) {
  const saving = useNavigation().state === "submitting";
  return (
    <section className="mx-auto max-w-sm space-y-6">
      <h1 className="text-2xl font-semibold">Sign up</h1>
      <Form method="post" className="space-y-4">
        <Field label="Email" name="email" type="email" autoComplete="email" required error={actionData?.errors.email?.[0]} />
        <Field
          label="Password"
          name="password"
          type="password"
          autoComplete="new-password"
          minLength={10}
          required
          error={actionData?.errors.password?.[0]}
        />
        <Button type="submit" disabled={saving}>
          {saving ? "Signing up…" : "Sign up"}
        </Button>
      </Form>
      <p className="text-sm text-muted">
        Have an account?{" "}
        <Link to={href("/login")} className="font-medium text-brand hover:underline">
          Log in
        </Link>
      </p>
    </section>
  );
}
