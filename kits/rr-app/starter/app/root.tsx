import type { ReactNode } from "react";
import { href, isRouteErrorResponse, Link, Links, Meta, Outlet, Scripts, ScrollRestoration } from "react-router";
import { site } from "~/lib/site";
import type { Route } from "./+types/root";
import "./app.css";

// The document every page shares, error pages too. golem's widget stays last in <body>.
export function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <head>
        <meta charSet="utf-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <Meta />
        <Links />
      </head>
      <body className="min-h-screen bg-page font-sans text-ink antialiased">
        <header className="border-b border-line">
          <nav className="mx-auto flex max-w-3xl items-center gap-6 px-4 py-3">
            <Link to={href("/")} className="font-semibold">
              {site.name}
            </Link>
            <Link to={href("/notes")} className="text-muted hover:text-ink">
              Notes
            </Link>
          </nav>
        </header>
        <main className="mx-auto max-w-3xl px-4 py-8">{children}</main>
        <ScrollRestoration />
        <Scripts />
        <script src="{{golem.widget}}" defer></script>
      </body>
    </html>
  );
}

export default function App() {
  return <Outlet />;
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  const notFound = isRouteErrorResponse(error) && error.status === 404;
  const title = notFound ? "Page not found" : "Something went wrong";
  const detail = notFound
    ? "There's nothing at this address."
    : isRouteErrorResponse(error)
      ? error.statusText
      : "The page couldn't be shown. Try again in a moment.";
  return (
    <section className="space-y-2">
      <h1 className="text-2xl font-semibold">{title}</h1>
      <p className="text-muted">{detail}</p>
    </section>
  );
}
