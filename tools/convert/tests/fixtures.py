"""Synthetic export data for the tests. Nothing here comes from a real site."""
import base64
import json
import os
import sys
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rules import Rules  # noqa: E402

OLD = "old.example"
UP = "https://www.%s/wp-content/uploads/" % OLD
HOT_URL = "http://cdn.example.net/pics/hot.jpg"

RULES = Rules(
    old_hosts=frozenset({OLD, "www." + OLD}),
    excluded_slugs=frozenset({"moving-notice"}),
    tracking_hosts=frozenset({"track.example"}),
    media_drop=frozenset({"2020/01/dropped.jpg"}),
    media_override=frozenset({"2020/01/edit.png"}),
    media_strip_metadata=frozenset({"2020/01/meta.jpg"}),
    hotlinked={HOT_URL: "2020/01/hot.jpg"},
    gists={
        "abc123": {"owner": "newuser", "file": "tool.py", "mode": "inline", "lang": "python"},
        "def456": {"owner": "newuser", "file": "big.txt", "mode": "link", "lang": ""},
    },
    https_upgrades=frozenset({"http://secure.example.com/page?x=1"}),
    github_old_owner="olduser",
    github_new_owner="newuser",
    github_repos=frozenset({"Tool", "notes"}),
    kind_categories=frozenset({"quick-notes"}),
    tag_folds={"vlans": "vlan", "net-working": "networking"},
    assigned_tags={"untagged-post": ["meta"]},
)


def tracking_url(target, host="track.example"):
    token = base64.urlsafe_b64encode(json.dumps({"account_id": "1", "url": target}).encode()).decode().rstrip("=")
    return "http://%s/c/%s" % (host, token)


def png(width, height, filler=b""):
    return (b"\x89PNG\r\n\x1a\n" + (13).to_bytes(4, "big") + b"IHDR" + width.to_bytes(4, "big")
            + height.to_bytes(4, "big") + b"\x08\x02\x00\x00\x00" + b"\x00\x00\x00\x00" + filler)


