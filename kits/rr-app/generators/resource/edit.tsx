import { data, Form, href, redirect, useNavigation } from "react-router";
import { z } from "zod";
import { Button } from "~/components/ui/Button";
import { Field } from "~/components/ui/Field";
import { get{{name.pascal}}, update{{name.pascal}}, {{name.pascal}}Fields } from "~/models/{{plural}}.server";
import type { Route } from "./+types/{{plural}}.$id_.edit";

export function meta() {
  return [{ title: "Edit {{name.words}}" }];
}

export async function loader({ params }: Route.LoaderArgs) {
  const found = await get{{name.pascal}}(Number(params.id));
  if (!found) throw data("There's no such {{name.words}}.", { status: 404 });
  return { {{name.camel}}: found };
}

export async function action({ request, params }: Route.ActionArgs) {
  const form = await request.formData();
  // KIT-TODO: each of its fields, from the form.
  const parsed = {{name.pascal}}Fields.safeParse({ title: form.get("title") });
  if (!parsed.success) {
    return data({ errors: z.flattenError(parsed.error).fieldErrors }, { status: 400 });
  }
  const changed = await update{{name.pascal}}(Number(params.id), parsed.data);
  if (!changed) throw data("There's no such {{name.words}}.", { status: 404 });
  return redirect(href("/{{plural}}/:id", { id: String(changed.id) }));
}

export default function Edit{{name.pascal}}Page({ loaderData, actionData }: Route.ComponentProps) {
  const { {{name.camel}} } = loaderData;
  const saving = useNavigation().state === "submitting";
  return (
    <section className="space-y-6">
      <h1 className="text-2xl font-semibold">Edit {{name.words}}</h1>
      <Form method="post" className="space-y-4">
        {/* KIT-TODO: a field for each of its fields, filled in with what it has now. */}
        <Field
          label="Title"
          name="title"
          required
          maxLength={200}
          defaultValue={{{name.camel}}.title}
          error={actionData?.errors.title?.[0]}
        />
        <Button type="submit" disabled={saving}>
          {saving ? "Saving…" : "Save"}
        </Button>
      </Form>
    </section>
  );
}
