import { describe, expect, it } from "vitest";
import {
  create{{name.pascal}},
  delete{{name.pascal}},
  get{{name.pascal}},
  list{{plural.pascal}},
  update{{name.pascal}},
  {{name.pascal}}Fields,
} from "~/models/{{plural}}.server";

describe("{{plural.words}}", () => {
  it("makes one, lists it, changes it and deletes it", async () => {
    const made = await create{{name.pascal}}({ title: "first" });
    expect((await list{{plural.pascal}}()).map((found) => found.id)).toContain(made.id);
    expect((await update{{name.pascal}}(made.id, { title: "changed" }))?.title).toBe("changed");
    expect((await get{{name.pascal}}(made.id))?.title).toBe("changed");
    expect(await delete{{name.pascal}}(made.id)).toBe(true);
    expect(await get{{name.pascal}}(made.id)).toBeUndefined();
  });

  it("refuses what it can't keep", () => {
    expect({{name.pascal}}Fields.safeParse({ title: "   " }).success).toBe(false);
  });
});
