import type { Route } from "./+types/{{path}}";

export function meta() {
  return [{ title: "KIT-TODO: the page's title" }];
}

export async function loader(_: Route.LoaderArgs) {
  // KIT-TODO: load what the page shows through a model (app/models/), and return it in a plain object.
  return {};
}

export default function {{path.pascal}}Page(_: Route.ComponentProps) {
  return (
    <section className="space-y-6">
      <h1 className="text-2xl font-semibold">KIT-TODO: the page's title</h1>
      {/* KIT-TODO: draw what the loader loaded (`loaderData` in the props), with the components in app/components/. */}
    </section>
  );
}
