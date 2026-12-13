#!/usr/bin/env node
// Writes redirect-map.json, the one data file the Worker, the tests and the
// Bulk Redirects generator read.
//
//   node scripts/generate-map.mjs [--inventory <dir>] [--term-table <file>] [--terms-only]
//
// --inventory   Public inventory of the old site (posts.tsv, api/categories.json,
//               api/tags.json). Default: $CONSENTFACTORY_INVENTORY, else
//               ~/consentfactory-export/2026-12-11/public-inventory.
//               Only post slugs and term slugs are read from it.
// --term-table  Old-term to new-tag table: a TSV with the header
//               "taxonomy<TAB>slug<TAB>tag", taxonomy being "category" or "tag".
//               An empty tag means the term is dropped. Terms with no row stay
//               unmapped (null) and redirect to the post list.
// --terms-only  Keep everything in the existing redirect-map.json except the
//               tag each term maps to. Needs no inventory.
//
// Without --term-table, mappings already in redirect-map.json are kept.

import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

const here = dirname(fileURLToPath(import.meta.url));
const mapPath = resolve(here, "..", "redirect-map.json");

const { values: args } = parseArgs({
  options: {
    inventory: { type: "string" },
    "term-table": { type: "string" },
    "terms-only": { type: "boolean", default: false },
  },
});

const SLUG = /^[a-z0-9_-]+$/;
const TAXONOMIES = ["category", "tag"];

// Posts that do not migrate but have a decided target. Everything else that
// does not migrate takes the default rule and needs no entry.
const FIXED = { "move-to-commitconfirm-com": "/" };

function checkSlug(slug, what) {
  if (!SLUG.test(slug)) throw new Error(`Unexpected characters in ${what}: ${JSON.stringify(slug)}`);
  return slug;
}

function sortKeys(object) {
  return Object.fromEntries(Object.entries(object).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)));
}

function readTermTable(file) {
  const table = { category: {}, tag: {} };
  const [header, ...rows] = readFileSync(file, "utf8").split(/\r?\n/).filter((line) => line.trim() !== "");
  if (header !== "taxonomy\tslug\ttag") throw new Error(`${file}: expected header "taxonomy<TAB>slug<TAB>tag"`);
  for (const row of rows) {
    const [taxonomy, slug, tag = ""] = row.split("\t").map((cell) => cell.trim());
    if (!TAXONOMIES.includes(taxonomy)) throw new Error(`${file}: unknown taxonomy ${JSON.stringify(taxonomy)}`);
    checkSlug(slug, "term slug");
    table[taxonomy][slug] = tag === "" ? null : checkSlug(tag, "tag slug");
  }
  return table;
}

const previous = existsSync(mapPath) ? JSON.parse(readFileSync(mapPath, "utf8")) : null;

let posts;
let termSlugs;
if (args["terms-only"]) {
  if (!previous) throw new Error("--terms-only needs an existing redirect-map.json");
  posts = previous.posts;
  termSlugs = { category: Object.keys(previous.terms.category), tag: Object.keys(previous.terms.tag) };
} else {
  const inventory = resolve(
    args.inventory ??
      process.env.CONSENTFACTORY_INVENTORY ??
      join(homedir(), "consentfactory-export", "2026-12-11", "public-inventory"),
  );
  const [header, ...rows] = readFileSync(join(inventory, "posts.tsv"), "utf8").split(/\r?\n/).filter(Boolean);
  const slugColumn = header.split("\t").indexOf("slug");
  if (slugColumn < 0) throw new Error("posts.tsv has no slug column");
  posts = rows
    .map((row) => checkSlug(row.split("\t")[slugColumn], "post slug"))
    .filter((slug) => !Object.hasOwn(FIXED, slug));
  const slugsOf = (file) =>
    JSON.parse(readFileSync(join(inventory, "api", file), "utf8")).map((term) => checkSlug(term.slug, "term slug"));
  termSlugs = { category: slugsOf("categories.json"), tag: slugsOf("tags.json") };
}

const table = args["term-table"] ? readTermTable(resolve(args["term-table"])) : (previous?.terms ?? { category: {}, tag: {} });
const terms = {};
for (const taxonomy of TAXONOMIES) {
  const known = new Set(termSlugs[taxonomy]);
  const unknown = Object.keys(table[taxonomy] ?? {}).filter((slug) => !known.has(slug));
  if (args["term-table"] && unknown.length > 0) {
    throw new Error(`Term table has ${taxonomy} slugs the old site does not: ${unknown.join(", ")}`);
  }
  terms[taxonomy] = sortKeys(
    Object.fromEntries(termSlugs[taxonomy].map((slug) => [slug, table[taxonomy]?.[slug] ?? null])),
  );
}

const map = {
  target_origin: "https://commitconfirm.com",
  targets: {
    home: "/",
    post_list: "/posts/",
    feed: "/atom.xml",
    sitemap: "/sitemap.xml",
    robots: "/robots.txt",
    tag_prefix: "/tags/",
  },
  posts: [...new Set(posts)].sort(),
  fixed: sortKeys(FIXED),
  terms,
};

writeFileSync(mapPath, JSON.stringify(map, null, 2) + "\n");

const mapped = (taxonomy) => Object.values(terms[taxonomy]).filter(Boolean).length;
console.log(
  `Wrote ${mapPath}: ${map.posts.length} posts, ${Object.keys(map.fixed).length} fixed, ` +
    `${Object.keys(terms.category).length} categories (${mapped("category")} mapped), ` +
    `${Object.keys(terms.tag).length} tags (${mapped("tag")} mapped)`,
);
