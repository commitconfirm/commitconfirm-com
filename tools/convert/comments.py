#!/usr/bin/env python3
"""Write the legacy comments data file from the private WordPress export.

    python3 tools/convert/comments.py EXPORT_DIR

reads EXPORT_DIR/wxr/*.xml and the migrated posts under content/posts/, and
writes data/legacy_comments.json: per migrated post slug, the genuine approved
comments, each holding only

    id      the WordPress comment id
    parent  the id of the comment it replies to, or 0
    name    the first word of the display name
    date    the original time, with the offset WordPress recorded
    text    plain text: no HTML, no link (URL schemes are removed), with
            the owner's per-comment edits in TEXT_RULES applied
    author  true for the post author's own replies

It never writes an email address, an IP address, a commenter URL, a user agent
or any other field of the export, and nothing at all from a comment that is
unapproved, spam, trashed, a pingback or a trackback, or that sits on an item
that did not migrate. A review report (counts, names as they will appear,
comments to look at) is printed; it quotes no comment text.

Standard library only. The export itself must never be committed.
"""
import argparse
import html
import ipaddress
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from convert import NS, find_wxr, iso_date  # noqa: E402
from htmlmd import ConversionError  # noqa: E402
from rules import DEFAULT  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_CONTENT = os.path.join(REPO, "content", "posts")
DEFAULT_OUT = os.path.join(REPO, "data", "legacy_comments.json")

# Comment ids the owner has decided not to publish (a removal request, for
# example). An id says nothing about the person; the reason stays private.
DROP_IDS = frozenset()

# Edits to the text of single comments, decided by the owner, keyed by comment
# id and applied in order after the conversion to plain text. Each is one of
#
#   ("drop_last_lines", n)          remove the last n lines of the text
#   ("replace", pattern, with)      re.sub over the text; must match at least once
#
# A pattern describes where the text to replace sits (after `root@` in a
# prompt, after the time in a log line); it never spells out what is replaced.
PROMPT_HOST = (r"(?<=root@)[\w-]+(?=>)", "switch")
SYSLOG_HOST = (r"(\d\d:\d\d:\d\d +)[\w-]+(?= \w+\[\d+\]:)", r"\1switch")
TEXT_RULES = {
    1335: (("drop_last_lines", 2),),
    12961: (("drop_last_lines", 1),),
    22030: (("replace",) + PROMPT_HOST,),
    22031: (("replace",) + PROMPT_HOST,),
    22033: (("replace",) + SYSLOG_HOST,),
}

# Reasons a comment is left out, in the order they are tested.
NOT_COMMENT = "pingback or trackback"
NOT_APPROVED = "not approved (pending, spam or trash)"
NOT_MIGRATED = "on an item that did not migrate"
NO_AKISMET_PASS = "spam: approved, but never passed by Akismet"
OWNER_DROPPED = "listed in DROP_IDS"

EMAIL_MASK = "[email removed]"
PHONE_MASK = "[phone number removed]"
ADDRESS_MASK = "[IP address removed]"

# ---------------------------------------------------------------- patterns
# Shared with the test that guards the committed data file.

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
URL_SCHEME = re.compile(r"\b(?:https?|ftp)://", re.I)
# Four dotted numbers that are not part of a longer dotted number (a version
# such as 2.1.1.19.3 is not an address). A trailing ".txt" is allowed.
IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?!\.?\d)")
IPV6_CANDIDATE = re.compile(r"(?<![0-9A-Za-z:.])[0-9A-Fa-f:.]*:[0-9A-Fa-f:.]*:[0-9A-Fa-f:.]*(?![0-9A-Za-z:])")
# Ten or more digits written the way phone numbers are: an optional +, then
# groups joined by spaces, dots, dashes or brackets.
PHONE = re.compile(r"(?<![\w.+-])\+?\(?\d{1,4}\)?(?:[ .-]\(?\d{2,4}\)?){2,5}(?![\w-])|(?<![\w.+-])\+\d{10,14}(?!\w)")


# Addresses nobody is reachable at from outside: home and lab networks (RFC
# 1918) and loopback. Typed into a comment they identify no one, so they are
# kept and flagged; every other address is masked.
PRIVATE_NETWORKS = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8")]


def ipv4_addresses(text):
    """Every IPv4 address written in text, as (string, is_private)."""
    found = []
    for match in IPV4.finditer(text):
        try:
            address = ipaddress.IPv4Address(".".join(str(int(part)) for part in match.group().split(".")))
        except ValueError:
            continue
        found.append((match.group(), any(address in net for net in PRIVATE_NETWORKS)))
    return found


