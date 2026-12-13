"""Turn one post's WordPress HTML into Markdown for Hugo.

The steps, in order:

1. prepare(): lift <pre> blocks out, replace the embeds (iframe, gist script,
   bare URL on its own line) and turn [caption] into a <figure>.
2. wpautop(): add the paragraphs and line breaks WordPress added on display.
3. parse(): build a small tree, refusing any tag this converter does not know.
4. Renderer: write Markdown, keeping only the decided inline HTML.

Anything unexpected raises ConversionError. This is a one-off converter for a
known, small source; an unknown construct should stop the run, not be guessed.
"""
import html
import re
import unicodedata
from html.parser import HTMLParser

from wpautop import wpautop
from rules import youtube_watch_url


class ConversionError(Exception):
    pass


# ---------------------------------------------------------------- prepare

PRE_RE = re.compile(r"<pre(\s[^>]*)?>(.*?)</pre>", re.S)
CAPTION_RE = re.compile(r"\[caption\b([^\]]*)\](.*?)\[/caption\]", re.S)
BOOKMARK_RE = re.compile(r'<span\b[^>]*data-mce-type="bookmark"[^>]*>(?:(?!<span\b).)*?</span>', re.S)
IFRAME_RE = re.compile(
    r'(?:<div\s+style="[^"]*">\s*)?<iframe\b([^>]*)>(.*?)</iframe>(?:\s*</div>)?', re.S)
SCRIPT_RE = re.compile(r"<script\b([^>]*)>(.*?)</script>", re.S)
GIST_SRC_RE = re.compile(r'src="https://gist\.github\.com/[^/"]+/([0-9a-f]+)\.js"')
YOUTUBE_RE = re.compile(r'src="https?://(?:www\.)?youtube(?:-nocookie)?\.com/embed/([A-Za-z0-9_-]+)[^"]*"')
BARE_URL_RE = re.compile(r'^([ \t]*)(https?://[^\s<>"]+)([ \t]*)$', re.M)
OTHER_SHORTCODE_RE = re.compile(
    r"\[/?(caption|gallery|embed|video|audio|playlist|sourcecode|code|crayon)\b")


def code_from_pre(attrs, inner):
    """Return (language, text) for one <pre> block.

    The text is the block's content with entities decoded exactly once.
    """
    cls = re.search(r'class="([^"]*)"', attrs or "")
    lang = ""
    if cls:
        for token in cls.group(1).split():
            if token.startswith("lang:"):
                lang = {"ps": "powershell", "default": ""}.get(token[5:])
                if lang is None:
                    raise ConversionError("unknown code language %r" % token)
    wrapped = re.fullmatch(r"\s*<code>(.*)</code>\s*", inner, re.S)
    if wrapped:
        inner = wrapped.group(1)
    if re.search(r"</?[A-Za-z][^>]*>", inner):
        raise ConversionError("markup inside a <pre> block: %r" % inner[:60])
    return lang, html.unescape(inner)


def prepare(body, pres):
    """Rewrite the stored source into plain HTML that wpautop can take.

    `pres` collects (language, text) for each <pre>, in order.
    """
    def lift_pre(m):
        pres.append(code_from_pre(m.group(1), m.group(2)))
        return '<pre data-n="%d"></pre>' % (len(pres) - 1)

    body = body.replace("\r\n", "\n").replace("\r", "\n")
    body = PRE_RE.sub(lift_pre, body)

    # TinyMCE selection bookmarks are editor residue.
    while BOOKMARK_RE.search(body):
        body = BOOKMARK_RE.sub("", body)
    body = body.replace("﻿", "")

    def iframe(m):
        video = YOUTUBE_RE.search(m.group(1))
        if not video or m.group(2).strip():
            raise ConversionError("iframe that is not a plain YouTube embed")
        url = youtube_watch_url(video.group(1))
        return '\n\n<a href="%s">%s</a>\n\n' % (url, url)

    body = IFRAME_RE.sub(iframe, body)

    def script(m):
        gist = GIST_SRC_RE.search(m.group(1))
        if not gist or m.group(2).strip():
            raise ConversionError("script that is not a gist embed")
        return '<div data-gist="%s"></div>' % gist.group(1)

    body = SCRIPT_RE.sub(script, body)
    body = CAPTION_RE.sub(lambda m: "<figure>%s</figure>" % m.group(2), body)
    leftover = OTHER_SHORTCODE_RE.search(body)
    if leftover:
        raise ConversionError("unhandled shortcode %r" % leftover.group(0))

    # A URL alone on a line was an oEmbed; it becomes an ordinary link.
    body = BARE_URL_RE.sub(lambda m: '%s<a href="%s">%s</a>%s' % (
        m.group(1), html.escape(m.group(2)), m.group(2), m.group(3)), body)
    return body


