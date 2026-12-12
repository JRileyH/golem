import { data, Form, href, redirect, useNavigation } from "react-router";
import { z } from "zod";
import { Button } from "~/components/ui/Button";
import { Field } from "~/components/ui/Field";
import { create{{name.pascal}}, {{name.pascal}}Fields } from "~/models/{{plural}}.server";
import type { Route } from "./+types/{{plural}}.new";

export function meta() {
  return [{ title: "New {{name.words}}" }];
}

export async function action({ request }: Route.ActionArgs) {
  const form = await request.formData();
  // KIT-TODO: each of its fields, from the form.
  const parsed = {{name.pascal}}Fields.safeParse({ title: form.get("title") });
  if (!parsed.success) {
    return data({ errors: z.flattenError(parsed.error).fieldErrors }, { status: 400 });
  }
  const made = await create{{name.pascal}}(parsed.data);
  return redirect(href("/{{plural}}/:id", { id: String(made.id) }));
}

export default function New{{name.pascal}}Page({ actionData }: Route.ComponentProps) {
  const saving = useNavigation().state === "submitting";
  return (
    <section className="space-y-6">
      <h1 className="text-2xl font-semibold">New {{name.words}}</h1>
      <Form method="post" className="space-y-4">
        {/* KIT-TODO: a field for each of its fields. */}
        <Field label="Title" name="title" required maxLength={200} error={actionData?.errors.title?.[0]} />
        <Button type="submit" disabled={saving}>
          {saving ? "Saving…" : "Save"}
        </Button>
      </Form>
    </section>
  );
}
