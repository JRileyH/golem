# Long lists: pages of them

A list that can grow past a screen or two shows a page at a time, newest first, with
"Older" and "Newer" links. The page is in the URL (`?before=<id>`), so it can be shared
and the back button works.

Keyset paging, not offsets: it stays fast on big tables and doesn't skip or repeat rows
when one is added between pages.

```ts
// app/models/gadgets.server.ts
import { and, desc, lt } from "drizzle-orm";

export const PAGE = 20;

// A page of gadgets, newest first, before the gadget with that id (or from the newest).
export async function gadgetsPage(before?: number) {
  const rows = await db
    .select()
    .from(gadgets)
    .where(before ? lt(gadgets.id, before) : undefined)
    .orderBy(desc(gadgets.id))
    .limit(PAGE + 1);
  return { rows: rows.slice(0, PAGE), older: rows.length > PAGE ? rows[PAGE - 1]?.id : undefined };
}
```

The loader reads `before` from the URL with zod (`z.coerce.number().int().positive().optional()`),
so a bad value is the first page, not a crash. The page links to
`` `${href("/gadgets")}?before=${older}` `` when there's an `older`.

Test the model with `PAGE + 1` rows: the first page has `PAGE`, the second has one,
and nothing repeats.

Filtering or searching as well: put each filter in the URL too (`?q=`), with a
`<Form method="get">`, and keep them on the paging links.
