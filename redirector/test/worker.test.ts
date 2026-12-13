import { describe, expect, it } from "vitest";
import worker from "../src/index";

describe("the Worker", () => {
  it.each(["GET", "HEAD", "POST"])("answers %s with one 301 and no body", async (method) => {
    const response = worker.fetch(new Request("http://consentfactory.com/filler/feed/?x=1", { method }));
    expect(response.status).toBe(301);
    expect(response.headers.get("Location")).toBe("https://commitconfirm.com/filler/");
    expect(response.headers.get("Cache-Control")).toBe("public, max-age=86400");
    expect(await response.text()).toBe("");
  });
});
