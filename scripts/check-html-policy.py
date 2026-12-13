#!/usr/bin/env python3
"""Fails when the built site would break its Content-Security-Policy.

The policy in static/_headers allows no inline styles, no scripts, no frames,
no forms, and subresources from the site's own origin only. A page that breaks
it does not fail to build: the browser silently drops the offending part. This
check makes that a build failure instead.

It reads every .html and .css file under public/ and reports:

  - style= attributes and <style> elements
  - inline event handlers (on*= attributes) and javascript: URLs
  - <script> elements other than <script type="application/ld+json"> data
  - <iframe>, <frame>, <object>, <embed>, <form>, <base>, <audio>, <video>
  - subresource URLs (images, stylesheets, icons, CSS url() and @import)
    that are not on the site's own origin, including data: URLs
  - collapsible admonitions (see ALLOWED_CSS_DATA_URLS)

Run ./build.sh first. Usage:

  scripts/check-html-policy.py [public-dir]
  scripts/check-html-policy.py --self-test

Standard library only.
"""

from __future__ import annotations

import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

# The site's own origin. Absolute URLs to it count as same-origin.
SITE_ORIGIN = "https://commitconfirm.com"

# Elements the policy leaves no use for. <style> and <script> are handled
# separately.
FORBIDDEN_ELEMENTS = {
    "iframe": "frames are blocked (default-src 'none')",
    "frame": "frames are blocked (default-src 'none')",
    "object": "plugins are blocked (default-src 'none')",
    "embed": "plugins are blocked (default-src 'none')",
    "form": "forms are blocked (form-action 'none')",
    "base": "<base> is blocked (base-uri 'none')",
    "audio": "media is blocked (default-src 'none')",
    "video": "media is blocked (default-src 'none')",
}

# <link rel> values that name another document and fetch nothing. A <link>
# whose rel values are all in this set may point anywhere.
NON_FETCHING_RELS = {"canonical", "alternate", "author", "license", "me", "next", "prev"}

# Attributes that make the browser fetch a subresource, by element.
URL_ATTRIBUTES = {
    "src": None,  # any element
    "poster": {"video"},
    "data": {"object"},
    "href": {"image", "use", "feimage"},  # SVG
    "xlink:href": {"image", "use", "feimage"},
}

# data: URLs that stylesheets may contain although img-src 'self' blocks them.
#
# hugo-admonitions draws the open/close marker of a collapsible admonition
# (<details class="admonition">) with a data: SVG mask. The browser only
# fetches it when a page has such an element, so the stylesheet is harmless as
# long as no page does; the HTML check below fails on collapsible admonitions.
# To use them, add "data:" to img-src in static/_headers and drop that check.
ALLOWED_CSS_DATA_URLS = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E"
    "%3Cpath d='M5.3 1.3 4 2.6 9.4 8 4 13.4l1.3 1.3L12 8z'/%3E%3C/svg%3E",
)

EVENT_HANDLER = re.compile(r"^on[a-z]+$")
CSS_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
CSS_URL = re.compile(r"""url\(\s*(?:"([^"]*)"|'([^']*)'|([^)]*?))\s*\)""", re.IGNORECASE)
CSS_IMPORT = re.compile(r"""@import\s+(?:"([^"]*)"|'([^']*)')""", re.IGNORECASE)


def is_same_origin(url: str) -> bool:
    """True for relative URLs and for absolute URLs on the site's origin."""
    url = url.strip()
    parts = urlsplit(url)
    if not parts.scheme and not parts.netloc:
        return True
    return f"{parts.scheme}://{parts.netloc}".lower() == SITE_ORIGIN


def srcset_urls(value: str) -> list[str]:
    """The URLs of a srcset attribute, without their width or density."""
    return [candidate.split()[0] for candidate in value.split(",") if candidate.strip()]


class PolicyParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.problems: list[tuple[int, str]] = []

    def report(self, message: str) -> None:
        self.problems.append((self.getpos()[0], message))

    def check_url(self, tag: str, attribute: str, url: str) -> None:
        if not is_same_origin(url):
            self.report(f"<{tag} {attribute}> loads from another origin: {url[:120]}")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_starttag(self, tag, attrs):
        attributes = {name: (value or "") for name, value in attrs}

        if tag == "style":
            self.report("<style> element (style-src allows linked files only)")
        elif tag == "script":
            script_type = attributes.get("type", "").strip().lower()
            if script_type != "application/ld+json" or "src" in attributes:
                self.report('<script> other than <script type="application/ld+json">')
        elif tag in FORBIDDEN_ELEMENTS:
            self.report(f"<{tag}> element: {FORBIDDEN_ELEMENTS[tag]}")
        elif tag == "details" and "admonition" in attributes.get("class", "").split():
            self.report(
                "collapsible admonition: its marker is a data: image, which img-src 'self' blocks"
            )

        for name, value in attributes.items():
            if name == "style":
                self.report(f"style= attribute on <{tag}>")
            elif EVENT_HANDLER.match(name):
                self.report(f"inline event handler {name}= on <{tag}>")
            elif name in ("href", "src", "action", "formaction", "xlink:href") and (
                value.strip().lower().startswith("javascript:")
            ):
                self.report(f"javascript: URL in {name}= on <{tag}>")

        for name, elements in URL_ATTRIBUTES.items():
            if name in attributes and (elements is None or tag in elements):
                self.check_url(tag, name, attributes[name])
        if "srcset" in attributes:
            for url in srcset_urls(attributes["srcset"]):
                self.check_url(tag, "srcset", url)
        if tag == "link" and "href" in attributes:
            rels = set(attributes.get("rel", "").lower().split())
            if not rels or not rels <= NON_FETCHING_RELS:
                self.check_url(tag, "href", attributes["href"])


def check_html(text: str) -> list[tuple[int, str]]:
    parser = PolicyParser()
    parser.feed(text)
    parser.close()
    return parser.problems


def check_css(text: str) -> list[tuple[int, str]]:
    problems = []
    text = CSS_COMMENT.sub(lambda match: "\n" * match.group(0).count("\n"), text)
    for pattern, what in ((CSS_URL, "url()"), (CSS_IMPORT, "@import")):
        for match in pattern.finditer(text):
            url = next(group for group in match.groups() if group is not None).strip()
            if url in ALLOWED_CSS_DATA_URLS or is_same_origin(url):
                continue
            line = text.count("\n", 0, match.start()) + 1
            problems.append((line, f"{what} loads from another origin: {url[:120]}"))
    return problems


def check_tree(root: Path) -> int:
    html_files = sorted(root.rglob("*.html"))
    css_files = sorted(root.rglob("*.css"))
    if not html_files:
        print(f"check-html-policy: no .html files under {root}; run ./build.sh first", file=sys.stderr)
        return 2

    count = 0
    for path, check in [(p, check_html) for p in html_files] + [(p, check_css) for p in css_files]:
        for line, message in check(path.read_text(encoding="utf-8")):
            print(f"{path}:{line}: {message}")
            count += 1

    checked = f"{len(html_files)} HTML and {len(css_files)} CSS files"
    if count:
        print(f"check-html-policy: {count} problem(s) in {checked}", file=sys.stderr)
        return 1
    print(f"check-html-policy: {checked} comply with the content security policy")
    return 0


