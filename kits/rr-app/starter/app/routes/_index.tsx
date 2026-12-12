import { href, Link } from "react-router";
import { site } from "~/lib/site";

export function meta() {
  return [{ title: site.name }, { name: "description", content: site.summary }];
}

export default function Home() {
  return (
    <section className="space-y-4">
      <h1 className="text-3xl font-semibold">{site.name}</h1>
      <p className="text-muted">{site.summary}</p>
      <Link to={href("/notes")} className="inline-block font-medium text-brand hover:underline">
        See the notes
      </Link>
    </section>
  );
}
