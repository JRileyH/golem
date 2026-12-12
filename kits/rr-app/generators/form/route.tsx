import { data, Form, href, redirect, useNavigation } from "react-router";
import { z } from "zod";
import { Button } from "~/components/ui/Button";
import { Field } from "~/components/ui/Field";
import type { Route } from "./+types/{{path}}";

// KIT-TODO: what the form accepts. If it saves through a model, use the model's schema instead, so every way in checks the same.
const Fields = z.object({
  name: z.string().trim().min(1, "Fill this in."),
});

export function meta() {
  return [{ title: "KIT-TODO: the page's title" }];
}

export async function action({ request }: Route.ActionArgs) {
  const form = await request.formData();
  const parsed = Fields.safeParse({ name: form.get("name") });
  if (!parsed.success) {
    return data({ errors: z.flattenError(parsed.error).fieldErrors }, { status: 400 });
  }
  // KIT-TODO: save parsed.data through a model, then go where the person expects next.
  return redirect(href("/"));
}

export default function {{path.pascal}}Page({ actionData }: Route.ComponentProps) {
  const saving = useNavigation().state === "submitting";
  return (
    <section className="space-y-6">
      <h1 className="text-2xl font-semibold">KIT-TODO: the page's title</h1>
      <Form method="post" className="space-y-4">
        <Field label="Name" name="name" required error={actionData?.errors.name?.[0]} />
        <Button type="submit" disabled={saving}>
          {saving ? "Saving…" : "Save"}
        </Button>
      </Form>
    </section>
  );
}