def ipv6_addresses(text):
    found = []
    for match in IPV6_CANDIDATE.finditer(text):
        token = match.group().strip(".")
        if not re.search(r"[0-9A-Fa-f]", token):
            continue
        try:
            ipaddress.IPv6Address(token)
        except ValueError:
            continue
        found.append(token)
    return found


def phone_numbers(text):
    found = []
    for match in PHONE.finditer(text):
        digits = re.sub(r"\D", "", match.group())
        if 10 <= len(digits) <= 15 and not IPV4.fullmatch(match.group()):
            found.append(match.group())
    return found


# ---------------------------------------------------------------- text

# The HTML WordPress allows in a comment, and what stands for it in plain text.
WRAP = {"em": "*", "i": "*", "strong": "**", "b": "**", "del": "~~", "s": "~~", "strike": "~~", "code": "`"}
UNWRAP = {"a", "abbr", "acronym", "cite", "q", "span", "p", "blockquote", "pre", "ul", "ol", "li", "div"}
# Any other real HTML element stops the run: it has to be decided, not guessed.
HTML_ELEMENTS = frozenset("""a abbr acronym address area article aside audio b base bdi bdo big blockquote body br
button canvas caption center cite code col colgroup data datalist dd del details dfn dialog div dl dt em embed
fieldset figcaption figure font footer form frame frameset h1 h2 h3 h4 h5 h6 head header hr html i iframe img input
ins kbd label legend li link main map mark marquee meta meter nav noscript object ol optgroup option output p param
picture pre progress q rp rt ruby s samp script section select small source span strike strong style sub summary sup
svg table tbody td template textarea tfoot th thead time title tr track tt u ul var video wbr""".split())
TAG = re.compile(r"<(/?)([A-Za-z][A-Za-z0-9]*)\b((?:[^<>\"']|\"[^\"]*\"|'[^']*')*)>")


