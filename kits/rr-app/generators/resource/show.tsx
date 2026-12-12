import { data, Form, href, Link, redirect } from "react-router";
import { Button } from "~/components/ui/Button";
import { delete{{name.pascal}}, get{{name.pascal}} } from "~/models/{{plural}}.server";
import type { Route } from "./+types/{{plural}}.$id";

export function meta() {
  return [{ title: "{{name.title}}" }];
}

export async function loader({ params }: Route.LoaderArgs) {
  const found = await get{{name.pascal}}(Number(params.id));
  if (!found) throw data("There's no such {{name.words}}.", { status: 404 });
  return { {{name.camel}}: found };
}

// Its one action: deleting it.
export async function action({ params }: Route.ActionArgs) {
  await delete{{name.pascal}}(Number(params.id));
  return redirect(href("/{{plural}}"));
}

export default function {{name.pascal}}Page({ loaderData }: Route.ComponentProps) {
  const { {{name.camel}} } = loaderData;
  return (
    <section className="space-y-6">
      <h1 className="text-2xl font-semibold">{{{name.camel}}.title}</h1>
      <div className="flex items-center gap-3">
        <Link
          to={href("/{{plural}}/:id/edit", { id: String({{name.camel}}.id) })}
          className="rounded-ui border border-line px-4 py-2 text-sm font-medium"
        >
          Edit
        </Link>
        <Form method="post">
          <Button type="submit" tone="plain">
            Delete
          </Button>
        </Form>
      </div>
    </section>
  );
}