def jpeg(width, height, with_metadata=True):
    def segment(marker, payload):
        return bytes([0xFF, marker]) + (len(payload) + 2).to_bytes(2, "big") + payload
    data = b"\xff\xd8" + segment(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")
    if with_metadata:
        data += segment(0xE1, b"Exif\x00\x00owner=somebody")
        data += segment(0xED, b"Photoshop 3.0\x00caption")
        data += segment(0xFE, b"a comment")
    data += segment(0xE2, b"ICC_PROFILE\x00\x01\x01profile")
    data += segment(0xC0, b"\x08" + height.to_bytes(2, "big") + width.to_bytes(2, "big") + b"\x01\x01\x11\x00")
    data += segment(0xDA, b"\x01\x01\x00\x00\x3f\x00") + b"\x12\x34\x56" + b"\xff\xd9"
    return data


def item(slug, title, body, terms=(), status="publish", post_type="post",
         date="2020-01-02 03:04:05", gmt="2020-01-02 10:04:05"):
    cats = "".join('<category domain="%s" nicename="%s"><![CDATA[%s]]></category>' % (
        "category" if kind == "category" else "post_tag", s, s) for kind, s in terms)
    return """<item><title>%s</title>%s
<content:encoded><![CDATA[%s]]></content:encoded>
<wp:post_name>%s</wp:post_name><wp:post_date>%s</wp:post_date><wp:post_date_gmt>%s</wp:post_date_gmt>
<wp:status>%s</wp:status><wp:post_type>%s</wp:post_type>
<wp:comment><wp:comment_author_email>someone@example.org</wp:comment_author_email></wp:comment>
</item>""" % (escape(title), cats, body, slug, date, gmt, status, post_type)


def wxr(items, categories=(), tags=()):
    terms = "".join("<wp:category><wp:category_nicename>%s</wp:category_nicename><wp:cat_name>%s</wp:cat_name>"
                    "</wp:category>" % (s, escape(n)) for s, n in categories)
    terms += "".join("<wp:tag><wp:tag_slug>%s</wp:tag_slug><wp:tag_name>%s</wp:tag_name></wp:tag>" % (
        s, escape(n)) for s, n in tags)
    return """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/"
 xmlns:wp="http://wordpress.org/export/1.2/"><channel><title>Old</title>%s%s</channel></rss>""" % (
        terms, "".join(items))


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb" if isinstance(data, bytes) else "w") as handle:
        handle.write(data)


# The uploads of the synthetic site: path under uploads/ -> (class, bytes).
UPLOADS = {
    "2020/01/plain.png": ("original", png(40, 30, b"plain")),
    "2020/01/photo.jpg": ("original", jpeg(900, 600, False)),
    "2020/01/photo-300x200.jpg": ("variant-known", jpeg(300, 200, False)),
    "2020/01/dropped.jpg": ("original", jpeg(800, 600, False) + b"d"),
    "2020/01/dropped-300x225.jpg": ("variant-known", jpeg(300, 225, False) + b"d"),
    "2020/01/edit.png": ("original", png(600, 400, b"secret")),
    "2020/01/edit-300x200.png": ("variant-known", png(300, 200, b"secret")),
    "2020/01/meta.jpg": ("original", jpeg(64, 64, True)),
    "2020/01/manual.pdf": ("original", b"%PDF-1.4 synthetic"),
}

MAIN_BODY = """Opening line
second line with <strong>bold</strong> and a <a href="#target">jump</a>.

<a href="%(up)s2020/01/plain.png"><img class="aligncenter size-full wp-image-1" src="%(up)s2020/01/plain.png" alt="Plain" width="40" height="30" /></a>

[caption id="attachment_2" align="aligncenter" width="300"]<a href="%(up)s2020/01/photo.jpg"><img class="size-medium wp-image-2" src="%(up)s2020/01/photo-300x200.jpg" alt="Photo" width="300" height="200" /></a> A caption[/caption]

[caption id="attachment_3" align="aligncenter" width="300"]<img class="size-medium wp-image-3" src="%(up)s2020/01/dropped-300x225.jpg" alt="Gone" width="300" height="225" /> Dropped caption[/caption]

<a href="%(up)s2020/01/edit.png"><img class="aligncenter size-full wp-image-4" src="%(up)s2020/01/edit.png" alt="Edited" width="600" height="400" /></a>
<img class="aligncenter size-full wp-image-5" src="%(up)s2020/01/meta.jpg" alt="Meta" width="64" height="64" />
<img class="aligncenter" src="%(hot)s" alt="" />
<h2 id="target">Heading &amp; more</h2>
<pre class="lang:ps decode:true">Get-Thing | Where { $_ -gt 1 &amp;&amp; $x -lt 2 }</pre>
See the <a href="http://www.%(old)s/wp-content/uploads/2020/01/manual.pdf">manual</a>, the <a href="http://%(old)s/second-post/">other post</a>, a <a href="%(track)s">tracked link</a> and <a href="http://plain.example.com/page">plain http</a>.
<script src="https://gist.github.com/olduser/abc123.js"></script>
<ul>
 	<li>one</li>
 	<li>two</li>
</ul>
<blockquote>quoted</blockquote>""" % {"up": UP, "old": OLD, "hot": HOT_URL,
                                        "track": tracking_url("https://video.example/1?__s=abc")}


def make_export(root, extra_items=()):
    """Write a small synthetic export under root and return its path."""
    export = os.path.join(root, "export")
    items = [
        item("main-post", 'Main: "quotes" & more', MAIN_BODY,
             [("category", "networking"), ("category", "quick-notes"), ("tag", "vlans"), ("tag", "once")]),
        item("second-post", "Second", "Just text.", [("category", "networking"), ("tag", "vlan")]),
        item("untagged-post", "Untagged", "Nothing here.", [("category", "quick-notes")]),
        item("moving-notice", "We moved", "Gone.", [("category", "networking")]),
        item("secret-post", "Private", "Hidden.", [("category", "networking")], status="private"),
        item("about", "About", "A page.", post_type="page"),
    ] + list(extra_items)
    write(os.path.join(export, "wxr", "export.xml"), wxr(
        items,
        categories=[("networking", "Networking"), ("quick-notes", "Quick Notes"), ("unused", "Unused")],
        tags=[("vlan", "vlan"), ("vlans", "vlans"), ("once", "once")]))
    for rel, (_, data) in UPLOADS.items():
        write(os.path.join(export, "uploads", rel), data)
    write(os.path.join(export, "uploads", "2020/01/not-inventoried.png"), png(1, 1))
    inv = os.path.join(export, "public-inventory")
    write(os.path.join(inv, "content-upload-refs.tsv"), "path\tclass\treferenced_by\n" + "".join(
        "wp-content/uploads/%s\t%s\tmain-post\n" % (rel, cls) for rel, (cls, _) in sorted(UPLOADS.items())))
    slugs = ["main-post", "second-post", "untagged-post", "moving-notice"] + [
        i.split("<wp:post_name>")[1].split("<")[0] for i in extra_items]
    write(os.path.join(inv, "posts.tsv"), "id\tslug\n" + "".join("1\t%s\n" % s for s in slugs))
    supplements = os.path.join(export, "supplements")
    write(os.path.join(supplements, "gists", "abc123", "tool.py"), "import this\nprint('<hi> & bye')\n")
    write(os.path.join(supplements, "hotlinked", "hot.jpg"), jpeg(20, 10, False) + b"hot")
    return export


def make_overrides(root):
    overrides = os.path.join(root, "overrides")
    write(os.path.join(overrides, "2020/01/edit.png"), png(500, 300, b"redacted"))
    write(os.path.join(overrides, "2020/01/edit-300x200.png"), png(300, 200, b"redacted"))
    return overrides


# ---------------------------------------------------------------- comments
# Invented people and addresses only (example.org, TEST-NET ranges).

def comment(cid, author, text, parent=0, approved="1", kind="comment", user=0, akismet="false",
            date="2020-02-03 10:00:00", gmt="2020-02-03 17:00:00",
            email="visitor@mail.example.org", url="http://visitor-site.example.net/me", ip="203.0.113.77"):
    """One <wp:comment>, with every private field filled in so a leak shows."""
    meta = "" if akismet is None else (
        "<wp:commentmeta><wp:meta_key>akismet_result</wp:meta_key><wp:meta_value>%s</wp:meta_value>"
        "</wp:commentmeta>" % akismet)
    meta += ("<wp:commentmeta><wp:meta_key>akismet_history</wp:meta_key>"
             "<wp:meta_value>a:1:{s:4:\"user\";s:9:\"secretmod\";}</wp:meta_value></wp:commentmeta>")
    return """<wp:comment><wp:comment_id>%d</wp:comment_id>
<wp:comment_author><![CDATA[%s]]></wp:comment_author>
<wp:comment_author_email>%s</wp:comment_author_email>
<wp:comment_author_url>%s</wp:comment_author_url>
<wp:comment_author_IP>%s</wp:comment_author_IP>
<wp:comment_date>%s</wp:comment_date><wp:comment_date_gmt>%s</wp:comment_date_gmt>
<wp:comment_content><![CDATA[%s]]></wp:comment_content>
<wp:comment_approved>%s</wp:comment_approved><wp:comment_type>%s</wp:comment_type>
<wp:comment_parent>%d</wp:comment_parent><wp:comment_user_id>%d</wp:comment_user_id>%s</wp:comment>""" % (
        cid, author, email, url, ip, date, gmt, text, approved, kind, parent, user, meta)


def commented_item(slug, comments, status="publish", post_type="post"):
    return """<item><title>%s</title><wp:post_name>%s</wp:post_name>
<wp:status>%s</wp:status><wp:post_type>%s</wp:post_type>%s</item>""" % (
        slug, slug, status, post_type, "".join(comments))


def comments_wxr(items):
    """An export whose only author is user 1."""
    return """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/"
 xmlns:wp="http://wordpress.org/export/1.2/"><channel><title>Old</title>
<wp:author><wp:author_id>1</wp:author_id><wp:author_login>owner</wp:author_login>
<wp:author_email>owner@mail.example.org</wp:author_email></wp:author>%s</channel></rss>""" % "".join(items)


def migrated_post(slug, migrated=True):
    return '---\ntitle: "%s"\nurl: "/%s/"\n%s---\nBody.\n' % (slug, slug, "migrated: true\n" if migrated else "")
