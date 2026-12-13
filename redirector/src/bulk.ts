/**
 * The same table as a Cloudflare Bulk Redirect List, the fallback if the
 * Worker's free request quota proves too small.
 *
 * Bulk Redirects has no patterns: a row matches one source path, or that path
 * and everything below it ("subpath matching"). Among subpath rows the most
 * specific path wins. See README.md for what this cannot express.
 */
import type { RedirectMap } from "./redirect";

export interface BulkRow {
  /** Host and path with no scheme, so the row matches http and https. */
  source_url: string;
  target_url: string;
  status_code: 301;
  preserve_query_string: false;
  include_subdomains: true;
  subpath_matching: true;
  /** True only where the rest of the path is carried over (the default rule). */
  preserve_path_suffix: boolean;
}

/** The apex; `include_subdomains` covers www. */
export const LEGACY_HOST = "consentfactory.com";

// Bulk Redirects cannot say "any year", so the years are listed. The old site
// has posts from 2014 to 2025 (content-model resolution, issue 12).
const ARCHIVE_YEARS = { first: 2014, last: 2025 };

// Bulk Redirects cannot match the sitemap pattern, so the names the old site
// served are listed.
const SITEMAPS = [
  "sitemap.xml",
  "sitemap_index.xml",
  "wp-sitemap.xml",
  "post-sitemap.xml",
  "page-sitemap.xml",
  "category-sitemap.xml",
  "post_tag-sitemap.xml",
  "author-sitemap.xml",
];

export function bulkRows(map: RedirectMap): BulkRow[] {
  const t = map.targets;
  const rows: BulkRow[] = [];
  const add = (path: string, target: string, preserve_path_suffix = false) =>
    rows.push({
      source_url: `${LEGACY_HOST}/${path}`,
      target_url: map.target_origin + target,
      status_code: 301,
      preserve_query_string: false,
      include_subdomains: true,
      subpath_matching: true,
      preserve_path_suffix,
    });

  // Default rule and home: the same path on the new site.
  add("", "/", true);

  for (const slug of map.posts) add(slug, `/${slug}/`);
  for (const [slug, target] of Object.entries(map.fixed)) add(slug, target);

  // Parentless attachment pages whose file migrated.
  for (const [slug, attachment] of Object.entries(map.attachments)) {
    if (attachment.migrated) add(slug, attachment.file);
  }

  add("feed", t.feed);
  for (const name of SITEMAPS) add(name, t.sitemap);
  add("robots.txt", t.robots);

  for (const taxonomy of ["category", "tag"] as const) {
    // Terms the table does not know.
    add(taxonomy, t.post_list);
    for (const [slug, tag] of Object.entries(map.terms[taxonomy])) {
      add(`${taxonomy}/${slug}`, tag ? `${t.tag_prefix}${tag}/` : t.post_list);
      // Term feeds take the default rule.
      add(`${taxonomy}/${slug}/feed`, `/${taxonomy}/${slug}/feed`, true);
    }
  }

  for (let year = ARCHIVE_YEARS.first; year <= ARCHIVE_YEARS.last; year++) add(String(year), t.post_list);
  add("page", t.post_list);
  add("author", t.post_list);

  return rows;
}

const bool = (value: boolean) => (value ? "TRUE" : "FALSE");

/**
 * The CSV the dashboard's Bulk Redirect List import accepts: no header row,
 * `<SOURCE_URL>,<TARGET_URL>,<STATUS_CODE>,<PRESERVE_QUERY_STRING>,<INCLUDE_SUBDOMAINS>,<SUBPATH_MATCHING>,<PRESERVE_PATH_SUFFIX>`.
 */
export function toCsv(rows: BulkRow[]): string {
  return rows
    .map((row) =>
      [
        row.source_url,
        row.target_url,
        row.status_code,
        bool(row.preserve_query_string),
        bool(row.include_subdomains),
        bool(row.subpath_matching),
        bool(row.preserve_path_suffix),
      ].join(","),
    )
    .join("\n")
    .concat("\n");
}
