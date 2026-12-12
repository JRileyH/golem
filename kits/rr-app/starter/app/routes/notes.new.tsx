import { data, Form, href, redirect, useNavigation } from "react-router";
import { z } from "zod";
import { Button } from "~/components/ui/Button";
import { Field } from "~/components/ui/Field";
import { addNote, NewNote } from "~/models/notes.server";
import type { Route } from "./+types/notes.new";

export function meta() {
  return [{ title: "New note" }];
}

export async function action({ request }: Route.ActionArgs) {
  const form = await request.formData();
  const parsed = NewNote.safeParse({ text: form.get("text") });
  if (!parsed.success) {
    return data({ errors: z.flattenError(parsed.error).fieldErrors }, { status: 400 });
  }
  await addNote(parsed.data);
  return redirect(href("/notes"));
}

export default function NewNotePage({ actionData }: Route.ComponentProps) {
  const saving = useNavigation().state === "submitting";
  return (
    <section className="space-y-6">
      <h1 className="text-2xl font-semibold">New note</h1>
      <Form method="post" className="space-y-4">
        <Field label="Note" name="text" required maxLength={500} error={actionData?.errors.text?.[0]} />
        <Button type="submit" disabled={saving}>
          {saving ? "Saving…" : "Save"}
        </Button>
      </Form>
    </section>
  );
}
