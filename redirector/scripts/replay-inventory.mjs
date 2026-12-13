#!/usr/bin/env node
// Replays a private URL inventory through the redirect function, locally.
//
//   node scripts/replay-inventory.mjs [--inventory <url-inventory.tsv>] [--list]
//
// The inventory is a TSV with a header row and the columns "url" and "class".
// It is private and never committed; nothing is sent anywhere. By default only
// counts are printed. --list also prints the URLs behind every flagged line.
//
// Each URL is tried as given and as all four scheme/host variants, with and
// without a query string; every variant must give the same Location.

import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { redirect } from "../src/redirect.ts";

const here = dirname(fileURLToPath(import.meta.url));
const map = JSON.parse(readFileSync(resolve(here, "..", "redirect-map.json"), "utf8"));

const { values: args } = parseArgs({
  options: { inventory: { type: "string" }, list: { type: "boolean", default: false } },
});
const file = resolve(
  args.inventory ??
    process.env.CONSENTFACTORY_URL_INVENTORY ??
    join(homedir(), "consentfactory-export", "2026-12-11", "public-inventory", "url-inventory.tsv"),
);

// The rules each inventory class is expected to land on under the contract.
const EXPECTED = {
  home: ["home"],
  "apex-redirect": ["home"],
  search: ["home"],
  post: ["post", "fixed"],
  "attachment-page": ["below-post", "below-fixed", "attachment-file"],
  "category-archive": ["term-mapped", "term-unmapped"],
  "tag-archive": ["term-mapped", "term-unmapped"],
  "date-archive-year": ["date-archive"],
  "date-archive-month": ["date-archive"],
  "home-pagination": ["home-pagination"],
  "author-archive": ["author"],
  sitemap: ["sitemap"],
  robots: ["robots"],
  // Only the three main feeds have a target; the others take the default or
  // follow their parent post.
  feed: ["feed", "default", "below-post", "below-fixed"],
  page: ["default"],
  "rest-api": ["default"],
  login: ["default"],
  "control-404": ["default"],
};

const ORIGINS = [
  "http://consentfactory.com",
  "https://consentfactory.com",
  "http://www.consentfactory.com",
  "https://www.consentfactory.com",
];

const [header, ...lines] = readFileSync(file, "utf8").split(/\r?\n/).filter(Boolean);
const columns = header.split("\t");
const urlColumn = columns.indexOf("url");
const classColumn = columns.indexOf("class");
if (urlColumn < 0 || classColumn < 0) throw new Error(`${file}: needs "url" and "class" columns`);

const byClass = new Map(); // class -> rule -> count
const byRule = new Map();
const unexpected = [];
const inconsistent = [];
const invalid = [];
// Attachment pages with no parent post: to their file, or the default.
const parentless = { file: 0, fileNotMigrated: 0, unknown: 0 };

for (const line of lines) {
  const cells = line.split("\t");
  const url = cells[urlColumn];
  const cls = cells[classColumn];
  const result = redirect(url, map);

  const { pathname } = new URL(url);
  for (const origin of ORIGINS) {
    for (const query of ["", "?utm_source=replay&p=1"]) {
      if (redirect(origin + pathname + query, map).location !== result.location) inconsistent.push(url);
    }
  }
  const location = new URL(result.location);
  if (result.status !== 301 || location.origin !== map.target_origin || location.search !== "") invalid.push(url);
  // One hop: the target must not itself be a path the rules would move again.
  if (redirect(ORIGINS[3] + location.pathname, map).location !== result.location) invalid.push(url);

  let expected = (EXPECTED[cls] ?? []).includes(result.rule);
  const segments = pathname.split("/").filter(Boolean);
  if (cls === "attachment-page" && segments.length === 1) {
    const attachment = map.attachments[segments[0].toLowerCase()];
    if (result.rule === "attachment-file") parentless.file++;
    else if (attachment && !attachment.migrated) parentless.fileNotMigrated++;
    else parentless.unknown++;
    // The default is the contract's answer when the file did not migrate.
    expected = result.rule === "attachment-file" || (result.rule === "default" && !!attachment && !attachment.migrated);
  }

  const rules = byClass.get(cls) ?? new Map();
  rules.set(result.rule, (rules.get(result.rule) ?? 0) + 1);
  byClass.set(cls, rules);
  byRule.set(result.rule, (byRule.get(result.rule) ?? 0) + 1);
  if (!expected) unexpected.push({ url, cls, rule: result.rule });
}

const pad = (text, width) => String(text).padEnd(width);
console.log(`Replayed ${lines.length} URLs from the inventory (x ${ORIGINS.length} scheme/host variants x 2 query variants).\n`);

console.log("By inventory class:");
for (const [cls, rules] of [...byClass].sort((a, b) => a[0].localeCompare(b[0]))) {
  const total = [...rules.values()].reduce((sum, count) => sum + count, 0);
  const detail = [...rules].map(([rule, count]) => `${rule} ${count}`).join(", ");
  console.log(`  ${pad(cls, 20)} ${pad(total, 4)} -> ${detail}`);
}

console.log("\nBy contract rule:");
for (const [rule, count] of [...byRule].sort((a, b) => b[1] - a[1])) console.log(`  ${pad(rule, 20)} ${count}`);

const parentlessTotal = parentless.file + parentless.fileNotMigrated + parentless.unknown;
console.log(`\nAttachment pages with no parent post: ${parentlessTotal}`);
console.log(`  to their media file (file migrated): ${parentless.file}`);
console.log(`  default, file is not among the migrated media: ${parentless.fileNotMigrated}`);
console.log(`  default, not in the map's attachment table: ${parentless.unknown}`);

console.log(`\nDefault rule (same path): ${byRule.get("default") ?? 0} of ${lines.length}`);
console.log(`Not a single 301 to a clean ${map.target_origin} URL: ${new Set(invalid).size}`);
console.log(`Variants that disagree with each other: ${new Set(inconsistent).size}`);
console.log(`Landed on a rule the contract does not name for their class: ${unexpected.length}`);
const groups = new Map();
for (const { cls, rule } of unexpected) groups.set(`${cls} -> ${rule}`, (groups.get(`${cls} -> ${rule}`) ?? 0) + 1);
for (const [group, count] of groups) console.log(`  ${group}: ${count}`);

if (args.list) {
  for (const [title, urls] of [
    ["Unexpected", unexpected.map((entry) => `${entry.url}  [${entry.cls} -> ${entry.rule}]`)],
    ["Invalid", [...new Set(invalid)]],
    ["Inconsistent", [...new Set(inconsistent)]],
  ]) {
    if (urls.length > 0) console.log(`\n${title}:\n  ${urls.join("\n  ")}`);
  }
}

process.exitCode = invalid.length > 0 || inconsistent.length > 0 ? 1 : 0;
