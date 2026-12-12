import { z } from "zod";
import type { Route } from "./+types/{{path}}";

// KIT-TODO: what it accepts.
const Body = z.object({
  name: z.string().trim().min(1),
});

export async function loader(_: Route.LoaderArgs) {
  // KIT-TODO: what it answers with, through a model.
  return Response.json({ ok: true });
}

export async function action({ request }: Route.ActionArgs) {
  const parsed = Body.safeParse(await request.json().catch(() => null));
  if (!parsed.success) {
    return Response.json({ errors: z.flattenError(parsed.error).fieldErrors }, { status: 400 });
  }
  // KIT-TODO: do what it's for with parsed.data, through a model.
  return Response.json({ ok: true });
}
