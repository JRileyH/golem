// npm run db:remake -- <name>: this branch's migrations, made again on top of main's.
//
// A migration on main is never edited. One only on this branch is this branch's to throw
// away: after catching up with main, this deletes the migration folders main doesn't have
// and generates one migration from the schema as it is now, so the branch ends with a
// single migration after main's last. Run it when `drizzle-kit check` says the branch's
// migrations clash with main's.
import { execFileSync } from "node:child_process";
import { readdirSync, rmSync } from "node:fs";
import { join } from "node:path";

const folder = "app/db/migrations";
const name = process.argv[2];
if (!name) throw new Error("Name the migration: npm run db:remake -- <what it does, like add-labels>");

function git(...args: string[]): string {
  return execFileSync("git", args, { encoding: "utf8" }).trim();
}

const main = ["origin/main", "main"].find((ref) => {
  try {
    git("rev-parse", "--verify", "--quiet", ref);
    return true;
  } catch {
    return false;
  }
});
if (!main) throw new Error("No main branch to compare with (origin/main or main).");

const onMain = new Set(
  git("ls-tree", "--name-only", `${main}:${folder}`)
    .split("\n")
    .filter(Boolean),
);
const ours = readdirSync(folder, { withFileTypes: true })
  .filter((entry) => entry.isDirectory() && !onMain.has(entry.name))
  .map((entry) => entry.name);

for (const stale of ours) {
  rmSync(join(folder, stale), { recursive: true });
  console.log(`removed ${stale} (only on this branch)`);
}
execFileSync("npx", ["drizzle-kit", "generate", "--name", name], { stdio: "inherit" });
