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
  // Exactly one hop: an https URL on the new host with no query string, and one
  // the rules would leave alone if they were ever applied to it.
  const location = new URL(result.location);
  expect(location.origin).toBe(TARGET);
  expect(location.search).toBe("");
  expect(redirect(result.location, map).location).toBe(result.location);
}

describe.each([
  ["the committed map", committed],
  ["a map with mapped terms", withMappedTerms(committed)],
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
      expect(new URL(location).origin).toBe(TARGET);
      expect(location.startsWith(`${TARGET}/`)).toBe(true);
    }
  });
});
