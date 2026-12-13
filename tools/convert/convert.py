#!/usr/bin/env python3
"""Convert the WordPress export into Hugo content.

    python3 tools/convert/convert.py EXPORT OUT [--overrides DIR] [--supplements DIR]

Reads EXPORT/wxr/*.xml, EXPORT/uploads/ and EXPORT/public-inventory/*.tsv and
writes, under OUT:

    content/posts/<slug>.md                      one per migrating post
    static/wp-content/uploads/YYYY/MM/<file>     originals and inventoried variants
    tag-mapping.md, tag-mapping.tsv, post-tags.tsv   tag mapping, for review
    term-table.tsv                                   the same mapping, for the redirect map
    conversion-report.json                       counts, file list, link lists

Works offline. See README.md for what must never be committed.
"""
import argparse
import base64
import csv
import hashlib
import json
import os
import shutil
import sys
import xml.etree.ElementTree as ET
from urllib.parse import urlsplit, urlunsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import media          # noqa: E402
import tags as tagmod  # noqa: E402
from htmlmd import ConversionError, convert_body  # noqa: E402
from rules import DEFAULT  # noqa: E402

NS = {
    "wp": "http://wordpress.org/export/1.2/",
    "content": "http://purl.org/rss/1.0/modules/content/",
}
UPLOADS_URL = "/wp-content/uploads/"


# ---------------------------------------------------------------- reading

class Post:
    def __init__(self, slug, title, date, date_gmt, body, terms):
        self.slug, self.title, self.date, self.date_gmt = slug, title, date, date_gmt
        self.body, self.terms = body, terms


def find_wxr(export):
    folder = os.path.join(export, "wxr")
    files = sorted(f for f in os.listdir(folder) if f.endswith(".xml"))
    if len(files) != 1:
        raise ConversionError("expected exactly one .xml in %s, found %d" % (folder, len(files)))
    return os.path.join(folder, files[0])


def read_wxr(path, rules):
    """Return (migrating posts, term definitions).

    Only published posts migrate; private items, pages and the excluded slugs
    are left out. Comments are never read.
    """
    channel = ET.parse(path).getroot().find("channel")

    def text(item, tag):
        node = item.find(tag, NS)
        return node.text or "" if node is not None else ""

    posts = []
    for item in channel.findall("item"):
        if text(item, "wp:post_type") != "post" or text(item, "wp:status") != "publish":
            continue
        slug = text(item, "wp:post_name")
        if slug in rules.excluded_slugs:
            continue
        terms = []
        for cat in item.findall("category"):
            kind = {"category": "category", "post_tag": "tag"}.get(cat.get("domain"))
            if kind is None:
                raise ConversionError("%s: unknown taxonomy %r" % (slug, cat.get("domain")))
            terms.append((kind, cat.get("nicename")))
        posts.append(Post(slug, text(item, "title"), text(item, "wp:post_date"),
                          text(item, "wp:post_date_gmt"), text(item, "content:encoded"), terms))
    term_defs = []
    for cat in channel.findall("wp:category", NS):
        term_defs.append(("category", text(cat, "wp:category_nicename"), text(cat, "wp:cat_name")))
    for tag in channel.findall("wp:tag", NS):
        term_defs.append(("tag", text(tag, "wp:tag_slug"), text(tag, "wp:tag_name")))
    return posts, term_defs