# Each case: checker, input, and a fragment of the expected message, or None
# when the input must pass.
SELF_TEST_CASES = [
    (check_html, '<p class="a">text</p>', None),
    (check_html, "<pre>&lt;style&gt; &lt;script&gt; style=&quot;x&quot;</pre>", None),
    (check_html, '<script type="application/ld+json">{"a": "<b style=1>"}</script>', None),
    (check_html, '<img src="/a.png"><img src="a.png" srcset="a.png 1x, /b.png 2x">', None),
    (check_html, f'<img src="{SITE_ORIGIN}/a.png">', None),
    (check_html, '<link rel="canonical" href="https://example.com/">', None),
    (check_html, '<link rel="stylesheet" href="/css/site.css" integrity="sha256-x">', None),
    (check_html, '<a href="https://example.com/">out</a>', None),
    (check_html, '<svg viewBox="0 0 1 1"><path d="M0 0"/></svg>', None),
    (check_html, '<details><summary>plain</summary></details>', None),
    (check_html, '<p style="color:red">', "style= attribute"),
    (check_html, '<P STYLE="color:red">', "style= attribute"),
    (check_html, "<style>p{}</style>", "<style> element"),
    (check_html, '<iframe src="/x"></iframe>', "<iframe> element"),
    (check_html, '<form action="/x"></form>', "<form> element"),
    (check_html, '<base href="/">', "<base> element"),
    (check_html, '<video src="/a.mp4"></video>', "<video> element"),
    (check_html, '<a href="#" onclick="x()">', "inline event handler onclick="),
    (check_html, '<body onload=x()>', "inline event handler onload="),
    (check_html, '<a href="javascript:void(0)">', "javascript: URL"),
    (check_html, "<script>x()</script>", "<script> other than"),
    (check_html, '<script src="/a.js"></script>', "<script> other than"),
    (check_html, '<script type="application/ld+json" src="/a.json"></script>', "<script> other than"),
    (check_html, '<script type="module" src="https://static.cloudflareinsights.com/beacon.min.js"></script>', "<script> other than"),
    (check_html, '<img src="https://example.com/a.png">', "another origin"),
    (check_html, '<img src="//example.com/a.png">', "another origin"),
    (check_html, '<img src="http://commitconfirm.com/a.png">', "another origin"),
    (check_html, '<img src="data:image/png;base64,AAAA">', "another origin"),
    (check_html, '<img src="/a.png" srcset="https://example.com/b.png 2x">', "another origin"),
    (check_html, '<link rel="stylesheet" href="https://fonts.googleapis.com/css2">', "another origin"),
    (check_html, '<link rel="preconnect" href="https://fonts.gstatic.com">', "another origin"),
    (check_html, '<link href="https://example.com/x.css">', "another origin"),
    (check_html, '<svg><image href="https://example.com/a.png"/></svg>', "another origin"),
    (check_html, '<details class="admonition note"><summary>x</summary></details>', "collapsible admonition"),
    (check_css, "@font-face{src:url(/fonts/a.woff2)}p{background:url('a.png')}", None),
    (check_css, "/* url(https://example.com/a.png) */ p{color:red}", None),
    (check_css, f'a{{mask:url("{ALLOWED_CSS_DATA_URLS[0]}")}}', None),
    (check_css, "p{background:url(https://example.com/a.png)}", "another origin"),
    (check_css, 'p{background:url("data:image/png;base64,AAAA")}', "another origin"),
    (check_css, '@import "https://example.com/a.css";', "another origin"),
    (check_css, "@import url(//example.com/a.css);", "another origin"),
]


def self_test() -> int:
    failures = 0
    for check, text, expected in SELF_TEST_CASES:
        messages = [message for _, message in check(text)]
        if expected is None:
            passed = not messages
        else:
            passed = any(expected in message for message in messages)
        if not passed:
            failures += 1
            print(f"self-test failed: {text!r}: expected {expected!r}, got {messages!r}", file=sys.stderr)
    if failures:
        return 1
    print(f"check-html-policy: self-test passed ({len(SELF_TEST_CASES)} cases)")
    return 0


def main(arguments: list[str]) -> int:
    if arguments == ["--self-test"]:
        return self_test()
    if len(arguments) > 1 or (arguments and arguments[0].startswith("-")):
        print(__doc__, file=sys.stderr)
        return 2
    root = Path(arguments[0]) if arguments else Path(__file__).resolve().parent.parent / "public"
    return check_tree(root)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