# ---------------------------------------------------------------- tree

VOID = {"br", "img", "hr"}
BLOCK = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "pre",
         "blockquote", "figure", "div", "hr"}
INLINE = {"a", "strong", "b", "em", "i", "code", "span", "del", "s", "strike", "br", "img"}
ALLOWED_ATTRS = {
    "a": {"href", "title", "target", "rel", "data-auth"},
    "img": {"src", "alt", "title", "class", "width", "height"},
    "span": {"id", "style"},
    "p": {"id", "style"},
    "pre": {"data-n"},
    "div": {"data-gist"},
    "h1": {"id"}, "h2": {"id"}, "h3": {"id"}, "h4": {"id"}, "h5": {"id"}, "h6": {"id"},
}


class Node:
    def __init__(self, tag, attrs=None, text=None):
        self.tag = tag            # None for a text node
        self.attrs = attrs or {}
        self.text = text
        self.children = []

    def __repr__(self):
        return "Text(%r)" % self.text if self.tag is None else "<%s %r>" % (self.tag, self.children)


class _TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        if tag not in BLOCK and tag not in INLINE:
            raise ConversionError("unknown tag <%s>" % tag)
        attrs = {k: (v if v is not None else "") for k, v in attrs}
        extra = set(attrs) - ALLOWED_ATTRS.get(tag, set())
        if extra:
            raise ConversionError("unknown attribute %s on <%s>" % (sorted(extra), tag))
        if tag == "p" and self.stack[-1].tag == "p":
            self.stack.pop()
        node = Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.stack.pop()

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if self.stack[-1].tag != tag:
            raise ConversionError("</%s> closes <%s>" % (tag, self.stack[-1].tag))
        self.stack.pop()

    def handle_data(self, data):
        self.stack[-1].children.append(Node(None, text=data))

    def handle_comment(self, data):
        raise ConversionError("HTML comment in content: %r" % data[:40])


def parse(markup):
    builder = _TreeBuilder()
    builder.feed(markup)
    builder.close()
    if len(builder.stack) != 1:
        raise ConversionError("unclosed <%s>" % builder.stack[-1].tag)
    return builder.root


# ---------------------------------------------------------------- inline text

SPACE = " \t\n\r\f\v"
ALL_SPACE = SPACE + " "


def _is_space(ch):
    return ch == "" or ch in ALL_SPACE or unicodedata.category(ch) == "Zs"


def _is_punct(ch):
    return ch != "" and (unicodedata.category(ch)[0] in "PS")


def escape_text(text, line_start=False):
    """Escape text so Markdown shows it literally."""
    out = []
    for i, ch in enumerate(text):
        if ch in "\\`*[]~":
            out.append("\\" + ch)
        elif ch == "_":
            before = text[i - 1] if i else ""
            after = text[i + 1] if i + 1 < len(text) else ""
            out.append("_" if before.isalnum() and after.isalnum() else "\\_")
        elif ch == "<":
            out.append("&lt;")
        elif ch == ">":
            out.append("&gt;")
        elif ch == "&":
            out.append("&amp;" if re.match(r"#?[A-Za-z0-9]+;", text[i + 1:]) else "&")
        elif ch == "%" and text[max(0, i - 2):i] == "{{":
            out.append("\\%")        # never open a Hugo shortcode
        else:
            out.append(ch)
    result = "".join(out)
    if line_start:
        result = re.sub(r"^(#{1,6}(?=\s|$)|[+-](?=\s|$)|=+\s*$|-+\s*$)", lambda m: "\\" + m.group(0), result)
        result = re.sub(r"^(\d{1,9})([.)])(?=\s|$)", r"\1\\\2", result)
    return result


def code_span(text):
    if "{{<" in text or "{{%" in text:
        raise ConversionError("Hugo shortcode delimiter inside code: %r" % text[:40])
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    ticks = "`" * (longest + 1)
    pad = " " if text.startswith("`") or text.endswith("`") or (
        text.startswith(" ") and text.endswith(" ") and text.strip()) else ""
    return ticks + pad + text + pad + ticks