def read_tsv(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def read_inventory(export):
    """Upload inventory: {path under uploads/: "original" | "variant-known"}."""
    inventory = {}
    for row in read_tsv(os.path.join(export, "public-inventory", "content-upload-refs.tsv")):
        path = row["path"]
        if not path.startswith(UPLOADS_URL[1:]):
            raise ConversionError("inventory path outside uploads: %s" % path)
        inventory[path[len(UPLOADS_URL) - 1:]] = row["class"]
    return inventory


# ---------------------------------------------------------------- links and media references

class Site:
    """What the renderer needs to know about the rest of the export."""

    def __init__(self, rules, inventory, post_slugs, supplements=None):
        self.rules = rules
        self.inventory = inventory
        self.post_slugs = set(post_slugs)
        self.supplements = supplements
        self.slug = None
        self.tracking_decoded = 0
        self.external_http = []        # (post slug, url): left as http://
        self.https_upgraded = []       # (post slug, new url)
        self.hotlinked_used = set()
        self.gists_used = set()
        self.github_rewritten = []     # (post slug, new url)
        self.github_unchanged = []     # (post slug, url): repository not known under the new owner

    def original_of(self, rel):
        if rel not in self.inventory:
            raise ConversionError("upload is not in the inventory: %s" % rel)
        if self.inventory[rel] == "original":
            return rel
        original = media.original_name(rel)
        if self.inventory.get(original) != "original":
            raise ConversionError("size variant with no original in the inventory: %s" % rel)
        return original

    def upload_rel(self, url):
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").lower()
        if (host in self.rules.old_hosts or (not host and not parts.scheme)) \
                and parts.path.startswith(UPLOADS_URL):
            return parts.path[len(UPLOADS_URL):]
        return None

    def image(self, src, must_exist=True):
        """Root-relative path of the original behind an image URL.

        None means the image is dropped. With must_exist=False a URL that is
        not an upload returns "" instead of stopping the run.
        """
        src = src.strip()
        if src in self.rules.hotlinked:
            self.hotlinked_used.add(src)
            return UPLOADS_URL + self.rules.hotlinked[src]
        rel = self.upload_rel(src)
        if rel is None:
            if must_exist:
                raise ConversionError("image is not an upload of the old site: %s" % src)
            return ""
        original = self.original_of(rel)
        if original in self.rules.media_drop:
            return None
        return UPLOADS_URL + original

    def decode_tracking(self, parts):
        token = parts.path.rsplit("/", 1)[-1]
        try:
            target = json.loads(base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)))["url"]
        except (ValueError, KeyError) as error:
            raise ConversionError("tracking link cannot be decoded: %s" % error)
        t = urlsplit(target)
        query = "&".join(p for p in t.query.split("&")
                         if p and p.split("=", 1)[0] not in self.rules.tracking_params)
        return urlunsplit((t.scheme, t.netloc, t.path, query, t.fragment))

    def link(self, href):
        href = href.strip()
        if href.startswith("#"):
            return href
        parts = urlsplit(href)
        host = (parts.hostname or "").lower()
        if host in self.rules.tracking_hosts:
            href = self.decode_tracking(parts)
            self.tracking_decoded += 1
            parts = urlsplit(href)
            host = (parts.hostname or "").lower()
        if host in self.rules.old_hosts:
            if parts.path.startswith(UPLOADS_URL):
                rel = parts.path[len(UPLOADS_URL):]
                if self.original_of(rel) in self.rules.media_drop:
                    raise ConversionError("link to a dropped file: %s" % href)
                return UPLOADS_URL + rel
            slug = parts.path.strip("/")
            if slug in self.post_slugs:
                return "/%s/" % slug + ("#" + parts.fragment if parts.fragment else "")
            raise ConversionError("link into the old site that is neither a migrating post nor an upload: %s" % href)
        moved = self.github_target(href)
        if moved:
            self.github_rewritten.append((self.slug, moved))
            return moved
        if host in ("github.com", "www.github.com") and self.rules.github_old_owner \
                and parts.path.split("/")[1:2] and \
                parts.path.split("/")[1].lower() == self.rules.github_old_owner.lower():
            self.github_unchanged.append((self.slug, href))
        if parts.scheme == "http" and href in self.rules.https_upgrades:
            href = "https://" + href[len("http://"):]
            self.https_upgraded.append((self.slug, href))
        elif parts.scheme == "http":
            self.external_http.append((self.slug, href))     # left as is; never probed here
        elif parts.scheme not in ("https", "mailto"):
            raise ConversionError("link with an unexpected scheme: %s" % href)
        return href

    def github_target(self, href):
        """The new-account URL for a link to one of the old account's listed
        repositories, or None if the link is not one of those."""
        parts = urlsplit(href.strip())
        if (parts.hostname or "").lower() not in ("github.com", "www.github.com") or not self.rules.github_old_owner:
            return None
        segments = parts.path.split("/")
        if len(segments) < 3 or segments[1].lower() != self.rules.github_old_owner.lower() \
                or segments[2].lower() not in {repo.lower() for repo in self.rules.github_repos}:
            return None
        segments[1] = self.rules.github_new_owner
        return urlunsplit(("https", "github.com", "/".join(segments), parts.query, parts.fragment))

    def gist(self, gist_id):
        if gist_id not in self.rules.gists:
            raise ConversionError("gist with no rule: %s" % gist_id)
        spec = self.rules.gists[gist_id]
        self.gists_used.add(gist_id)
        text = None
        if spec["mode"] == "inline":
            path = os.path.join(self.supplements or "", "gists", gist_id, spec["file"])
            if not self.supplements or not os.path.isfile(path):
                raise ConversionError(
                    "gist file missing: %s (run fetch_supplements.py)" % path)
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
        return spec["mode"], spec["lang"], text, self.rules.gist_url(gist_id), self.rules.gist_link_text(gist_id)


