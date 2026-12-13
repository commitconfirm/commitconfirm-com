import { describe, expect, it } from "vitest";
import mapJson from "../redirect-map.json";
import { LEGACY_HOST, bulkRows, toCsv, type BulkRow } from "../src/bulk";
import { redirect, type RedirectMap } from "../src/redirect";
import { ORIGINS, pathCases, withMappedTerms } from "./cases";

const committed: RedirectMap = mapJson;

/**
 * Cloudflare's documented matching for rows with subpath matching on: the row
 * whose source path is the longest prefix of the request path wins, and the
 * unmatched rest of the path is appended only if the row preserves it.
 */
function simulate(rows: BulkRow[], url: string): string | undefined {
  const { hostname, pathname } = new URL(url);
  if (hostname !== LEGACY_HOST && !hostname.endsWith(`.${LEGACY_HOST}`)) return undefined;
  const request = pathname.split("/").filter(Boolean);
  let best: { row: BulkRow; depth: number } | undefined;
  for (const row of rows) {
    const source = row.source_url.slice(LEGACY_HOST.length).split("/").filter(Boolean);
    if (source.length > request.length || source.some((segment, i) => segment !== request[i])) continue;
    if (!best || source.length > best.depth) best = { row, depth: source.length };
  }
  if (!best) return undefined;
  if (!best.row.preserve_path_suffix) return best.row.target_url;
  const matched = best.row.source_url.slice(LEGACY_HOST.length).replace(/\/$/, "");
  return best.row.target_url.replace(/\/$/, "") + pathname.slice(matched.length);
}

describe.each([
  ["the committed map", committed],
  ["a map with mapped terms and migrated attachments", withMappedTerms(committed)],
])("Bulk Redirects fallback, with %s", (_name, map) => {
  const rows = bulkRows(map);

  it("has one row per source URL, none with a scheme or query string", () => {
    const sources = rows.map((row) => row.source_url);
    expect(new Set(sources).size).toBe(sources.length);
    for (const source of sources) expect(source).toMatch(/^consentfactory\.com\/[A-Za-z0-9._/-]*$/);
  });

  it("agrees with the Worker on every generated case it can express", () => {
    let compared = 0;
    for (const c of pathCases(map)) {
      if (c.bulkDiffers) continue;
      for (const origin of ORIGINS) {
        for (const slash of ["", "/"]) {
          const url = origin + (c.path === "" ? "/" : c.path + slash);
          expect(simulate(rows, url), url).toBe(redirect(url, map).location);
          compared++;
        }
      }
    }
    expect(compared).toBeGreaterThan(3000);
  });

  it("writes the CSV the dashboard import accepts", () => {
    const lines = toCsv(rows).trimEnd().split("\n");
    expect(lines).toHaveLength(rows.length);
    expect(lines[0]).toBe("consentfactory.com/,https://commitconfirm.com/,301,FALSE,TRUE,TRUE,TRUE");
    for (const line of lines) {
      expect(line).toMatch(/^consentfactory\.com\/[^,"\s]*,https:\/\/commitconfirm\.com\/[^,"\s]*,301,FALSE,TRUE,TRUE,(TRUE|FALSE)$/);
    }
  });
});