def link_destination(url):
    if re.search(r"[<>\n]", url):
        raise ConversionError("URL cannot be written in Markdown: %r" % url)
    if re.search(r"[\s()]", url) or url == "":
        return "<%s>" % url
    return url


def markdown_link(text, url, title=""):
    title = ' "%s"' % title.replace("\\", "\\\\").replace('"', '\\"') if title else ""
    return "[%s](%s%s)" % (text, link_destination(url), title)


def shortcode_param(name, value):
    if "\n" in value:
        raise ConversionError("line break in shortcode parameter %s" % name)
    if '"' not in value and "\\" not in value:
        return '%s="%s"' % (name, value)
    if "`" in value:
        raise ConversionError("cannot quote shortcode parameter %s: %r" % (name, value))
    return "%s=`%s`" % (name, value)


class Tok:
    """One piece of an inline run: text, raw Markdown, an emphasis marker,
    a hard break, or a block-level image that must leave the paragraph."""
    def __init__(self, kind, s="", tag="", pair=None):
        self.kind, self.s, self.tag, self.pair = kind, s, tag, pair
        self.html = False


EMPHASIS = {"strong": ("**", "strong"), "b": ("**", "strong"), "em": ("*", "em"),
            "i": ("*", "em"), "del": ("~~", "del"), "s": ("~~", "del"), "strike": ("~~", "del")}


def _split_edge_space(tokens):
    """Move leading and trailing whitespace out of an emphasis run, because
    Markdown emphasis cannot begin or end with a space."""
    lead, trail = [], []
    tokens = list(tokens)
    while tokens:
        first = tokens[0]
        if first.kind == "br":
            lead.append(tokens.pop(0))
        elif first.kind == "text":
            stripped = first.s.lstrip(ALL_SPACE)
            if len(stripped) != len(first.s):
                lead.append(Tok("text", first.s[:len(first.s) - len(stripped)]))
                first.s = stripped
            if first.s:
                break
            tokens.pop(0)
        else:
            break
    while tokens:
        last = tokens[-1]
        if last.kind == "br":
            trail.insert(0, tokens.pop())
        elif last.kind == "text":
            stripped = last.s.rstrip(ALL_SPACE)
            if len(stripped) != len(last.s):
                trail.insert(0, Tok("text", last.s[len(stripped):]))
                last.s = stripped
            if last.s:
                break
            tokens.pop()
        else:
            break
    return lead, tokens, trail


def _edge_char(tok, first):
    if tok is None or tok.kind in ("br", "block"):
        return ""
    if tok.kind in ("open", "close"):
        return "*"
    return tok.s[0 if first else -1] if tok.s else ""


def finalize(tokens, mode="para"):
    """Join inline tokens into Markdown.

    mode: "para" (hard breaks are a trailing backslash), "heading" (a break is
    a space) or "caption" (a break is <br>, for a shortcode parameter).
    """
    # Merge neighbouring text, collapse ordinary whitespace.
    merged = []
    for tok in tokens:
        if tok.kind == "text" and merged and merged[-1].kind == "text":
            merged[-1].s += tok.s
        elif tok.kind == "br" and merged and merged[-1].kind == "br":
            continue
        else:
            merged.append(tok)
    for tok in merged:
        if tok.kind == "text":
            tok.s = re.sub("[%s]+" % SPACE, " ", tok.s)
    # Trim around breaks and at both ends.
    for i, tok in enumerate(merged):
        if tok.kind != "text":
            continue
        if i == 0 or merged[i - 1].kind == "br":
            tok.s = tok.s.lstrip(SPACE)
        if i == len(merged) - 1 or merged[i + 1].kind == "br":
            tok.s = tok.s.rstrip(SPACE)
    merged = [t for t in merged if t.kind != "text" or t.s]
    while merged and merged[0].kind == "br":
        merged.pop(0)
    while merged and merged[-1].kind == "br":
        merged.pop()

    # Emphasis markers only work when they hug their content the way
    # CommonMark's flanking rules require; otherwise use the HTML tag.
    for i, tok in enumerate(merged):
        prev = merged[i - 1] if i else None
        nxt = merged[i + 1] if i + 1 < len(merged) else None
        before, after = _edge_char(prev, False), _edge_char(nxt, True)
        if tok.kind == "open":
            bad = (_is_punct(after) and not (_is_space(before) or _is_punct(before))) \
                or (prev is not None and prev.kind == "close") or _is_space(after)
        elif tok.kind == "close":
            bad = (_is_punct(before) and not (_is_space(after) or _is_punct(after))) \
                or (nxt is not None and nxt.kind == "open") or _is_space(before)
        else:
            continue
        if bad:
            for other in merged:
                if other.kind in ("open", "close") and other.pair is tok.pair:
                    other.html = True

    out = []
    line_start = True
    for i, tok in enumerate(merged):
        if tok.kind == "text":
            piece = escape_text(tok.s, line_start)
            nxt = merged[i + 1] if i + 1 < len(merged) else None
            if piece.endswith("!") and nxt is not None and nxt.kind == "raw" and nxt.s.startswith("["):
                piece = piece[:-1] + "\\!"
            out.append(piece)
        elif tok.kind == "raw":
            out.append(tok.s)
        elif tok.kind == "open":
            out.append("<%s>" % tok.tag if tok.html else tok.s)
        elif tok.kind == "close":
            out.append("</%s>" % tok.tag if tok.html else tok.s)
        elif tok.kind == "br":
            out.append({"para": "\\\n", "heading": " ", "caption": "<br>"}[mode])
        else:
            raise ConversionError("an image that needs the shortcode sits inside inline markup")
        line_start = tok.kind == "br"
    return "".join(out)


