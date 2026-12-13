import { describe, expect, it } from "vitest";
import mapJson from "../redirect-map.json";
import { redirect, type RedirectMap } from "../src/redirect";
import { ORIGINS, QUERIES, pathCases, withMappedTerms } from "./cases";

const committed: RedirectMap = mapJson;
const TARGET = "https://commitconfirm.com";

function check(map: RedirectMap, url: string, expectedLocation: string) {
  const result = redirect(url, map);
  expect(result.status).toBe(301);
  expect(result.location).toBe(expectedLocation);
  // Exactly one hop: an https URL on the new host with no query string, whose
  // path the rules would leave alone if a legacy host were asked for it.
  const location = new URL(result.location!);
  expect(location.origin).toBe(TARGET);
  expect(location.search).toBe("");
  expect(redirect(`https://www.consentfactory.com${location.pathname}`, map).location).toBe(result.location);
}

describe.each([
  ["the committed map", committed],
  ["a map with mapped terms and migrated attachments", withMappedTerms(committed)],
])("every URL class, with %s", (_name, map) => {
  const rows = pathCases(map).flatMap((c) =>
    ORIGINS.flatMap((origin) =>
      ["", "/"].flatMap((slash) =>
        QUERIES.map((query) => {
          const path = c.path === "" ? slash : c.path + slash;
          const expected = c.expected === "same" ? path : c.expected;
          return { cls: c.cls, url: origin + path + query, expected: TARGET + (expected || "/") };
        }),
      ),
    ),
  );

  it.each(rows)("$cls: $url -> $expected", ({ url, expected }) => {
    check(map, url, expected);
  });
});

describe("the committed map", () => {
  it("has the posts, terms and fixed targets the contract counts", () => {
    expect(committed.posts).toHaveLength(43);
    expect(Object.keys(committed.terms.category)).toHaveLength(31);
    expect(Object.keys(committed.terms.tag)).toHaveLength(122);
    expect(committed.fixed).toEqual({ "move-to-commitconfirm-com": "/" });
    expect(committed.posts).not.toContain("move-to-commitconfirm-com");
    expect(Object.keys(committed.attachments)).toHaveLength(17);
  });

  it("lists parentless attachments by slug, each with an upload path and no clash with a post", () => {
    for (const [slug, attachment] of Object.entries(committed.attachments)) {
      expect(slug).toMatch(/^[a-z0-9_-]+$/);
      expect(attachment.file).toMatch(/^\/wp-content\/uploads\/\d{4}\/\d{2}\/[A-Za-z0-9._-]+$/);
      expect(committed.posts).not.toContain(slug);
      expect(committed.fixed).not.toHaveProperty(slug);
    }
  });

  it("sends a parentless attachment page to its file only when the file migrated", () => {
    const [slug, attachment] = Object.entries(committed.attachments)[0]!;
    const url = `http://consentfactory.com/${slug}/?x=1`;
    const migrated = { ...committed, attachments: { [slug]: { ...attachment, migrated: true } } };
    const not = { ...committed, attachments: { [slug]: { ...attachment, migrated: false } } };
    check(migrated, url, TARGET + attachment.file);
    expect(redirect(url, migrated).rule).toBe("attachment-file");
    check(not, url, `${TARGET}/${slug}/`);
    expect(redirect(url, not).rule).toBe("default");
  });

  it("sends a mapped term to its tag page", () => {
    const map = withMappedTerms(committed);
    const [slug, tag] = Object.entries(map.terms.tag).find(([, value]) => value)!;
    check(map, `https://www.consentfactory.com/tag/${slug}/`, `${TARGET}/tags/${tag}/`);
  });
});

describe("edge cases", () => {
  it.each([
    ["query-only search", "https://www.consentfactory.com/?s=test", "/"],
    ["query-only post id", "http://consentfactory.com/?p=123", "/"],
    ["upper-case post slug", "https://www.consentfactory.com/FILLER/", "/filler/"],
    ["upper-case feed", "https://www.consentfactory.com/Feed/", "/atom.xml"],
    ["doubled slashes", "https://www.consentfactory.com//filler//feed//", "/filler/"],
    ["fragment", "https://www.consentfactory.com/filler/#comments", "/filler/"],
    ["explicit port", "http://www.consentfactory.com:8080/filler", "/filler/"],
    ["preview host", "https://abc123-consentfactory-redirects.example.workers.dev/filler", "/filler/"],
    ["default keeps case", "https://www.consentfactory.com/wp-content/uploads/2022/07/ScreenShot.PNG", "/wp-content/uploads/2022/07/ScreenShot.PNG"],
    ["default keeps encoding", "https://www.consentfactory.com/a%20b/c%2Fd", "/a%20b/c%2Fd"],
    ["object keys are not slugs", "https://www.consentfactory.com/constructor/", "/constructor/"],
    ["object keys are not terms", "https://www.consentfactory.com/tag/__proto__/", "/posts/"],
  ])("%s: %s", (_name, url, expected) => {
    check(committed, url, TARGET + expected);
  });

  it("cannot be steered to another host", () => {
    for (const path of ["//evil.example/", "/\\evil.example/", "/%2F%2Fevil.example", "/https://evil.example/"]) {
      const { location } = redirect(`https://www.consentfactory.com${path}`, committed);
      expect(new URL(location!).origin).toBe(TARGET);
      expect(location!.startsWith(`${TARGET}/`)).toBe(true);
    }
  });
});

describe("loop guard", () => {
  const paths = ["/", "/filler/", "/filler/feed/", "/feed/", "/category/juniper/", "/2019/11/", "/no-such-page", "/?p=1"];
  const hosts = ["commitconfirm.com", "www.commitconfirm.com", "COMMITCONFIRM.com", "commitconfirm.com:8443"];
  const rows = hosts.flatMap((host) => ["http", "https"].flatMap((scheme) => paths.map((path) => `${scheme}://${host}${path}`)));

  it.each(rows)("does not redirect %s", (url) => {
    expect(redirect(url, committed)).toEqual({ status: 404, location: null, rule: "own-host" });
  });

  it.each([
    "https://blog.commitconfirm.com/filler",
    "https://commitconfirm.com.example/filler",
    "https://notcommitconfirm.com/filler",
  ])("still redirects the look-alike host %s", (url) => {
    check(committed, url, `${TARGET}/filler/`);
  });
});
