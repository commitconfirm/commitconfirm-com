/**
 * Test cases generated from a redirect map: for every class of legacy URL in
 * the contract, sample paths and the path each must redirect to.
 *
 * Expected targets are spelled out here, independently of src/redirect.ts.
 */
import type { RedirectMap } from "../src/redirect";

export interface PathCase {
  /** Contract class, for the test name. */
  cls: string;
  /** Legacy path with no trailing slash ("" is the home page). */
  path: string;
  /** Target path, or "same" for the default rule (the path as requested). */
  expected: string;
  /** The Bulk Redirects fallback answers this one differently; see README. */
  bulkDiffers?: true;
}

export const ORIGINS = [
  "http://consentfactory.com",
  "https://consentfactory.com",
  "http://www.consentfactory.com",
  "https://www.consentfactory.com",
] as const;

export const QUERIES = ["", "?utm_source=test&p=123"] as const;

export function pathCases(map: RedirectMap): PathCase[] {
  const cases: PathCase[] = [];
  const add = (cls: string, path: string, expected: string, bulkDiffers?: true) =>
    cases.push({ cls, path, expected, ...(bulkDiffers && { bulkDiffers }) });

  add("home", "", "/");

  for (const slug of map.posts) {
    add("post", `/${slug}`, `/${slug}/`);
    add("below a post: feed", `/${slug}/feed`, `/${slug}/`);
    add("below a post: embed", `/${slug}/embed`, `/${slug}/`);
    add("below a post: attachment page", `/${slug}/some-attachment-name`, `/${slug}/`);
    add("below a post: numbered attachment", `/${slug}/attachment/3560`, `/${slug}/`);
  }

  for (const [slug, target] of Object.entries(map.fixed)) {
    add("post with a fixed target", `/${slug}`, target);
    add("below a post with a fixed target", `/${slug}/feed`, target);
  }

  for (const [slug, attachment] of Object.entries(map.attachments)) {
    if (attachment.migrated) {
      add("parentless attachment page, file migrated", `/${slug}`, attachment.file);
    } else {
      add("parentless attachment page, file not migrated (default)", `/${slug}`, "same");
    }
    add("below a parentless attachment page (default)", `/${slug}/feed`, "same", attachment.migrated || undefined);
  }

  for (const taxonomy of ["category", "tag"] as const) {
    for (const [slug, tag] of Object.entries(map.terms[taxonomy])) {
      const target = tag ? `/tags/${tag}/` : "/posts/";
      add(`${taxonomy} archive`, `/${taxonomy}/${slug}`, target);
      add(`${taxonomy} pagination`, `/${taxonomy}/${slug}/page/2`, target);
      add(`${taxonomy} feed (default)`, `/${taxonomy}/${slug}/feed`, "same");
    }
    add(`${taxonomy} archive of an unknown term`, `/${taxonomy}/no-such-term`, "/posts/");
    add(`${taxonomy} with no term (default)`, `/${taxonomy}`, "same", true);
  }

  for (const feed of ["/feed", "/feed/atom", "/feed/rdf", "/feed/rss", "/feed/rss2"]) {
    add("main feed", feed, "/atom.xml");
  }
  add("comments feed (default)", "/comments/feed", "same");
  add("author feed (default)", "/author/example/feed", "same", true);

  for (const archive of ["/2014", "/2019", "/2019/11", "/2019/11/05", "/2019/page/2", "/2019/11/page/3"]) {
    add("date archive", archive, "/posts/");
  }
  add("date archive outside the old site's years", "/2031/01", "/posts/", true);
  add("year followed by something else (default)", "/2019/not-a-month", "same", true);

  for (const page of ["/page/2", "/page/6", "/page/10"]) add("home pagination", page, "/posts/");
  add("author archive", "/author/example", "/posts/");
  add("author archive pagination", "/author/example/page/2", "/posts/");

  for (const sitemap of [
    "/sitemap.xml",
    "/sitemap_index.xml",
    "/wp-sitemap.xml",
    "/post-sitemap.xml",
    "/page-sitemap.xml",
    "/category-sitemap.xml",
    "/post_tag-sitemap.xml",
    "/author-sitemap.xml",
  ]) {
    add("sitemap", sitemap, "/sitemap.xml");
  }
  add("sitemap matched by pattern", "/wp-sitemap-posts-post-1.xml", "/sitemap.xml", true);
  add("robots.txt", "/robots.txt", "/robots.txt");

  for (const path of [
    "/wp-admin",
    "/wp-admin/admin-ajax.php",
    "/wp-login.php",
    "/wp-json",
    "/wp-json/wp/v2/posts",
    "/xmlrpc.php",
    "/wp-includes/css/dist/block-library/style.min.css",
    "/cv",
    "/knowledge-base",
    "/no-such-page",
    "/no-such-page/below",
    "/main-sitemap.xsl",
    "/wp-content/uploads/2020/09/Example_File.png",
    "/wp-content/uploads/2020/09/Example_File-300x200.png",
    "/wp-content/uploads/2014/10/manual.pdf",
  ]) {
    add("default", path, "same");
  }

  return cases;
}

/**
 * A copy of the map with some terms mapped to tags, as the conversion build
 * will do, and some parentless attachments marked as migrated.
 */
export function withMappedTerms(map: RedirectMap): RedirectMap {
  const mapSome = (table: Record<string, string | null>) =>
    Object.fromEntries(Object.keys(table).map((slug, i) => [slug, i % 3 === 0 ? `new-${slug}` : null]));
  const attachments = Object.fromEntries(
    Object.entries(map.attachments).map(([slug, attachment], i) => [slug, { ...attachment, migrated: i % 2 === 0 }]),
  );
  return { ...map, attachments, terms: { category: mapSome(map.terms.category), tag: mapSome(map.terms.tag) } };
}
