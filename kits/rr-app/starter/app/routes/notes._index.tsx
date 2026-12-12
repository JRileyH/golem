import { href, Link } from "react-router";
import { NoteItem } from "~/components/notes/NoteItem";
import { listNotes } from "~/models/notes.server";
import type { Route } from "./+types/notes._index";

export function meta() {
  return [{ title: "Notes" }];
}

export async function loader(_: Route.LoaderArgs) {
  return { notes: await listNotes() };
}

export default function Notes({ loaderData }: Route.ComponentProps) {
  const { notes } = loaderData;
  return (
    <section className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Notes</h1>
        <Link to={href("/notes/new")} className="rounded-ui bg-brand px-4 py-2 text-sm font-medium text-brand-ink">
          New note
        </Link>
      </div>
      {notes.length === 0 ? (
        <p className="text-muted">No notes yet.</p>
      ) : (
        <ul className="space-y-3">
          {notes.map((note) => (
            <li key={note.id}>
              <NoteItem text={note.text} createdAt={note.createdAt} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
