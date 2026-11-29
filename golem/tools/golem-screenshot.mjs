#!/usr/bin/env node
// golem-screenshot <url> [out-dir] [options]: phone and desktop screenshots of a page, plus
// any console errors, page errors and failed requests. With --dark, each again in dark mode
// (prefers-color-scheme: dark); --cookie, --storage-state and --local-storage set what a page
// behind a sign-in, or a theme kept in localStorage, needs first. --help prints the usage.
// For workers (skills/browser.md).
import { mkdirSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { parseArgs } from "node:util";
import { chromium, devices } from "playwright";

const USAGE = `usage: golem-screenshot <url> [out-dir] [options]

Loads the page at phone (390x844) and desktop (1280x800) sizes, saves full-page
screenshots to out-dir ($TMPDIR/screens by default), and prints their paths and
any console errors, page errors and failed requests. Exits 1 if there were any.

options:
  --dark                      each size again in dark mode (prefers-color-scheme: dark)
  --cookie name=value         a cookie for the URL's site, set before the page loads
                              (repeatable): a sign-in's session cookie
  --storage-state <file>      start from a Playwright storageState JSON file (cookies
                              and localStorage), e.g. one a login script saved
  --local-storage key=value   a localStorage item, set before the page's own scripts
                              run (repeatable): a theme key, with or without --dark
  -h, --help                  print this and exit`;

function fail(message) {
  console.error(`golem-screenshot: ${message}\n\n${USAGE}`);
  process.exit(2);
}

// Strict: an unknown --flag is an error, never taken for the URL.
let values, positionals;
try {
  ({ values, positionals } = parseArgs({
    allowPositionals: true,
    options: {
      dark: { type: "boolean" },
      cookie: { type: "string", multiple: true, default: [] },
      "storage-state": { type: "string" },
      "local-storage": { type: "string", multiple: true, default: [] },
      help: { type: "boolean", short: "h" },
    },
  }));
} catch (e) {
  // Node's "Unknown option '--x'." goes on about '--', which no URL needs.
  fail(e.code === "ERR_PARSE_ARGS_UNKNOWN_OPTION" ? e.message.split(". ")[0] : e.message);
}
if (values.help) {
  console.log(USAGE);
  process.exit(0);
}
// $TMPDIR/screens by default: each job has its own TMPDIR, so workers side by side keep theirs apart.
const [url, outDir = join(tmpdir(), "screens")] = positionals;
if (!url) fail("no URL given");
if (positionals.length > 2) fail(`too many arguments: ${positionals.slice(2).join(" ")}`);
const target = URL.parse(url);
if (!target) fail(`not a URL: ${url}`);

// name=value, split at the first "=": a cookie's value can hold more.
const pairs = (flag) =>
  values[flag].map((item) => {
    const i = item.indexOf("=");
    if (i < 1) fail(`--${flag} takes name=value, not ${item}`);
    return [item.slice(0, i), item.slice(i + 1)];
  });
// For the URL's origin, path /: the cookie still goes along if the page redirects elsewhere on the site.
const cookies = pairs("cookie").map(([name, value]) => ({ name, value, url: target.origin }));
const items = pairs("local-storage");
let storageState;
if (values["storage-state"]) {
  try {
    storageState = JSON.parse(readFileSync(values["storage-state"], "utf8"));
  } catch (e) {
    fail(`can't read --storage-state: ${e.message}`);
  }
}
// Runs in each frame before its own scripts. A frame with no storage of its own (about:blank, a
// sandboxed iframe) throws: it has no theme to set.
const setItems = (items) => {
  try {
    for (const [key, value] of items) localStorage.setItem(key, value);
  } catch {}
};
mkdirSync(outDir, { recursive: true });

const sizes = [
  ["phone", { ...devices["iPhone 13"] }],
  ["desktop", { viewport: { width: 1280, height: 800 } }],
];
const schemes = values.dark ? ["light", "dark"] : ["light"];
const stamp = new Date().toISOString().replace(/[:.]/g, "-");
const browser = await chromium.launch();
let problems = 0;
for (const scheme of schemes) {
  for (const [name, options] of sizes) {
    // A context each, so each shot starts from the same cookies and storage.
    const context = await browser.newContext({ ...options, colorScheme: scheme, storageState });
    if (cookies.length) await context.addCookies(cookies);
    if (items.length) await context.addInitScript(setItems, items);
    const page = await context.newPage();
    const notes = [];
    page.on("console", (m) => m.type() === "error" && notes.push(`console error: ${m.text()}`));
    page.on("pageerror", (e) => notes.push(`page error: ${e.message}`));
    page.on("requestfailed", (r) => notes.push(`request failed: ${r.url()} (${r.failure()?.errorText})`));
    page.on("response", (r) => r.status() >= 400 && notes.push(`HTTP ${r.status()}: ${r.url()}`));
    try {
      const response = await page.goto(url, { waitUntil: "networkidle", timeout: 30000 });
      if (response && response.status() >= 400) notes.push(`page returned HTTP ${response.status()}`);
      await page.evaluate(() => document.fonts.ready);
    } catch (e) {
      notes.push(`could not load: ${e.message.split("\n")[0]}`);
    }
    const label = scheme === "dark" ? `${name}-dark` : name;
    const path = `${outDir}/${stamp}-${label}.png`;
    await page.screenshot({ path, fullPage: true });
    console.log(`${label}: ${path}`);
    for (const note of [...new Set(notes)]) console.log(`  ${note}`);
    problems += notes.length;
    await context.close();
  }
}
await browser.close();
console.log(problems ? `${problems} problem(s) found` : "no errors");
process.exit(problems ? 1 : 0);