def plain_text(source):
    """A comment's stored HTML as plain text, with what was masked.

    Returns (text, notes). Known inline tags become plain marks (*emphasis*,
    ~~deleted~~), a link keeps its label only, entities are decoded once, and
    URL schemes are removed so nothing in the text is a link. Something in
    angle brackets that is not an HTML element (`<SiteCode>`) is the writer's
    own text and is kept.
    """
    def tag(match):
        closing, name, rest = match.group(1), match.group(2).lower(), match.group(3)
        if name not in HTML_ELEMENTS:
            return match.group()
        if name == "br":
            return "\n"
        if name in WRAP:
            return WRAP[name]
        if name in UNWRAP:
            return ""
        raise ConversionError("comment text uses <%s%s%s>, which has no plain-text rule" % (closing, name, rest))

    text = TAG.sub(tag, source.replace("\r\n", "\n").replace("\r", "\n"))
    text = html.unescape(text)
    text = URL_SCHEME.sub("", text)

    notes = []
    if EMAIL.search(text):
        text = EMAIL.sub(EMAIL_MASK, text)
        notes.append("an email address in the text was masked")
    numbers = phone_numbers(text)
    for number in numbers:
        text = text.replace(number, PHONE_MASK)
    if numbers:
        notes.append("a phone number in the text was masked")
    public = [a for a, private in ipv4_addresses(text) if not private] + ipv6_addresses(text)
    for address in public:
        text = text.replace(address, ADDRESS_MASK)
    if public:
        notes.append("a public IP address in the text was masked")
    if any(private for _, private in ipv4_addresses(text)):
        notes.append("the text contains a private-range IP address (kept)")

    text = "\n".join(line.rstrip() for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip(), notes


def github_rewrite(text, rules=DEFAULT):
    """Point an address under the old GitHub account at the new one, for the
    repositories that moved (the same list the post links use)."""
    if not (rules.github_old_owner and rules.github_repos):
        return text
    pattern = r"(?i)(?<![\w.-])((?:www\.)?github\.com/)%s(/(?:%s)(?![\w.-]))" % (
        re.escape(rules.github_old_owner), "|".join(re.escape(r) for r in sorted(rules.github_repos)))
    return re.sub(pattern, lambda m: m.group(1) + rules.github_new_owner + m.group(2), text)


def apply_text_rules(text, operations):
    """Apply one comment's owner-decided edits. A rule that no longer fits
    the text stops the run, so an edit can never be skipped silently."""
    for operation in operations:
        if operation[0] == "drop_last_lines":
            lines = text.split("\n")
            if len(lines) <= operation[1]:
                raise ConversionError("drop_last_lines %d: the text has only %d lines" % (operation[1], len(lines)))
            text = "\n".join(lines[:-operation[1]]).rstrip()
        elif operation[0] == "replace":
            text, count = re.subn(operation[1], operation[2], text)
            if not count:
                raise ConversionError("replace rule matched nothing")
        else:
            raise ConversionError("unknown text rule %r" % (operation[0],))
    return text


TITLES = frozenset({"mr", "mrs", "ms", "miss", "dr", "prof", "sir", "the", "a", "an"})


def display_name(raw):
    """The first word of a display name, and review notes about it."""
    words = html.unescape(raw or "").split()
    first = words[0].strip(",;:") if words else ""
    notes = []
    if not first or EMAIL.search(first) or URL_SCHEME.search(first) or "@" in first:
        return "Anonymous", ["the display name was empty, an email address or a URL; shown as Anonymous"]
    if first.rstrip(".").lower() in TITLES:
        notes.append("the first word of the display name is a title or article, not a name")
    if len(words) > 2:
        notes.append("the display name was a phrase of %d words; only its first word is shown" % len(words))
    return first, notes


def name_in_text(raw_name, text):
    """True if a later word of the display name (a surname) is typed in the text."""
    rest = [w.strip(",.;:") for w in html.unescape(raw_name or "").split()[1:]]
    return any(len(w) >= 3 and re.search(r"(?<!\w)%s(?!\w)" % re.escape(w), text, re.I) for w in rest)


# ---------------------------------------------------------------- reading

def migrated_slugs(content_dir):
    """Slugs of the posts carrying `migrated: true`, from their `url:` line."""
    slugs = set()
    for name in sorted(os.listdir(content_dir)):
        path = os.path.join(content_dir, name)
        if not name.endswith(".md") or not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as handle:
            parts = handle.read().split("---", 2)
        if len(parts) < 3 or not re.search(r"^migrated:\s*true\s*$", parts[1], re.M):
            continue
        url = re.search(r'^url:\s*"?/([^/"\s]+)/"?\s*$', parts[1], re.M)
        if url:
            slugs.add(url.group(1))
    return slugs


def read_comments(wxr_path):
    """Yield (post slug, fields) for every comment in the export. Only the
    fields the decision needs are read; email, IP and URL are never touched."""
    channel = ET.parse(wxr_path).getroot().find("channel")

    def text(node, tag):
        child = node.find(tag, NS)
        return (child.text or "") if child is not None else ""

    author_ids = {text(a, "wp:author_id") for a in channel.findall("wp:author", NS)} - {""}
    for item in channel.findall("item"):
        slug = text(item, "wp:post_name")
        for node in item.findall("wp:comment", NS):
            akismet = [text(m, "wp:meta_value") for m in node.findall("wp:commentmeta", NS)
                       if text(m, "wp:meta_key") == "akismet_result"]
            user = text(node, "wp:comment_user_id")
            yield slug, {
                "id": text(node, "wp:comment_id"),
                "parent": text(node, "wp:comment_parent"),
                "name": text(node, "wp:comment_author"),
                "date": text(node, "wp:comment_date"),
                "date_gmt": text(node, "wp:comment_date_gmt"),
                "content": text(node, "wp:comment_content"),
                "approved": text(node, "wp:comment_approved"),
                "type": text(node, "wp:comment_type"),
                "by_author": user not in ("", "0") and (user in author_ids or not author_ids),
                "akismet_passed": "false" in akismet,
            }


def drop_reason(slug, raw, slugs, drop_ids=DROP_IDS):
    if raw["type"] not in ("", "comment"):
        return NOT_COMMENT
    if raw["approved"] != "1":
        return NOT_APPROVED
    if slug not in slugs:
        return NOT_MIGRATED
    # Every genuine comment on the old site carries Akismet's "not spam"
    # verdict. Approved comments without it arrived around the filter and are
    # spam. The author's own replies need no verdict.
    if not raw["by_author"] and not raw["akismet_passed"]:
        return NO_AKISMET_PASS
    if int(raw["id"]) in drop_ids:
        return OWNER_DROPPED
    return None


# ---------------------------------------------------------------- building

def build(wxr_path, slugs, drop_ids=DROP_IDS, text_rules=None, rules=DEFAULT):
    """Return (data, report). data is what the site publishes."""
    text_rules = TEXT_RULES if text_rules is None else text_rules
    dropped, total = Counter(), 0
    kept = {}
    for slug, raw in read_comments(wxr_path):
        total += 1
        reason = drop_reason(slug, raw, slugs, drop_ids)
        if reason:
            dropped[reason] += 1
        else:
            kept.setdefault(slug, []).append(raw)

    data, flags, names, edited = {}, [], Counter(), []
    for slug in sorted(kept):
        ids = {int(raw["id"]) for raw in kept[slug]}
        entries = []
        for raw in sorted(kept[slug], key=lambda r: (r["date_gmt"], int(r["id"]))):
            name, notes = display_name(raw["name"])
            text, text_notes = plain_text(raw["content"])
            notes += text_notes
            comment_id = int(raw["id"])
            rewritten = github_rewrite(text, rules)
            if rewritten != text:
                edited.append((slug, comment_id, "GitHub account name updated"))
            text = rewritten
            if comment_id in text_rules:
                try:
                    text = apply_text_rules(text, text_rules[comment_id])
                except ConversionError as error:
                    raise ConversionError("comment %d: %s" % (comment_id, error))
                edited.append((slug, comment_id, "; ".join(sorted({op[0] for op in text_rules[comment_id]}))))
            if not raw["by_author"] and name_in_text(raw["name"], text):
                notes.append("the text contains the rest of the commenter's display name")
            parent = int(raw["parent"] or 0)
            if parent and parent not in ids:
                notes.append("its parent comment is not published; shown as a top-level comment")
                parent = 0
            date = iso_date(raw["date"], raw["date_gmt"])
            entries.append({"id": int(raw["id"]), "parent": parent, "name": name, "date": date,
                            "text": text, "author": bool(raw["by_author"])})
            names[(name, bool(raw["by_author"]))] += 1
            flags += [(slug, date[:10], int(raw["id"]), note) for note in notes]
        data[slug] = entries

    unused = sorted(set(text_rules) - {i for _, i, _ in edited})
    if unused:
        raise ConversionError("TEXT_RULES names comments that are not published: %s" % unused)
    report = {
        "edited": edited,
        "total": total,
        "kept": sum(len(v) for v in data.values()),
        "kept_by_author": sum(1 for v in data.values() for c in v if c["author"]),
        "replies": sum(1 for v in data.values() for c in v if c["parent"]),
        "dropped": dict(dropped),
        "per_post": {slug: len(v) for slug, v in data.items()},
        "names": {("%s (author)" % n if a else n): count for (n, a), count in sorted(names.items())},
        "flags": flags,
    }
    return data, report


def dump(data):
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def format_report(report):
    lines = ["Comments in the export: %d" % report["total"],
             "Kept: %d (%d from visitors, %d author replies; %d are replies to another comment)" % (
                 report["kept"], report["kept"] - report["kept_by_author"], report["kept_by_author"],
                 report["replies"]),
             "Dropped: %d" % sum(report["dropped"].values())]
    lines += ["  %3d  %s" % (count, reason) for reason, count in sorted(report["dropped"].items())]
    lines += ["", "Comments per post:"]
    lines += ["  %3d  %s" % (count, slug) for slug, count in report["per_post"].items()]
    lines += ["", "Display names as they will appear (comments):"]
    lines += ["  %3d  %s" % (count, name) for name, count in report["names"].items()]
    lines += ["", "Text edited by rule (%d):" % len(report["edited"])]
    lines += ["  %s  #%d  %s" % edit for edit in report["edited"]]
    lines += ["", "To look at before publishing (%d):" % len(report["flags"])]
    lines += ["  %s  %s  #%d  %s" % flag for flag in report["flags"]]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("export", help="the private export folder (holds wxr/*.xml)")
    parser.add_argument("--content", default=DEFAULT_CONTENT, help="the migrated posts (default: content/posts)")
    parser.add_argument("--out", default=DEFAULT_OUT, help="the data file (default: data/legacy_comments.json)")
    args = parser.parse_args(argv)
    try:
        data, report = build(find_wxr(args.export), migrated_slugs(args.content))
    except ConversionError as error:
        print("comments.py: %s" % error, file=sys.stderr)
        return 1
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        handle.write(dump(data))
    sys.stdout.write(format_report(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
