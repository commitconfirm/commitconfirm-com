#!/usr/bin/env python3
"""Check converted posts against the nine-point "converted correctly" list.

    python3 tools/convert/verify.py EXPORT OUT [--public DIR] [--hugo-log FILE]

EXPORT is the private export folder, OUT is what convert.py wrote. Points 2,
8 and 9, and the built half of points 5 and 7, need a built site: pass
--public (and --hugo-log, the saved output of the build, for point 8). Without
them those checks are reported as skipped, never as passed.

The checks read the export again and work the expected values out on their
own, with regular expressions over the stored source, so they do not simply
repeat the converter's reasoning. The two things they share with it are the
paragraphing port (wpautop.py), which the checklist names, and the rules.

Exit status: 0 all checks that ran passed, 1 something failed, 2 could not run.
"""
import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timedelta
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import convert as conv    # noqa: E402  (the export reader only)
import media              # noqa: E402
import tags as tagmod     # noqa: E402
from rules import DEFAULT, youtube_watch_url  # noqa: E402
from wpautop import wpautop  # noqa: E402

UPLOADS = "/wp-content/uploads/"
POINTS = {
    1: "Front matter: title, date, url, migrated marker, mapped tags",
    2: "Visible text of the built page equals the source text",
    3: "Counts match the source (images, links, headings, list items, code blocks, blockquotes, captions)",
    4: "Code blocks are byte-identical to the decoded source; language is powershell or none",
    5: "Every image and upload link resolves to a file with the export's checksum",
    6: "No live reference to the old domain; no other forbidden string outside fenced code blocks",
    7: "Every #fragment link has a matching id",
    8: "Hugo builds with no warnings and internal links resolve",
    9: "Every old upload path exists in the built site",
}


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------- the source, read independently

PRE_RE = re.compile(r"<pre(\s[^>]*)?>(.*?)</pre>", re.S)
IMG_RE = re.compile(r"<img\b[^>]*>")
CAPTION_RE = re.compile(r"\[caption\b[^\]]*\](.*?)\[/caption\]", re.S)
UPLOAD_IN_URL_RE = re.compile(r"/wp-content/uploads/([^\"'\s>]+)")


def is_dropped(fragment, rules):
    return any(media.original_name(m) in rules.media_drop for m in UPLOAD_IN_URL_RE.findall(fragment))


def without_dropped(body, rules):
    """The source with the dropped images (and their captions and links) removed."""
    body = CAPTION_RE.sub(lambda m: "" if is_dropped(m.group(0), rules) else m.group(0), body)
    body = re.sub(r"<a\b[^>]*>\s*<img\b[^>]*>\s*</a>",
                  lambda m: "" if is_dropped(IMG_RE.search(m.group(0)).group(0), rules) else m.group(0), body)
    return IMG_RE.sub(lambda m: "" if is_dropped(m.group(0), rules) else m.group(0), body)


def strict_decode(text):
    """Decode &lt; &gt; &amp; exactly once. Any other entity is left alone, so
    a block that needed more than these three shows up as a mismatch."""
    return re.sub(r"&(lt|gt|amp);", lambda m: {"lt": "<", "gt": ">", "amp": "&"}[m.group(1)], text)


def source_code_blocks(body):
    blocks = []
    for attrs, inner in PRE_RE.findall(body):
        wrapped = re.fullmatch(r"\s*<code>(.*)</code>\s*", inner, re.S)
        lang = "powershell" if re.search(r"\blang:ps\b", attrs or "") else ""
        blocks.append((lang, strict_decode(wrapped.group(1) if wrapped else inner)))
    return blocks


def source_counts(body, rules):
    body = without_dropped(body, rules)
    prose = PRE_RE.sub("<pre></pre>", body)
    old = "|".join(re.escape(h) for h in rules.old_hosts) or "(?!)"
    wrappers = len(re.findall(
        r'<a\b[^>]*href="https?://(?:%s)/wp-content/uploads/[^"]*"[^>]*>\s*<img\b[^>]*>\s*</a>' % old, prose))
    counts = {
        "images": len(IMG_RE.findall(prose)),
        # Links that only wrap an image in its own file are redrawn by the
        # theme; embeds (iframe, gist, bare URL) each become one link.
        "links": len(re.findall(r"<a\b[^>]*\bhref=", prose)) - wrappers
        + len(re.findall(r"<iframe\b", prose)) + len(re.findall(r"<script\b", prose))
        + len(re.findall(r"(?m)^[ \t]*https?://[^\s<>\"]+[ \t]*$", prose)),
        "list items": len(re.findall(r"<li\b", prose)),
        "code blocks": len(re.findall(r"<pre\b", prose)),
        "blockquotes": len(re.findall(r"<blockquote\b", prose)),
        "captions": len(re.findall(r"\[caption\b", prose)),
    }
    for level in range(1, 7):
        counts["h%d" % level] = len(re.findall(r"<h%d\b" % level, prose))
    return counts


