import { href, Link } from "react-router";
import { Card } from "~/components/ui/Card";

// A {{name.words}} in a list. It draws what it's given: the list page's loader loads it.
export function {{name.pascal}}Item({ id, title }: { id: number; title: string }) {
  return (
    <Card>
      <Link to={href("/{{plural}}/:id", { id: String(id) })} className="font-medium hover:underline">
        {title}
      </Link>
    </Card>
  );
}