# ---------------------------------------------------------------- renderer

class Renderer:
    """Writes Markdown for one post.

    `site` supplies everything that depends on the rest of the export:
      site.link(href)        -> rewritten href
      site.image(src)        -> root-relative path of the original, or None if dropped
      site.gist(gist_id)     -> (mode, language, text or None, url, link text)
      site.github_target(h)  -> new-account URL for an old-account repository link, or None
      site.rules             -> Rules
    """

    def __init__(self, site, pres):
        self.site = site
        self.pres = pres

    # ---- inline

    def inline(self, nodes, depth=0):
        toks = []
        for node in nodes:
            if node.tag is None:
                toks.append(Tok("text", node.text))
            elif node.tag == "br":
                toks.append(Tok("br"))
            elif node.tag in EMPHASIS:
                marker, tag = EMPHASIS[node.tag]
                lead, inner, trail = _split_edge_space(self.inline(node.children, depth + 1))
                toks.extend(lead)
                if inner:
                    pair = object()
                    toks.append(Tok("open", marker, tag, pair))
                    toks.extend(inner)
                    toks.append(Tok("close", marker, tag, pair))
                toks.extend(trail)
            elif node.tag == "code":
                toks.extend(self.code(node))
            elif node.tag == "a":
                toks.extend(self.anchor(node, depth))
            elif node.tag == "img":
                toks.extend(self.image(node, linked=False, depth=depth))
            elif node.tag == "span":
                toks.extend(self.span(node, depth))
            else:
                raise ConversionError("<%s> inside inline content" % node.tag)
        return toks

    def code(self, node):
        text = ""
        for child in node.children:
            if child.tag is None:
                text += child.text.replace("\n", "")
            elif child.tag == "br":
                text += "\n"
            else:
                raise ConversionError("<%s> inside inline <code>" % child.tag)
        toks = []
        for line in text.split("\n"):
            if line.strip(ALL_SPACE):
                toks.append(Tok("raw", code_span(line)))
            toks.append(Tok("br"))
        return toks[:-1]

    def span(self, node, depth):
        attrs = node.attrs
        style = re.sub(r"\s+", "", attrs.get("style", "")).rstrip(";").lower()
        rules = self.site.rules
        if "id" in attrs and not style:
            open_tag = '<span id="%s">' % html.escape(attrs["id"])
        elif style == "color:#ff0000" and "id" not in attrs:
            open_tag = '<span class="%s">' % rules.class_red
        elif style == "text-decoration:underline" and "id" not in attrs:
            open_tag = '<span class="%s">' % rules.class_underline
        else:
            raise ConversionError("unknown <span> %r" % attrs)
        return [Tok("raw", open_tag)] + self.inline(node.children, depth + 1) + [Tok("raw", "</span>")]

    def anchor(self, node, depth):
        href = node.attrs.get("href")
        if href is None:
            raise ConversionError("<a> without href")
        kids = [c for c in node.children if not (c.tag is None and not c.text.strip(ALL_SPACE))]
        if len(kids) == 1 and kids[0].tag == "img":
            # An image wrapped in a link to itself: the click-to-enlarge link.
            target = self.site.image(href, must_exist=False)
            own = self.site.image(kids[0].attrs.get("src", ""))
            if own is None:
                return []                       # dropped image: the link goes too
            if target != own:
                raise ConversionError("image links somewhere other than its original: %s" % href)
            return self.image(kids[0], linked=True, depth=depth)
        text = finalize(self.inline(node.children, depth + 1), "heading")
        if not text:
            raise ConversionError("link with no text: %s" % href)
        moved = self.site.github_target(href)
        if moved and len(kids) == 1 and kids[0].tag is None and kids[0].text.strip(ALL_SPACE) == href.strip():
            # The link shows its own URL: the label follows the new address.
            text = escape_text(moved)
        return [Tok("raw", markdown_link(text, self.site.link(href), node.attrs.get("title", "")))]

    def image_parts(self, node):
        src = self.site.image(node.attrs.get("src", ""))
        if src is None:
            return None
        classes = node.attrs.get("class", "").split()
        width = ""
        if "size-medium" in classes:
            if not node.attrs.get("width", "").isdigit():
                raise ConversionError("thumbnail without a width: %s" % src)
            width = node.attrs["width"] + "px"
        return src, node.attrs.get("alt", ""), node.attrs.get("title", ""), width

    def shortcode(self, src, alt, title, width, caption, linked):
        params = [shortcode_param("src", src), shortcode_param("alt", alt)]
        if title:
            params.append(shortcode_param("title", title))
        if width:
            params.append(shortcode_param("width", width))
        if caption:
            params.append(shortcode_param("caption", caption))
        if linked:
            params.append(shortcode_param("link", src))
        return "{{< img %s >}}" % " ".join(params)

    def image(self, node, linked, depth):
        parts = self.image_parts(node)
        if parts is None:
            return []
        src, alt, title, width = parts
        if width:
            # A thumbnail needs the shortcode, which is a block of its own.
            if depth:
                raise ConversionError("thumbnail inside inline markup: %s" % src)
            return [Tok("block", self.shortcode(src, alt, title, width, "", linked))]
        title = ' "%s"' % title.replace("\\", "\\\\").replace('"', '\\"') if title else ""
        return [Tok("raw", "![%s](%s%s)" % (escape_text(alt), link_destination(src), title))]

    # ---- raw HTML (only for the kept <p id>)

    def raw_inline(self, nodes):
        out = []
        for node in nodes:
            if node.tag is None:
                out.append(html.escape(re.sub("[%s]+" % SPACE, " ", node.text), quote=False))
            elif node.tag == "br":
                out.append("<br>")
            elif node.tag == "img":
                parts = self.image_parts(node)
                if parts is not None:
                    out.append('<img src="%s" alt="%s">' % (html.escape(parts[0]), html.escape(parts[1])))
            elif node.tag == "a":
                out.append('<a href="%s">%s</a>' % (
                    html.escape(self.site.link(node.attrs["href"])), self.raw_inline(node.children)))
            elif node.tag in ("strong", "em", "code"):
                out.append("<%s>%s</%s>" % (node.tag, self.raw_inline(node.children), node.tag))
            else:
                raise ConversionError("<%s> inside a kept <p id>" % node.tag)
        return "".join(out).strip()

    # ---- blocks

    def paragraphs(self, nodes):
        """Inline nodes -> one block per paragraph. A shortcode image splits
        the paragraph, because the shortcode draws a <figure>."""
        blocks, run = [], []
        for tok in self.inline(nodes) + [Tok("block", None)]:
            if tok.kind != "block":
                run.append(tok)
                continue
            text = finalize(run)
            if text and not text.strip("\u00a0"):
                text = "&nbsp;"          # a spacer paragraph, written visibly
            if text:
                blocks.append(("para", text.split("\n")))
            if tok.s:
                blocks.append(("shortcode", [tok.s]))
            run = []
        return blocks

    def blocks(self, nodes):
        out, run = [], []

        def flush():
            if run:
                out.extend(self.paragraphs(run))
                del run[:]

        for node in nodes:
            if node.tag is None or node.tag in INLINE:
                run.append(node)
                continue
            flush()
            out.extend(self.block(node))
        flush()
        return out

    def block(self, node):
        tag = node.tag
        if tag == "p":
            style = re.sub(r"\s+", "", node.attrs.get("style", "")).lower()
            if style and not re.fullmatch(r"padding-left:\d+px;?", style):
                raise ConversionError("unknown <p> style %r" % style)
            if "id" in node.attrs:
                return [("html", ['<p id="%s">%s</p>' % (
                    html.escape(node.attrs["id"]), self.raw_inline(node.children))])]
            return self.paragraphs(node.children)
        if re.fullmatch(r"h[1-6]", tag):
            text = finalize(self.inline(node.children, 1), "heading")
            if text.endswith("}"):
                raise ConversionError("heading ends with a brace: %r" % text)
            text = re.sub(r"(#+)$", r"\\\1", text)
            if "id" in node.attrs:
                text += " {#%s}" % node.attrs["id"]
            return [("heading", ["#" * int(tag[1]) + " " + text])]
        if tag in ("ul", "ol"):
            return [("list", self.list_lines(node))]
        if tag == "pre":
            lang, code = self.pres[int(node.attrs["data-n"])]
            return [("fence", fence(code, lang))]
        if tag == "blockquote":
            lines = join_blocks(self.blocks(node.children))
            if any(line.lstrip().startswith("```") for line in lines):
                raise ConversionError("code block inside a blockquote")
            return [("quote", [("> " + line) if line else ">" for line in lines])]
        if tag == "figure":
            return self.figure(node)
        if tag == "div":
            return self.gist(node)
        if tag == "hr":
            return [("hr", ["---"])]
        raise ConversionError("<%s> where a block was expected" % tag)

    def list_lines(self, node):
        lines = []
        number = 0
        for item in node.children:
            if item.tag is None:
                if item.text.strip(ALL_SPACE):
                    raise ConversionError("text directly inside a list: %r" % item.text[:40])
                continue
            if item.tag != "li":
                raise ConversionError("<%s> directly inside a list" % item.tag)
            number += 1
            marker = "- " if node.tag == "ul" else "%d. " % number
            body = join_blocks(self.blocks(item.children), tight=True) or [""]
            indent = " " * len(marker)
            lines.append((marker + body[0]).rstrip())
            lines.extend((indent + line) if line else "" for line in body[1:])
        return lines

    def figure(self, node):
        kids = []
        for child in node.children:
            kids.extend(child.children if child.tag == "p" else [child])
        image, linked, rest = None, False, []
        for child in kids:
            inner = [c for c in child.children if not (c.tag is None and not c.text.strip(ALL_SPACE))]
            if image is None and child.tag == "img":
                image = child
            elif image is None and child.tag == "a" and len(inner) == 1 and inner[0].tag == "img":
                target = self.site.image(child.attrs.get("href", ""), must_exist=False)
                own = self.site.image(inner[0].attrs.get("src", ""))
                if own is not None and target != own:
                    raise ConversionError("captioned image links somewhere other than its original")
                image, linked = inner[0], True
            else:
                rest.append(child)
        if image is None:
            raise ConversionError("caption without an image")
        parts = self.image_parts(image)
        if parts is None:
            return []                    # dropped image: its caption goes with it
        caption = finalize(self.inline(rest, 1), "caption")
        if not caption:
            raise ConversionError("caption with no text")
        src, alt, title, width = parts
        # Without a width the shortcode stretches an image to the full column.
        return [("shortcode", [self.shortcode(src, alt, title, width or "auto", caption, linked)])]

    def gist(self, node):
        gist_id = node.attrs.get("data-gist")
        if gist_id is None or node.children:
            raise ConversionError("unknown <div>")
        mode, lang, text, url, label = self.site.gist(gist_id)
        blocks = []
        if mode == "inline":
            blocks.append(("fence", fence(text.rstrip("\n"), lang)))
        blocks.append(("para", [markdown_link(escape_text(label), url)]))
        return blocks


def fence(code, lang):
    if "{{<" in code or "{{%" in code:
        raise ConversionError("Hugo shortcode delimiter inside a code block")
    longest = max((len(run) for run in re.findall(r"`+", code)), default=0)
    ticks = "`" * max(3, longest + 1)
    return [ticks + lang] + code.split("\n") + [ticks]


def join_blocks(blocks, tight=False):
    """Blocks -> lines. `tight` keeps a list item's text, nested list and code
    together without blank lines, as the source had them."""
    lines = []
    previous = None
    for kind, block in blocks:
        if previous is not None:
            close = tight and previous in ("para", "fence") and kind in ("list", "fence", "para") \
                and not (previous == "para" and kind == "para")
            if not close:
                lines.append("")
        lines.extend(block)
        previous = kind
    return lines


def convert_body(body, site):
    """Stored WordPress post content -> Markdown body (no front matter)."""
    pres = []
    tree = parse(wpautop(prepare(body, pres)))
    lines = join_blocks(Renderer(site, pres).blocks(tree.children))
    return "\n".join(lines).strip("\n") + "\n"
