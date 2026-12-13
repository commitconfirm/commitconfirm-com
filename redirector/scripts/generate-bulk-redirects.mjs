#!/usr/bin/env node
// Prints the Bulk Redirects fallback as a CSV for the dashboard import.
//
//   node scripts/generate-bulk-redirects.mjs [--out <file>]
//
// Built from redirect-map.json, the same table the Worker uses. The output is
// not committed; regenerate it when it is needed.

import { readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { bulkRows, toCsv } from "../src/bulk.ts";

const here = dirname(fileURLToPath(import.meta.url));
const map = JSON.parse(readFileSync(resolve(here, "..", "redirect-map.json"), "utf8"));
const { values: args } = parseArgs({ options: { out: { type: "string" } } });

const rows = bulkRows(map);
const csv = toCsv(rows);
if (args.out) {
  writeFileSync(resolve(args.out), csv);
  console.error(`Wrote ${rows.length} redirects to ${resolve(args.out)}`);
} else {
  process.stdout.write(csv);
}
