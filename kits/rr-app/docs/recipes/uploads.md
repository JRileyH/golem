# Uploads: files people send

Files go in the data volume (`data/uploads/`, `/app/data/uploads` deployed), never in
`public/` (it's baked into the image) or in the database. The row keeps what the file
is: its stored name, its original name, its type and size.

```ts
// app/models/photos.server.ts
import { randomUUID } from "node:crypto";
import { mkdir, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";

const ROOT = join(dirname(process.env["DATABASE_PATH"] ?? "data/app.db"), "uploads");
export const MAX_BYTES = 5 * 1024 * 1024;
export const TYPES = new Map([["image/jpeg", "jpg"], ["image/png", "png"], ["image/webp", "webp"]]);

export async function savePhoto(file: File) {
  if (file.size > MAX_BYTES) return { error: "That's over 5 MB." };
  const ext = TYPES.get(file.type);
  if (!ext) return { error: "Send a JPEG, PNG or WebP image." };
  const stored = `${randomUUID()}.${ext}`;
  await mkdir(ROOT, { recursive: true });
  await writeFile(join(ROOT, stored), Buffer.from(await file.arrayBuffer()));
  // …then insert the row with `stored`, `file.name`, `file.type`, `file.size`.
}
```

- **The form** is `<Form method="post" encType="multipart/form-data">` with an
  `<input type="file" name="photo" accept="image/*">`. The action reads it with
  `(await request.formData()).get("photo")`, and checks it's a `File` with a size.
- **Serving it** is a resource route (`golem kit add api photos.$name`) that looks the
  row up by its stored name (so only files the app saved, never a path from the URL),
  then returns `new Response(await readFile(join(ROOT, row.stored)), { headers: {
  "Content-Type": row.type, "Cache-Control": "private, max-age=86400" } })`. Someone's
  own files check `requireUser` and the row's `userId` first.
- **Tests:** the model's on a `File` (`new File([bytes], "a.png", { type: "image/png" })`);
  tests run with an in-memory database, so `ROOT` is `uploads/` in the working folder:
  remove it in an `afterAll`.
- **Size:** the app's `mem_limit` is 256m; a file is held in memory once while it's
  saved, so keep `MAX_BYTES` small.