INLINE_TAGS = {"a", "strong", "b", "em", "i", "code", "span", "del", "s", "u", "abbr", "sup", "sub", "small"}


class TextExtractor(HTMLParser):
    """Visible text of an HTML fragment or page. `skip` decides, per start
    tag, whether an element's text is left out."""

    def __init__(self, skip=None):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skipping = []          # stack of tags being skipped
        self.skip = skip or (lambda tag, attrs: False)
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        # An id inside a skipped element is not the post's: it cannot satisfy a fragment.
        if attrs.get("id") and not self.skipping and not self.skip(tag, attrs):
            self.ids.add(attrs["id"])
        if tag in ("br", "img", "hr", "meta", "link", "input"):
            self.parts.append(" ")
            return
        if self.skipping or tag in ("script", "style", "head", "title") or self.skip(tag, attrs):
            self.skipping.append(tag)
            return
        if tag not in INLINE_TAGS:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if self.skipping:
            if tag in self.skipping:
                while self.skipping.pop() != tag:
                    pass
            return
        if tag not in INLINE_TAGS:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.skipping:
            self.parts.append(data)

    def text(self):
        return "".join(self.parts)


def skipped_in_page(tag, attrs, inline_gists=()):
    """True for the parts of a built post page that are not the post's text:
    the inlined gist with its link, and the legacy comments block that the
    template draws under the post (its text and ids belong to commenters)."""
    classes = attrs.get("class", "") or ""
    return ((tag == "a" and (attrs.get("href", "") or "").startswith("https://gist.github.com/"))
            or (tag == "code" and "language-" in classes and classes.replace("language-", "") in inline_gists)
            or (tag == "section" and "legacy-comments" in classes.split()))


TYPOGRAPHY = {
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "--", "\u2014": "---",
    "\u2026": "...", "\u00ab": "<<", "\u00bb": ">>", "\ufeff": "", "\u00a0": " ", "\u200b": "",
}


def squash(text):
    """Text with typographic substitutions undone and all whitespace removed.

    Hugo's Markdown renderer turns straight quotes, `--` and `...` into their
    typographic forms (as WordPress did on display), and the theme's link
    template puts whitespace inside every link, so neither can be compared
    literally.
    """
    for fancy, plain in TYPOGRAPHY.items():
        text = text.replace(fancy, plain)
    return re.sub(r"\s+", "", text)


def source_text(body, rules):
    body = without_dropped(body, rules).replace("\r\n", "\n")
    body = re.sub(r"\[caption\b[^\]]*\]|\[/caption\]", "", body)
    body = re.sub(r"<iframe\b[^>]*?/embed/([A-Za-z0-9_-]+)[^>]*>.*?</iframe>",
                  lambda m: youtube_watch_url(m.group(1)), body, flags=re.S)
    body = re.sub(r"<script\b[^>]*>.*?</script>", "", body, flags=re.S)
    if rules.github_old_owner and rules.github_repos:
        # A link to the old GitHub account that shows its own URL as the link
        # text is rewritten together with its text: an allowed difference.
        own_url = re.compile(
            r'''(<a\b[^>]*\bhref="(https?://(?:www\.)?github\.com/%s/((?:%s)(?:[/?#][^"]*)?))"[^>]*>)\s*\2\s*(</a>)''' % (
                re.escape(rules.github_old_owner), "|".join(re.escape(r) for r in sorted(rules.github_repos))),
            re.I)
        body = own_url.sub(lambda m: "%shttps://github.com/%s/%s%s" % (
            m.group(1), rules.github_new_owner, m.group(3), m.group(4)), body)
    extractor = TextExtractor()
    extractor.feed(wpautop(body))
    return extractor.text()


# ---------------------------------------------------------------- the Markdown, read independently

