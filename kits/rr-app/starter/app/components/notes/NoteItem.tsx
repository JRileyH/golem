import { Card } from "~/components/ui/Card";
import { formatWhen } from "~/lib/dates";

export function NoteItem({ text, createdAt }: { text: string; createdAt: Date }) {
  return (
    <Card>
      <p>{text}</p>
      <p className="mt-2 text-xs text-muted">{formatWhen(createdAt)}</p>
    </Card>
  );
}
