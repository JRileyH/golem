import { href, Link } from "react-router";
import { {{name.pascal}}Item } from "~/components/{{plural}}/{{name.pascal}}Item";
import { list{{plural.pascal}} } from "~/models/{{plural}}.server";
import type { Route } from "./+types/{{plural}}._index";

export function meta() {
  return [{ title: "{{plural.title}}" }];
}

export async function loader(_: Route.LoaderArgs) {
  return { {{plural.camel}}: await list{{plural.pascal}}() };
}

export default function {{plural.pascal}}Page({ loaderData }: Route.ComponentProps) {
  const { {{plural.camel}} } = loaderData;
  return (
    <section className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">{{plural.title}}</h1>
        <Link to={href("/{{plural}}/new")} className="rounded-ui bg-brand px-4 py-2 text-sm font-medium text-brand-ink">
          New {{name.words}}
        </Link>
      </div>
      {{{plural.camel}}.length === 0 ? (
        <p className="text-muted">No {{plural.words}} yet.</p>
      ) : (
        <ul className="space-y-3">
          {{{plural.camel}}.map((one) => (
            <li key={one.id}>
              <{{name.pascal}}Item id={one.id} title={one.title} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