# ---------------------------------------------------------------- front matter

def iso_date(local, gmt):
    """`2018-03-23 15:58:47` plus its GMT twin -> `2018-03-23T15:58:47-06:00`."""
    from datetime import datetime
    fmt = "%Y-%m-%d %H:%M:%S"
    stamp = datetime.strptime(local, fmt)
    try:
        offset = int((stamp - datetime.strptime(gmt, fmt)).total_seconds() // 60)
    except ValueError:
        return stamp.strftime("%Y-%m-%dT%H:%M:%S")
    sign = "-" if offset < 0 else "+"
    return "%s%s%02d:%02d" % (stamp.strftime("%Y-%m-%dT%H:%M:%S"), sign, abs(offset) // 60, abs(offset) % 60)


def front_matter(post, post_tags):
    """YAML front matter. Strings are written as JSON, which YAML reads as is,
    so titles with quotes, colons or ampersands survive unchanged."""
    return "\n".join([
        "---",
        "title: " + json.dumps(post.title, ensure_ascii=False),
        "date: " + iso_date(post.date, post.date_gmt),
        "url: " + json.dumps("/%s/" % post.slug),
        "migrated: true",
        "tags: " + json.dumps(post_tags, ensure_ascii=False),
        "---",
        "",
    ])


# ---------------------------------------------------------------- media

def sha256(data):
    return hashlib.sha256(data).hexdigest()


def plan_media(export, inventory, rules, overrides, supplements, hotlinked_used):
    """Decide where every published file comes from. Nothing is written.

    Returns (files, missing): files is a list of dicts with rel, kind, status
    and source path; missing lists files marked for editing with no override.
    """
    files, missing = [], []
    for rel in sorted(inventory):
        original = rel if inventory[rel] == "original" else media.original_name(rel)
        entry = {"rel": rel, "kind": "original" if inventory[rel] == "original" else "variant"}
        source = os.path.join(export, "uploads", rel)
        if not os.path.isfile(source):
            raise ConversionError("inventoried file missing from uploads/: %s" % rel)
        if original in rules.media_drop:
            entry.update(status="dropped", source=None)
        elif original in rules.media_override:
            candidate = os.path.join(overrides, rel) if overrides else None
            if candidate and os.path.isfile(candidate):
                entry.update(status="override", source=candidate)
            else:
                entry.update(status="missing-override", source=None)
                missing.append(rel)
        elif original in rules.media_strip_metadata:
            entry.update(status="metadata-stripped", source=source)
        else:
            entry.update(status="copied", source=source)
        files.append(entry)
    for url in sorted(hotlinked_used):
        rel = rules.hotlinked[url]
        source = os.path.join(supplements or "", "hotlinked", os.path.basename(rel))
        if not supplements or not os.path.isfile(source):
            raise ConversionError("local copy of hotlinked image missing: %s (run fetch_supplements.py)" % source)
        if rel in inventory:
            raise ConversionError("hotlinked image would overwrite an upload: %s" % rel)
        files.append({"rel": rel, "kind": "original", "status": "hotlinked-copy", "source": source})
    return files, missing


def write_media(files, export, out, rules):
    # The export's own copies of the files that must not be published as they
    # are: the dropped files, the files awaiting edits, and every size variant
    # of either, whether inventoried or not.
    withheld = media.withheld_hashes(os.path.join(export, "uploads"), rules.media_drop | rules.media_override)
    for entry in files:
        if entry["source"] is None:
            continue
        with open(entry["source"], "rb") as handle:
            data = handle.read()
        if entry["status"] == "metadata-stripped":
            data = media.strip_jpeg_metadata(data)
        elif entry["status"] == "override":
            with open(os.path.join(export, "uploads", entry["rel"]), "rb") as handle:
                if handle.read() == data:
                    raise ConversionError("override is identical to the export file: %s" % entry["rel"])
            expected = media.variant_size(entry["rel"]) if entry["kind"] == "variant" else None
            if expected and media.image_size(data) != expected:
                raise ConversionError("override variant %s is %s, its name says %s" % (
                    entry["rel"], media.image_size(data), expected))
        if sha256(data) in withheld:
            raise ConversionError("refusing to write %s: its content is the export's unedited %s" % (
                entry["rel"], withheld[sha256(data)]))
        target = os.path.join(out, "static", "wp-content", "uploads", entry["rel"])
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as handle:
            handle.write(data)
        entry["bytes"] = len(data)
        entry["sha256"] = sha256(data)


# ---------------------------------------------------------------- main

OWNED = ["content", "static", "tag-mapping.tsv", "tag-mapping.md", "term-table.tsv", "post-tags.tsv",
         "conversion-report.json"]


def convert(export, out, rules=DEFAULT, overrides=None, supplements=None,
            skip_missing_overrides=False, force=False):
    posts, term_defs = read_wxr(find_wxr(export), rules)
    inventory = read_inventory(export)

    # The public inventory was taken from the live site; the two must agree.
    listed = {row["slug"] for row in read_tsv(os.path.join(export, "public-inventory", "posts.tsv"))}
    slugs = {p.slug for p in posts}
    if listed - rules.excluded_slugs != slugs:
        raise ConversionError("published posts differ between the export and posts.tsv: %s" % sorted(
            (listed - rules.excluded_slugs) ^ slugs))

    rows, post_tags = tagmod.build(term_defs, {p.slug: p.terms for p in posts}, rules)

    site = Site(rules, inventory, slugs, supplements)
    documents, errors = {}, []
    for post in posts:
        site.slug = post.slug
        try:
            documents[post.slug] = front_matter(post, post_tags[post.slug]) + convert_body(post.body, site)
        except ConversionError as error:
            errors.append("%s: %s" % (post.slug, error))
    if errors:
        raise ConversionError("posts that could not be converted:\n  " + "\n  ".join(errors))

    files, missing = plan_media(export, inventory, rules, overrides, supplements, site.hotlinked_used)
    if missing and not skip_missing_overrides:
        raise ConversionError(
            "images marked for editing have no replacement in --overrides:\n  " + "\n  ".join(missing)
            + "\nNothing was written. Supply the edited files, or pass --skip-missing-overrides"
              " to convert without them (they are then left out, never copied unedited).")

    # Only now is anything written.
    if os.path.isdir(out) and os.listdir(out):
        if not force:
            raise ConversionError("output directory is not empty (use --force to replace it): %s" % out)
        for name in OWNED:
            path = os.path.join(out, name)
            if os.path.isdir(path):
                shutil.rmtree(path)
            elif os.path.exists(path):
                os.remove(path)
    posts_dir = os.path.join(out, "content", "posts")
    os.makedirs(posts_dir, exist_ok=True)
    for slug, document in documents.items():
        with open(os.path.join(posts_dir, slug + ".md"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(document)
    write_media(files, export, out, rules)
    # Last line of defence, whatever flags were given: nothing under static/
    # may be a byte copy of a withheld file.
    leaked = media.find_withheld(os.path.join(out, "static"), media.withheld_hashes(
        os.path.join(export, "uploads"), rules.media_drop | rules.media_override))
    if leaked:
        shutil.rmtree(os.path.join(out, "static"))
        raise ConversionError("unedited files reached the output (static/ was removed):\n  " + "\n  ".join(
            "%s is the export's %s" % pair for pair in leaked))

    with open(os.path.join(out, "tag-mapping.tsv"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(tagmod.table_tsv(rows))
    with open(os.path.join(out, "tag-mapping.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(tagmod.table_markdown(rows, post_tags, rules))
    with open(os.path.join(out, "term-table.tsv"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(tagmod.term_table_tsv(rows))
    by_slug = {p.slug: p for p in posts}
    with open(os.path.join(out, "post-tags.tsv"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("post\told_categories\told_tags\tnew_tags\tassigned_by_hand\n")
        for slug in sorted(post_tags):
            terms = by_slug[slug].terms
            handle.write("\t".join([
                slug,
                ",".join(sorted(s for k, s in terms if k == "category")),
                ",".join(sorted(s for k, s in terms if k == "tag")),
                ",".join(post_tags[slug]),
                "yes" if slug in rules.assigned_tags and post_tags[slug] == sorted(rules.assigned_tags[slug]) else "",
            ]) + "\n")

    written = [f for f in files if f["source"] is not None]
    hosts = sorted({urlsplit(url).hostname for _, url in site.external_http})
    report = {
        "posts": len(documents),
        "media": {
            "originals_written": sum(1 for f in written if f["kind"] == "original"),
            "variants_written": sum(1 for f in written if f["kind"] == "variant"),
            "bytes_written": sum(f["bytes"] for f in written),
            "by_status": {s: sum(1 for f in files if f["status"] == s)
                          for s in sorted({f["status"] for f in files})},
            "missing_overrides": missing,
        },
        "tracking_links_decoded": site.tracking_decoded,
        "external_http_links": [{"post": slug, "url": url} for slug, url in site.external_http],
        "external_http_hosts": hosts,
        "https_upgraded_links": [{"post": slug, "url": url} for slug, url in site.https_upgraded],
        "github_links_rewritten": [{"post": slug, "url": url} for slug, url in site.github_rewritten],
        "github_links_unchanged": [{"post": slug, "url": url} for slug, url in site.github_unchanged],
        "tag_table_rows": len(rows),
        "new_tags": sorted({r["new_tag"] for r in rows if r["new_tag"]} |
                           {t for ts in post_tags.values() for t in ts}),
        "files": [{k: f.get(k) for k in ("rel", "kind", "status", "bytes", "sha256")} for f in files],
    }
    with open(os.path.join(out, "conversion-report.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("export", help="the private export folder (holds wxr/, uploads/, public-inventory/)")
    parser.add_argument("out", help="output directory; keep it outside the repository")
    parser.add_argument("--overrides", help="folder of edited replacement images, laid out as YYYY/MM/<file>")
    parser.add_argument("--supplements", help="folder written by fetch_supplements.py"
                        " (default: EXPORT/supplements)")
    parser.add_argument("--skip-missing-overrides", action="store_true",
                        help="convert even if edited images are missing; those files are left out")
    parser.add_argument("--force", action="store_true", help="replace a previous run in OUT")
    args = parser.parse_args(argv)
    export = os.path.expanduser(args.export)
    supplements = args.supplements or os.path.join(export, "supplements")
    try:
        report = convert(export, os.path.expanduser(args.out), DEFAULT,
                         overrides=args.overrides and os.path.expanduser(args.overrides),
                         supplements=os.path.expanduser(supplements),
                         skip_missing_overrides=args.skip_missing_overrides, force=args.force)
    except (ConversionError, tagmod.TagError) as error:
        print("convert: " + str(error), file=sys.stderr)
        return 2
    m = report["media"]
    print("posts written:            %d" % report["posts"])
    print("original files written:   %d" % m["originals_written"])
    print("size variants written:    %d" % m["variants_written"])
    print("media bytes written:      %d" % m["bytes_written"])
    print("media by status:          %s" % m["by_status"])
    print("tracking links decoded:   %d" % report["tracking_links_decoded"])
    print("external http:// links:   %d upgraded to https, %d on %d hosts left as http" % (
        len(report["https_upgraded_links"]), len(report["external_http_links"]), len(report["external_http_hosts"])))
    print("old-account GitHub links: %d rewritten, %d left unchanged" % (
        len(report["github_links_rewritten"]), len(report["github_links_unchanged"])))
    for entry in report["github_links_unchanged"]:
        print("  unchanged: %s (%s)" % (entry["url"], entry["post"]))
    print("tag table rows:           %d (%d new tags)" % (report["tag_table_rows"], len(report["new_tags"])))
    if m["missing_overrides"]:
        print("LEFT OUT, awaiting an edited replacement:")
        for rel in m["missing_overrides"]:
            print("  " + rel)
    return 0


if __name__ == "__main__":
    sys.exit(main())