def split_front_matter(document):
    if not document.startswith("---\n"):
        return None, document
    end = document.find("\n---\n", 3)
    if end == -1:
        return None, document
    fields = {}
    for line in document[4:end].split("\n"):
        key, _, value = line.partition(": ")
        fields[key] = value
    return fields, document[end + 5:]


class MarkdownView:
    """Just enough Markdown reading to count what the converter writes."""

    SHORTCODE_RE = re.compile(r"\{\{< img (.*?) >\}\}")
    PARAM_RE = re.compile(r'(\w+)=(?:"([^"]*)"|`([^`]*)`)')
    DEST = r'(<[^>\n]*>|[^)\s]*)(?: "(?:[^"\\]|\\.)*")?'

    def __init__(self, body):
        self.fences = []            # (language, text)
        prose = []
        fence = None
        for line in body.split("\n"):
            if fence is None:
                opened = re.match(r"^( *)(`{3,})([A-Za-z0-9_+-]*)\s*$", line)
                if opened:
                    fence = [len(opened.group(1)), len(opened.group(2)), opened.group(3), []]
                    prose.append("")
                else:
                    prose.append(line)
                continue
            if re.match(r"^ *`{%d,}\s*$" % fence[1], line):
                self.fences.append((fence[2], "\n".join(fence[3])))
                fence = None
                continue
            indent = fence[0]
            fence[3].append(line[indent:] if line[:indent].strip() == "" else line.lstrip())
        self.unclosed_fence = fence is not None
        self.prose_lines = prose

        text = "\n".join(prose)
        self.shortcodes = []
        for found in self.SHORTCODE_RE.finditer(text):
            self.shortcodes.append({m.group(1): m.group(2) if m.group(2) is not None else m.group(3)
                                    for m in self.PARAM_RE.finditer(found.group(1))})
        captions = "\n".join(s.get("caption", "") for s in self.shortcodes)
        text = self.SHORTCODE_RE.sub("\x02", text) + "\n" + captions
        text = re.sub(r"\\[!-/:-@\[-`{-~]", "\x00", text)                       # backslash escapes
        text = re.sub(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", "\x01", text)       # code spans
        self.text = text

        self.md_images = [m.group(1).strip("<>") for m in re.finditer(r"!\[[^\]]*\]\(%s\)" % self.DEST, text)]
        self.raw_images = re.findall(r'<img\b[^>]*\bsrc="([^"]*)"', text)
        self.links = [m.group(1).strip("<>") for m in re.finditer(r"(?<!!)\[[^\]]*\]\(%s\)" % self.DEST, text)]
        self.links += re.findall(r'<a\b[^>]*\bhref="([^"]*)"', text)
        self.raw_urls = [m.group(1) for m in re.finditer(
            r'''<[A-Za-z][^<>]*?\s(?:href|src|srcset|poster|action|cite|data|background)=["']([^"']*)["']''', text)]
        self.md_links = [m.group(1).strip("<>") for m in re.finditer(r"(?<!!)\[[^\]]*\]\(%s\)" % self.DEST, text)]
        self.ids = set(re.findall(r"\{#([^}\s]+)\}\s*$", text, re.M)) | set(re.findall(r'\bid="([^"]+)"', text))

    def image_sources(self):
        return self.md_images + self.raw_images + [s["src"] for s in self.shortcodes if "src" in s]

    def url_values(self):
        """Every value the browser treats as a URL: link targets, image
        sources, shortcode src and link, and URL attributes of inline HTML."""
        urls = self.md_links + self.md_images + self.raw_urls
        for shortcode in self.shortcodes:
            urls += [shortcode[k] for k in ("src", "link") if k in shortcode]
        return urls

    def asset_urls(self):
        """Every URL that is fetched as a file: images, their enlarge links, upload links."""
        urls = self.image_sources() + [s["link"] for s in self.shortcodes if "link" in s]
        return urls + [u for u in self.links if UPLOADS in u]

    def counts(self, gist_fences):
        lines = self.prose_lines
        quotes = sum(1 for i, line in enumerate(lines)
                     if line.startswith(">") and (i == 0 or not lines[i - 1].startswith(">")))
        counts = {
            "images": len(self.image_sources()),
            "links": len(self.links),
            "list items": sum(1 for line in lines if re.match(r"^\s*(?:- |\d+\. |-$|\d+\.$)", line)),
            "code blocks": len(self.fences) - gist_fences,
            "blockquotes": quotes,
            "captions": sum(1 for s in self.shortcodes if "caption" in s),
        }
        for level in range(1, 7):
            counts["h%d" % level] = sum(1 for line in lines if re.match(r"^#{%d} " % level, line))
        return counts


# ---------------------------------------------------------------- built pages

class PageLinks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs, self.ids = [], set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.ids.add(attrs["id"])
        if tag == "a" and attrs.get("name"):
            self.ids.add(attrs["name"])
        for name in ("href", "src"):
            if attrs.get(name) and tag in ("a", "img", "link", "script", "source", "video", "audio"):
                self.refs.append(attrs[name])


def public_file(public, path):
    """The file a site path is served from, or None."""
    target = os.path.join(public, unquote(path).lstrip("/"))
    if os.path.isdir(target):
        target = os.path.join(target, "index.html")
    return target if os.path.isfile(target) else None


def check_internal_links(public, base_url):
    host = urlsplit(base_url).hostname
    pages = {}
    for root, _, files in os.walk(public):
        for name in files:
            if name.endswith(".html"):
                path = os.path.join(root, name)
                parser = PageLinks()
                with open(path, encoding="utf-8", errors="replace") as handle:
                    parser.feed(handle.read())
                pages[path] = parser
    problems = []
    for path, parser in sorted(pages.items()):
        page_url = "/" + os.path.relpath(path, public).replace(os.sep, "/")
        for ref in parser.refs:
            parts = urlsplit(ref)
            if parts.scheme in ("mailto", "tel", "data", "javascript"):
                continue
            if parts.scheme or parts.netloc:
                if parts.hostname != host:
                    continue
                target_path = parts.path or "/"
            elif not parts.path:
                target_path = page_url
            elif parts.path.startswith("/"):
                target_path = parts.path
            else:
                target_path = os.path.normpath(os.path.join(os.path.dirname(page_url), parts.path)).replace(os.sep, "/")
                if parts.path.endswith("/"):
                    target_path += "/"
            target = public_file(public, target_path)
            if target is None:
                problems.append("%s links to %s, which is not in the built site" % (page_url, ref))
            elif parts.fragment and target in pages and unquote(parts.fragment) not in pages[target].ids:
                problems.append("%s links to %s, but no element has that id" % (page_url, ref))
    return sorted(set(problems))


# ---------------------------------------------------------------- the nine points

class Results:
    def __init__(self):
        self.points = {n: {"pass": 0, "fail": 0, "skipped": "", "notes": [], "info": [], "failures": []} for n in POINTS}

    def record(self, point, subject, problems):
        entry = self.points[point]
        if problems:
            entry["fail"] += 1
            entry["failures"].extend((subject, p) for p in problems)
        else:
            entry["pass"] += 1

    def skip(self, point, why):
        self.points[point]["skipped"] = why

    def info(self, point, subject, text):
        self.points[point]["info"].append((subject, text))

    def note(self, point, text):
        self.points[point]["notes"].append(text)

    def failed(self):
        return any(p["fail"] for p in self.points.values())


def expected_tags(post, table):
    lookup = {(row["type"], row["old_slug"]): row["new_tag"] for row in table}
    return sorted({lookup.get(term, "") for term in post.terms} - {""})


def check_front_matter(post, fields, table):
    problems = []
    if fields is None:
        return ["no front matter"]

    def loaded(key):
        try:
            return json.loads(fields[key])
        except (KeyError, ValueError):
            problems.append("%s is missing or unreadable" % key)
            return None

    title, url, tags = loaded("title"), loaded("url"), loaded("tags")
    if title is not None and title != post.title:
        problems.append("title is %r, the source has %r" % (title, post.title))
    if url is not None and url != "/%s/" % post.slug:
        problems.append("url is %r" % url)
    if fields.get("migrated") != "true":
        problems.append("migrated marker is missing")
    fmt = "%Y-%m-%d %H:%M:%S"
    try:
        stamp = datetime.fromisoformat(fields.get("date", ""))
        if stamp.replace(tzinfo=None) != datetime.strptime(post.date, fmt):
            problems.append("date is %s, the source has %s" % (fields["date"], post.date))
        try:
            gmt = datetime.strptime(post.date_gmt, fmt)
            if stamp.utcoffset() is None or stamp.replace(tzinfo=None) - stamp.utcoffset() != gmt:
                problems.append("date %s is not the source's GMT time %s" % (fields["date"], post.date_gmt))
        except ValueError:
            pass
    except ValueError:
        problems.append("date is missing or unreadable")
    if tags is not None:
        mapped = expected_tags(post, table)
        if not tags:
            problems.append("no tags")
        elif mapped and tags != mapped:
            problems.append("tags are %s, the mapping table gives %s" % (tags, mapped))
        for tag in tags:
            if not tagmod.SLUG_RE.fullmatch(tag):
                problems.append("tag %r is not lowercase and hyphenated" % tag)
    return problems


def old_host_pattern(rules):
    return "|".join(re.escape(h) for h in sorted(
        {h[4:] if h.startswith("www.") else h for h in rules.old_hosts})) or "(?!)"


FORBIDDEN = [
    ("tracking-redirect host", lambda rules: "|".join(re.escape(h) for h in sorted(rules.tracking_hosts)) or "(?!)"),
    ("[caption", lambda rules: r"\[caption"),
    ("lang:", lambda rules: r"lang:"),
    ("decode:true", lambda rules: r"decode:true"),
    ("<script", lambda rules: r"<script"),
    ("<iframe", lambda rules: r"<iframe"),
    ("style=", lambda rules: r"style="),
    ("mce_", lambda rules: r"mce_"),
]


def check_forbidden(document, view, rules):
    """Point 6. Returns (problems, plain-text mentions of the old domain).

    The old domain is forbidden only as a live reference: a link target, an
    image or media source, any other URL attribute, or the front matter url.
    Naming it in prose, inline code, a code block, an image description or a
    caption is the author's text and is kept; those mentions are counted and
    reported as information.

    The other strings are forbidden everywhere outside fenced code blocks.
    The content of a fenced block is exempt, because point 4 requires it to
    be byte-identical to the source.
    """
    problems = []
    old = re.compile(old_host_pattern(rules), re.I)
    fields, _ = split_front_matter(document)
    urls = view.url_values() + ([fields["url"]] if fields and "url" in fields else [])
    live = 0
    for url in urls:
        hits = len(old.findall(url))
        if hits:
            live += hits
            problems.append("old site host in a live reference: %s" % url[:120])
    mentions = max(0, len(old.findall(document)) - live)

    fence = 0                   # length of the open fence, 0 when outside one
    for number, line in enumerate(document.split("\n"), 1):
        if fence:
            if re.match(r"^ *`{%d,}\s*$" % fence, line):
                fence = 0
            continue
        opened = re.match(r"^ *(`{3,})[A-Za-z0-9_+-]*\s*$", line)
        if opened:
            fence = len(opened.group(1))
        for label, pattern in FORBIDDEN:
            if re.search(pattern(rules), line, re.I):
                problems.append("%s on line %d: %s" % (label, number, line.strip()[:90]))
    for src in view.image_sources():
        if media.VARIANT_RE.search(src):
            problems.append("image source is a resized variant: %s" % src)
    for url in view.asset_urls():
        if url.startswith("http://"):
            problems.append("http:// asset URL: %s" % url)
    return problems, mentions


def check_assets(view, tree, export, rules, supplements, label):
    """Point 5 against one tree (the converter's static/ or the built public/)."""
    problems = []
    hot = {UPLOADS + rel: os.path.join(supplements or "", "hotlinked", os.path.basename(rel))
           for rel in rules.hotlinked.values()}
    for url in sorted(set(view.asset_urls())):
        if not url.startswith(UPLOADS):
            problems.append("asset is not under %s: %s" % (UPLOADS, url))
            continue
        rel = unquote(url[len(UPLOADS):])
        path = os.path.join(tree, "wp-content", "uploads", rel)
        if not os.path.isfile(path):
            problems.append("%s is not in %s" % (url, label))
            continue
        original = media.original_name(rel)
        source = hot.get(url) or os.path.join(export, "uploads", rel)
        same = os.path.isfile(source) and sha256_file(source) == sha256_file(path)
        if rel in rules.media_override or original in rules.media_override:
            if same:
                problems.append("%s must be an edited replacement but is the export's file" % url)
        elif rel in rules.media_strip_metadata or original in rules.media_strip_metadata:
            pass
        elif not os.path.isfile(source):
            problems.append("%s has no file in the export to compare with" % url)
        elif not same:
            problems.append("%s differs from the export's file" % url)
    return problems


def verify(export, out, rules=DEFAULT, public=None, hugo_log=None, supplements=None,
           base_url="https://commitconfirm.com"):
    results = Results()
    posts, _ = conv.read_wxr(conv.find_wxr(export), rules)
    with open(os.path.join(out, "tag-mapping.tsv"), encoding="utf-8") as handle:
        table = tagmod.read_table(handle.read())
    static = os.path.join(out, "static")
    inline_gists = {spec["lang"] for spec in rules.gists.values() if spec["mode"] == "inline"}

    written = set(os.listdir(os.path.join(out, "content", "posts")))
    expected = {p.slug + ".md" for p in posts}
    if written != expected:
        results.record(1, "(all posts)", ["post files differ from the migrating posts: %s" % sorted(written ^ expected)])

    for post in posts:
        path = os.path.join(out, "content", "posts", post.slug + ".md")
        if not os.path.isfile(path):
            for point in (1, 3, 4, 5, 6, 7):
                results.record(point, post.slug, ["no converted file"])
            continue
        with open(path, encoding="utf-8") as handle:
            document = handle.read()
        fields, body = split_front_matter(document)
        view = MarkdownView(body)

        results.record(1, post.slug, check_front_matter(post, fields, table))

        # 3: counts
        gist_fences = [f for f in view.fences if f[0] and f[0] in inline_gists]
        want, got = source_counts(post.body, rules), view.counts(len(gist_fences))
        problems = ["%s: source %d, converted %d" % (k, want[k], got[k]) for k in want if want[k] != got[k]]
        if view.unclosed_fence:
            problems.append("a code fence is never closed")
        results.record(3, post.slug, problems)

        # 4: code blocks
        problems = []
        source_blocks = source_code_blocks(post.body)
        mine = [f for f in view.fences if f not in gist_fences]
        if len(source_blocks) != len(mine):
            problems.append("source has %d code blocks, converted has %d" % (len(source_blocks), len(mine)))
        for index, (a, b) in enumerate(zip(source_blocks, mine), 1):
            if a[1] != b[1]:
                problems.append("code block %d differs from the decoded source" % index)
            if a[0] != b[0]:
                problems.append("code block %d is tagged %r, expected %r" % (index, b[0], a[0]))
        for lang, _ in view.fences:
            if lang not in ("", "powershell") and lang not in inline_gists:
                problems.append("code block language %r is neither powershell nor none" % lang)
        results.record(4, post.slug, problems)

        # 5: assets, against the converter's static tree and (if built) public/
        problems = check_assets(view, static, export, rules, supplements, "the converted static/ tree")
        if public:
            problems += check_assets(view, public, export, rules, supplements, "the built site")
        results.record(5, post.slug, problems)

        problems, mentions = check_forbidden(document, view, rules)
        results.record(6, post.slug, problems)
        if mentions:
            results.info(6, post.slug, "%d plain-text mention%s of the old domain (allowed)" % (
                mentions, "" if mentions == 1 else "s"))

        # 7: fragments, in the Markdown and (if built) in the page
        fragments = [u[1:] for u in view.links if u.startswith("#")]
        problems = ["#%s has no matching id in the Markdown" % f for f in fragments if f not in view.ids]
        page_path = public and public_file(public, "/%s/" % post.slug)
        page = None
        if public:
            if page_path is None:
                problems.append("no built page at /%s/" % post.slug)
            else:
                with open(page_path, encoding="utf-8", errors="replace") as handle:
                    page = handle.read()
                extractor = TextExtractor(lambda tag, attrs: skipped_in_page(tag, attrs, inline_gists))
                extractor.feed(page)
                problems += ["#%s has no matching id in the built page" % f
                             for f in fragments if f not in extractor.ids]
        results.record(7, post.slug, problems)

        # 2: visible text
        if public:
            if page is None:
                results.record(2, post.slug, ["no built page at /%s/" % post.slug])
            else:
                want_text, got_text = squash(source_text(post.body, rules)), squash(extractor.text())
                if want_text in got_text:
                    results.record(2, post.slug, [])
                else:
                    start = got_text.find(want_text[:24])
                    offset = 0
                    if start != -1:
                        while offset < len(want_text) and start + offset < len(got_text) \
                                and want_text[offset] == got_text[start + offset]:
                            offset += 1
                    results.record(2, post.slug, [
                        "text differs at character %d of %d: source has %r, page has %r" % (
                            offset, len(want_text), want_text[max(0, offset - 30):offset + 40],
                            got_text[max(0, start + offset - 30):start + offset + 40] if start != -1
                            else "(the post's opening words are not on the page)")])

    # No byte copy of a dropped or to-be-edited file, or of any of their size
    # variants (inventoried or not), may sit anywhere in the output.
    withheld = media.withheld_hashes(os.path.join(export, "uploads"), rules.media_drop | rules.media_override)
    leaks = ["%s in the converted static/ tree is the export's unedited %s" % pair
             for pair in media.find_withheld(static, withheld)]
    if public:
        leaks += ["%s in the built site is the export's unedited %s" % pair
                  for pair in media.find_withheld(public, withheld)]
    if leaks:
        results.record(5, "(media tree)", leaks)
    results.note(5, "no file in the output is a byte copy of a dropped or to-be-edited export file: %s" % (
        "FAILED" if leaks else "confirmed"))

    if not public:
        why = "needs a built site; pass --public DIR"
        results.skip(2, why)
        results.skip(8, why)
        results.skip(9, why)
        results.note(5, "checked against the converted static/ tree only; the built site was not checked")
        results.note(7, "checked in the Markdown only; the built pages were not checked")
    else:
        problems = []
        if hugo_log is None:
            results.note(8, "build output not given (--hugo-log), so warnings were not checked")
        else:
            with open(hugo_log, encoding="utf-8", errors="replace") as handle:
                problems += ["build output: " + line.strip() for line in handle
                             if re.search(r"\b(WARN|WARNING|ERROR)\b", line)]
        problems += check_internal_links(public, base_url)
        results.record(8, "(site)", problems)

        problems = []
        for rel, _ in sorted(conv.read_inventory(export).items()):
            dropped = media.original_name(rel) in rules.media_drop or rel in rules.media_drop
            present = os.path.isfile(os.path.join(public, "wp-content", "uploads", rel))
            if dropped and present:
                problems.append("dropped file is in the built site: %s%s" % (UPLOADS, rel))
            elif not dropped and not present:
                problems.append("old upload path is not in the built site: %s%s" % (UPLOADS, rel))
        results.record(9, "(site)", problems)
    return results


def print_results(results):
    for number, title in POINTS.items():
        entry = results.points[number]
        if entry["skipped"]:
            print("%d. SKIPPED  %s\n   %s" % (number, title, entry["skipped"]))
            continue
        status = "FAIL" if entry["fail"] else "PASS"
        print("%d. %s     %s\n   passed %d, failed %d" % (number, status, title, entry["pass"], entry["fail"]))
        for note in entry["notes"]:
            print("   note: " + note)
        for subject, text in entry["info"]:
            print("   info %s: %s" % (subject, text))
        for subject, problem in entry["failures"]:
            print("   FAIL %s: %s" % (subject, problem))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("export")
    parser.add_argument("out")
    parser.add_argument("--public", help="a built site (Hugo's public/ directory)")
    parser.add_argument("--hugo-log", help="saved output of the Hugo build, checked for warnings")
    parser.add_argument("--supplements", help="folder written by fetch_supplements.py (default: EXPORT/supplements)")
    parser.add_argument("--base-url", default="https://commitconfirm.com")
    parser.add_argument("--json", help="also write the results to this file")
    args = parser.parse_args(argv)
    export = os.path.expanduser(args.export)
    try:
        results = verify(export, os.path.expanduser(args.out), DEFAULT,
                         public=args.public and os.path.expanduser(args.public),
                         hugo_log=args.hugo_log and os.path.expanduser(args.hugo_log),
                         supplements=os.path.expanduser(args.supplements or os.path.join(export, "supplements")),
                         base_url=args.base_url)
    except (OSError, conv.ConversionError) as error:
        print("verify: " + str(error), file=sys.stderr)
        return 2
    print_results(results)
    if args.json:
        with open(os.path.expanduser(args.json), "w", encoding="utf-8") as handle:
            json.dump(results.points, handle, indent=2)
    return 1 if results.failed() else 0


if __name__ == "__main__":
    sys.exit(main())
