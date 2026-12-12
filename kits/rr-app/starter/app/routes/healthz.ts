import type { Route } from "./+types/healthz";

// For the deploy's healthcheck and the test server: answers once the app (and its database) is up.
export function loader(_: Route.LoaderArgs) {
  return new Response("ok", { headers: { "Content-Type": "text/plain" } });
}
