/**
 * The redirect contract for legacy consentfactory.com URLs, as a pure function.
 *
 * Every URL, whatever its scheme, host or query string, gets one 301 straight
 * to its final https://commitconfirm.com/... URL. Nothing here reads the scheme
 * or the query string, and the host only for the loop guard, so all four scheme/host variants (and the
 * workers.dev preview host) behave the same. The one exception is the new
 * site's own host, which is never redirected.
 */

export interface RedirectMap {
  /** Scheme and host every redirect points at. No trailing slash. */
  target_origin: string;
  /** Named targets used by the rules below. */
  targets: {
    home: string;
    post_list: string;
    feed: string;
    sitemap: string;
    robots: string;
    /** Prefix of a tag page; the page is `${tag_prefix}${tag}/`. */
    tag_prefix: string;
  };
  /** Slugs of the posts that migrate. Each lives at `/<slug>/` on the new site. */
  posts: string[];
  /** Legacy single-segment slugs with a hand-picked target path. */
  fixed: Record<string, string>;
  /**
   * Attachment pages with no parent post, by their single-segment slug. Each
   * redirects to its media file only if that file migrated; the others take
   * the default.
   */
  attachments: Record<string, { file: string; migrated: boolean }>;
  /**
   * Old term slug to new tag slug, per WordPress taxonomy. `null` means the
   * term has no tag on the new site and goes to the post list.
   */
  terms: {
    category: Record<string, string | null>;
    tag: Record<string, string | null>;
  };
}

/** Which row of the contract answered. Reported for tests and the replay. */
export type Rule =
  | "home"
  | "post"
  | "below-post"
  | "fixed"
  | "below-fixed"
  | "attachment-file"
  | "term-mapped"
  | "term-unmapped"
  | "feed"
  | "sitemap"
  | "robots"
  | "date-archive"
  | "home-pagination"
  | "author"
  | "default";

export interface Redirect {
  status: 301;
  location: string;
  rule: Rule;
}

/** The answer on the new site's own hosts, where a redirect would loop. */
export interface NotFound {
  status: 404;
  location: null;
  rule: "own-host";
}

const MAIN_FEEDS = new Set(["feed", "feed/atom", "feed/rdf", "feed/rss", "feed/rss2"]);

// sitemap.xml, sitemap_index.xml, wp-sitemap.xml, wp-sitemap-posts-post-1.xml,
// and Yoast child sitemaps such as post-sitemap.xml or post_tag-sitemap2.xml.
const SITEMAP =
  /^(?:sitemap(?:_index)?|wp-sitemap(?:-[a-z0-9_-]+)?|[a-z0-9_-]+-sitemap\d*)\.xml$/;

const YEAR = /^\d{4}$/;
const MONTH = /^(?:0[1-9]|1[0-2])$/;
const DAY = /^(?:0[1-9]|[12]\d|3[01])$/;
const NUMBER = /^\d+$/;

/** True for `page/N` at the end of a path, WordPress's pagination suffix. */
function isPagination(segments: string[]): boolean {
  return segments.length === 2 && segments[0] === "page" && NUMBER.test(segments[1]!);
}

function isDateArchive(segments: string[]): boolean {
  if (!YEAR.test(segments[0] ?? "")) return false;
  let rest = segments.slice(1);
  if (rest.length > 0 && MONTH.test(rest[0]!)) {
    rest = rest.slice(1);
    if (rest.length > 0 && DAY.test(rest[0]!)) rest = rest.slice(1);
  }
  return rest.length === 0 || isPagination(rest);
}

function classify(pathname: string, map: RedirectMap): { path: string; rule: Rule } {
  const t = map.targets;
  // Matching ignores case, empty segments and the trailing slash. The default
  // rule further down still echoes the path exactly as it was requested.
  const segments = pathname.toLowerCase().split("/").filter(Boolean);
  const first = segments[0];
  const joined = segments.join("/");

  if (first === undefined) return { path: t.home, rule: "home" };

  if (MAIN_FEEDS.has(joined)) return { path: t.feed, rule: "feed" };

  if (segments.length === 1) {
    if (first === "robots.txt") return { path: t.robots, rule: "robots" };
    if (SITEMAP.test(first)) return { path: t.sitemap, rule: "sitemap" };
  }

  // /category/<slug>/ and /tag/<slug>/, with or without /page/N/. Term feeds
  // and anything else below a term take the default.
  if ((first === "category" || first === "tag") && segments.length >= 2) {
    const rest = segments.slice(2);
    if (rest.length === 0 || isPagination(rest)) {
      const table = map.terms[first];
      const slug = segments[1]!;
      const tag = Object.hasOwn(table, slug) ? table[slug] : null;
      return tag
        ? { path: `${t.tag_prefix}${tag}/`, rule: "term-mapped" }
        : { path: t.post_list, rule: "term-unmapped" };
    }
    return { path: pathname, rule: "default" };
  }

  if (isDateArchive(segments)) return { path: t.post_list, rule: "date-archive" };

  if (isPagination(segments)) return { path: t.post_list, rule: "home-pagination" };

  // /author/..., except author feeds, which take the default.
  if (first === "author") {
    return segments.includes("feed")
      ? { path: pathname, rule: "default" }
      : { path: t.post_list, rule: "author" };
  }

  // A post, or anything below a post slug (attachment pages, /feed/, /embed/).
  if (Object.hasOwn(map.fixed, first)) {
    return { path: map.fixed[first]!, rule: segments.length === 1 ? "fixed" : "below-fixed" };
  }
  if (posts(map).has(first)) {
    return { path: `/${first}/`, rule: segments.length === 1 ? "post" : "below-post" };
  }

  // An attachment page with no parent post goes to its file, if that migrated.
  if (segments.length === 1 && Object.hasOwn(map.attachments, first)) {
    const attachment = map.attachments[first]!;
    if (attachment.migrated) return { path: attachment.file, rule: "attachment-file" };
  }

  // Default: the same path on the new site, which answers with its own 404
  // page (or with the file, for uploads that migrated to the same path).
  return { path: pathname, rule: "default" };
}

const postSets = new WeakMap<RedirectMap, Set<string>>();
function posts(map: RedirectMap): Set<string> {
  let set = postSets.get(map);
  if (!set) {
    set = new Set(map.posts);
    postSets.set(map, set);
  }
  return set;
}

/**
 * Where a legacy URL redirects to. Every host gets a 301 except the new
 * site's own (commitconfirm.com and www), which gets a 404.
 *
 * @param url an absolute URL (any scheme, host and query string)
 */
export function redirect(url: string | URL, map: RedirectMap): Redirect | NotFound {
  const { hostname, pathname } = new URL(url);

  // Loop guard. The Worker is only routed on the legacy hosts; if it is ever
  // reached on the new site's own host, redirecting there would never end.
  const own = new URL(map.target_origin).hostname;
  if (hostname === own || hostname === `www.${own}`) {
    return { status: 404, location: null, rule: "own-host" };
  }

  // URL.pathname always starts with "/", so the result stays on target_origin
  // whatever the path contains. The query string and fragment are dropped.
  const { path, rule } = classify(pathname, map);
  return { status: 301, location: map.target_origin + path, rule };
}
