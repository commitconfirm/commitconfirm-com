"""End to end on a synthetic export: the converter's output and each verifier point."""
import json
import os
import shutil
import tempfile
import unittest

import fixtures
from fixtures import RULES
import convert as conv
import verify as ver
from htmlmd import ConversionError

PAGE = """<!doctype html><html><head><title>t</title><style>p{}</style></head><body><main>
<h2 class="post">%(title)s</h2>%(body)s<div class="post-date">January 2, 2020</div></main></body></html>"""

MAIN_HTML = """
<p>Opening line<br>second line with <strong>bold</strong> and a <a href="#target">
   jump
</a>.</p>
<p><a href="/wp-content/uploads/2020/01/plain.png"><img src="/wp-content/uploads/2020/01/plain.png" alt="Plain"></a></p>
<figure><a href="/wp-content/uploads/2020/01/photo.jpg"><img src="/wp-content/uploads/2020/01/photo.jpg" alt="Photo"></a>
<figcaption>A caption</figcaption></figure>
<p><img src="/wp-content/uploads/2020/01/edit.png" alt="Edited"><br><img src="/wp-content/uploads/2020/01/meta.jpg" alt="Meta">
<br><img src="/wp-content/uploads/2020/01/hot.jpg" alt=""></p>
<h2 id="target">Heading &amp; more</h2>
<div class="highlight"><pre><code class="language-powershell" data-lang="powershell"><span>Get-Thing</span> | Where { $_ -gt 1 &amp;&amp; $x -lt 2 }
</code></pre></div>
<p>See the <a href="/wp-content/uploads/2020/01/manual.pdf">manual</a>, the <a href="/second-post/">other post</a>,
a <a href="https://video.example/1">tracked link</a> and <a href="http://plain.example.com/page">plain http</a>.</p>
<div class="highlight"><pre><code class="language-python" data-lang="python">import this
print('&lt;hi&gt; &amp; bye')
</code></pre></div>
<p><a href="https://gist.github.com/newuser/abc123">tool.py on GitHub Gist</a></p>
<ul><li>one</li><li>two</li></ul>
<blockquote><p>quoted</p></blockquote>
"""


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.export = fixtures.make_export(self.tmp.name)
        self.overrides = fixtures.make_overrides(self.tmp.name)
        self.out = os.path.join(self.tmp.name, "out")
        self.supplements = os.path.join(self.export, "supplements")
        self.report = conv.convert(self.export, self.out, RULES, overrides=self.overrides,
                                   supplements=self.supplements)

    def path(self, *parts):
        return os.path.join(self.out, *parts)

    def read(self, *parts):
        with open(self.path(*parts), encoding="utf-8") as handle:
            return handle.read()

    def build_public(self):
        public = os.path.join(self.tmp.name, "public")
        shutil.copytree(self.path("static"), public)
        pages = {"main-post": ("Main", MAIN_HTML), "second-post": ("Second", "<p>Just text.</p>"),
                 "untagged-post": ("Untagged", "<p>Nothing here.</p>")}
        for slug, (title, body) in pages.items():
            fixtures.write(os.path.join(public, slug, "index.html"), PAGE % {"title": title, "body": body})
        log = os.path.join(self.tmp.name, "hugo.log")
        fixtures.write(log, "Start building sites\nTotal in 20 ms\n")
        return public, log

    def verify(self, **kwargs):
        return ver.verify(self.export, self.out, RULES, supplements=self.supplements,
                          base_url="https://new.example", **kwargs)

    def failures(self, results, point):
        return [problem for _, problem in results.points[point]["failures"]]

    # ---- the converter

    def test_only_published_migrating_posts_are_written(self):
        self.assertEqual(sorted(os.listdir(self.path("content", "posts"))),
                         ["main-post.md", "second-post.md", "untagged-post.md"])
        self.assertEqual(self.report["posts"], 3)

    def test_front_matter(self):
        head = self.read("content", "posts", "main-post.md").split("---\n")[1]
        self.assertEqual(head, 'title: "Main: \\"quotes\\" & more"\ndate: 2020-01-02T03:04:05-07:00\n'
                               'url: "/main-post/"\nmigrated: true\ntags: ["networking", "vlan"]\n')

    def test_commenter_details_never_reach_the_output(self):
        for root, _, files in os.walk(self.out):
            for name in files:
                with open(os.path.join(root, name), "rb") as handle:
                    self.assertNotIn(b"someone@example.org", handle.read())

    def test_media_tree(self):
        base = self.path("static", "wp-content", "uploads", "2020", "01")
        self.assertEqual(sorted(os.listdir(base)), [
            "edit-300x200.png", "edit.png", "hot.jpg", "manual.pdf", "meta.jpg",
            "photo-300x200.jpg", "photo.jpg", "plain.png"])           # dropped.* and the uninventoried file are absent
        with open(os.path.join(base, "edit.png"), "rb") as handle:
            self.assertEqual(handle.read(), fixtures.png(500, 300, b"redacted"))
        with open(os.path.join(base, "meta.jpg"), "rb") as handle:
            self.assertEqual(handle.read(), fixtures.jpeg(64, 64, False))
        with open(os.path.join(base, "photo-300x200.jpg"), "rb") as handle:
            self.assertEqual(handle.read(), fixtures.UPLOADS["2020/01/photo-300x200.jpg"][1])
        self.assertEqual(self.report["media"]["by_status"], {
            "copied": 4, "dropped": 2, "hotlinked-copy": 1, "metadata-stripped": 1, "override": 2})
        self.assertEqual(self.report["media"]["originals_written"], 6)
        self.assertEqual(self.report["media"]["variants_written"], 2)

    def test_dropped_image_is_gone_from_its_post(self):
        body = self.read("content", "posts", "main-post.md")
        self.assertNotIn("dropped", body.lower())

    def test_missing_override_fails_loudly_naming_the_file_and_writes_nothing(self):
        out = os.path.join(self.tmp.name, "out2")
        os.remove(os.path.join(self.overrides, "2020/01/edit-300x200.png"))
        with self.assertRaises(ConversionError) as caught:
            conv.convert(self.export, out, RULES, overrides=self.overrides, supplements=self.supplements)
        self.assertIn("2020/01/edit-300x200.png", str(caught.exception))
        self.assertNotIn("2020/01/edit.png\n", str(caught.exception))
        self.assertFalse(os.path.exists(out))
        with self.assertRaises(ConversionError):
            conv.convert(self.export, out, RULES, overrides=None, supplements=self.supplements)

    def test_skipping_missing_overrides_leaves_the_files_out(self):
        out = os.path.join(self.tmp.name, "out3")
        report = conv.convert(self.export, out, RULES, supplements=self.supplements, skip_missing_overrides=True)
        self.assertEqual(report["media"]["missing_overrides"], ["2020/01/edit-300x200.png", "2020/01/edit.png"])
        self.assertFalse(os.path.exists(os.path.join(out, "static/wp-content/uploads/2020/01/edit.png")))

    def test_unedited_override_is_refused(self):
        shutil.copy(os.path.join(self.export, "uploads/2020/01/edit.png"), os.path.join(self.overrides, "2020/01/edit.png"))
        with self.assertRaises(ConversionError):
            conv.convert(self.export, os.path.join(self.tmp.name, "out4"), RULES, overrides=self.overrides,
                         supplements=self.supplements)

    def test_override_variant_of_the_wrong_size_is_refused(self):
        fixtures.write(os.path.join(self.overrides, "2020/01/edit-300x200.png"), fixtures.png(301, 200, b"redacted"))
        with self.assertRaises(ConversionError):
            conv.convert(self.export, os.path.join(self.tmp.name, "out5"), RULES, overrides=self.overrides,
                         supplements=self.supplements)

    def test_no_unedited_variant_is_written_under_any_flag(self):
        # The export holds more variants of the edited image than the inventory lists.
        extra = fixtures.png(150, 150, b"secret")
        fixtures.write(os.path.join(self.export, "uploads/2020/01/edit-150x150.png"), extra)
        fixtures.write(os.path.join(self.overrides, "2020/01/edit-150x150.png"), fixtures.png(150, 150, b"redacted"))
        runs = {
            "overrides": dict(overrides=self.overrides),
            "overrides, skip flag": dict(overrides=self.overrides, skip_missing_overrides=True),
            "no overrides, skip flag": dict(skip_missing_overrides=True),
            "empty overrides folder, skip flag": dict(overrides=os.path.join(self.tmp.name, "none"),
                                                      skip_missing_overrides=True),
        }
        unedited = {data for rel, (_, data) in fixtures.UPLOADS.items() if "/edit" in rel or "/dropped" in rel} | {extra}
        for label, options in runs.items():
            out = os.path.join(self.tmp.name, "any-" + label.replace(" ", "-").replace(",", ""))
            conv.convert(self.export, out, RULES, supplements=self.supplements, force=True, **options)
            written = {}
            for root, _, names in os.walk(out):
                for name in names:
                    with open(os.path.join(root, name), "rb") as handle:
                        written[name] = handle.read()
            self.assertFalse(unedited & set(written.values()), label)
            self.assertNotIn("edit-150x150.png", written, label)       # not inventoried: never published
            self.assertNotIn("dropped.jpg", written, label)

    def test_override_that_is_another_unedited_export_file_is_refused(self):
        # Same pixel size as the name says, different bytes from its namesake, but still an unedited export file.
        fixtures.write(os.path.join(self.export, "uploads/2020/01/edit-600x400.png"), fixtures.png(300, 200, b"secret3"))
        fixtures.write(os.path.join(self.overrides, "2020/01/edit-300x200.png"), fixtures.png(300, 200, b"secret3"))
        out = os.path.join(self.tmp.name, "out7")
        with self.assertRaises(ConversionError) as caught:
            conv.convert(self.export, out, RULES, overrides=self.overrides, supplements=self.supplements)
        self.assertIn("edit-600x400.png", str(caught.exception))
        self.assertFalse(os.path.exists(os.path.join(out, "static/wp-content/uploads/2020/01/edit-300x200.png")))

    def test_non_empty_output_needs_force(self):
        with self.assertRaises(ConversionError):
            conv.convert(self.export, self.out, RULES, overrides=self.overrides, supplements=self.supplements)
        conv.convert(self.export, self.out, RULES, overrides=self.overrides, supplements=self.supplements, force=True)

    def test_tag_table_and_report(self):
        table = self.read("tag-mapping.tsv").split("\n")
        self.assertEqual(table[0], "type\told_slug\told_name\tposts\tnew_tag\trule\tredirect_to")
        self.assertEqual(len(table) - 2, 6)
        self.assertIn("untagged-post\tquick-notes\t\tmeta\tyes", self.read("post-tags.tsv"))
        self.assertEqual(self.report["tracking_links_decoded"], 1)
        self.assertEqual(self.report["external_http_hosts"], ["plain.example.com"])
        self.assertEqual(json.loads(self.read("conversion-report.json"))["posts"], 3)
        self.assertEqual(self.read("term-table.tsv").split("\n")[:3],
                         ["taxonomy\tslug\ttag", "category\tnetworking\tnetworking", "category\tquick-notes\t"])
        page = self.read("tag-mapping.md")
        self.assertIn("| vlans (`vlans`) | tag | 1 | `vlan` |", page)
        self.assertIn("| Unused (`unused`) | category | 0 | dropped |", page)
        self.assertIn("- `vlans` into `vlan` (kept as `vlan`)", page)
        self.assertIn("- `/untagged-post/`: `meta`", page)

    def test_posts_tsv_must_agree_with_the_export(self):
        fixtures.write(os.path.join(self.export, "public-inventory", "posts.tsv"), "id\tslug\n1\tmain-post\n")
        with self.assertRaises(ConversionError):
            conv.convert(self.export, os.path.join(self.tmp.name, "out6"), RULES, overrides=self.overrides,
                         supplements=self.supplements)

    # ---- the verifier

    def test_without_a_build_the_build_points_are_skipped_not_passed(self):
        results = self.verify()
        self.assertFalse(results.failed())
        for point in (2, 8, 9):
            self.assertTrue(results.points[point]["skipped"])
            self.assertEqual(results.points[point]["pass"], 0)
        for point in (1, 3, 4, 5, 6, 7):
            self.assertEqual((results.points[point]["pass"], results.points[point]["fail"]), (3, 0), point)

    def test_all_nine_points_pass_on_a_good_build(self):
        public, log = self.build_public()
        results = self.verify(public=public, hugo_log=log)
        self.assertEqual({n: p["failures"] for n, p in results.points.items() if p["failures"]}, {})
        self.assertEqual([results.points[n]["pass"] for n in range(1, 10)], [3, 3, 3, 3, 3, 3, 3, 1, 1])

    def edit_post(self, old, new, slug="main-post"):
        text = self.read("content", "posts", slug + ".md")
        self.assertIn(old, text)
        fixtures.write(self.path("content", "posts", slug + ".md"), text.replace(old, new))

    def test_point_1_catches_a_changed_title_date_url_marker_and_tags(self):
        self.edit_post('"quotes\\"', "'quotes'")
        self.edit_post("03:04:05-07:00", "03:04:05+00:00")
        self.edit_post('url: "/main-post/"', 'url: "/posts/main-post/"')
        self.edit_post("migrated: true\n", "")
        self.edit_post('["networking", "vlan"]', '["networking"]')
        self.assertEqual(len(self.failures(self.verify(), 1)), 5)

    def test_point_2_catches_changed_text(self):
        public, log = self.build_public()
        page = os.path.join(public, "main-post", "index.html")
        with open(page) as handle:
            text = handle.read()
        fixtures.write(page, text.replace("Opening line", "Opening **line"))
        problems = self.failures(self.verify(public=public, hugo_log=log), 2)
        self.assertEqual(len(problems), 1)
        self.assertIn("text differs", problems[0])

    def test_point_3_catches_a_lost_link_and_a_lost_list_item(self):
        self.edit_post("[manual](/wp-content/uploads/2020/01/manual.pdf)", "manual")
        self.edit_post("- two\n", "")
        self.assertEqual(self.failures(self.verify(), 3),
                         ["links: source 6, converted 5", "list items: source 2, converted 1"])

    def test_point_3_counts_a_rewritten_github_link_as_the_same_link(self):
        root = os.path.join(self.tmp.name, "gh")
        body = ('<a href="https://github.com/olduser/tool">https://github.com/olduser/tool</a> and '
                '<a href="https://github.com/olduser/vanished">gone</a>')
        export = fixtures.make_export(root, [fixtures.item("gh-post", "GH", body, [("category", "networking")])])
        out = os.path.join(root, "out")
        report = conv.convert(export, out, RULES, overrides=fixtures.make_overrides(root),
                              supplements=os.path.join(export, "supplements"))
        self.assertEqual([e["url"] for e in report["github_links_rewritten"]], ["https://github.com/newuser/tool"])
        self.assertEqual([e["url"] for e in report["github_links_unchanged"]], ["https://github.com/olduser/vanished"])
        results = ver.verify(export, out, RULES, supplements=os.path.join(export, "supplements"))
        self.assertEqual(self.failures(results, 3), [])
        self.assertEqual(results.points[3]["pass"], 4)

    def test_point_4_catches_changed_code_and_a_wrong_language(self):
        self.edit_post("$_ -gt 1 &&", "$_ -gt 1 &amp;&amp;")
        self.edit_post("```powershell", "```bash")
        self.assertEqual(len(self.failures(self.verify(), 4)), 3)

    def test_point_5_catches_a_missing_a_changed_and_an_unedited_file(self):
        base = self.path("static", "wp-content", "uploads", "2020", "01")
        os.remove(os.path.join(base, "plain.png"))
        fixtures.write(os.path.join(base, "photo.jpg"), b"changed")
        shutil.copy(os.path.join(self.export, "uploads/2020/01/edit.png"), os.path.join(base, "edit.png"))
        problems = self.failures(self.verify(), 5)
        self.assertEqual(len(problems), 4)               # the unedited file is caught by the post and by the tree scan
        self.assertTrue(any("must be an edited replacement" in p for p in problems))
        self.assertTrue(any("is the export's unedited 2020/01/edit.png" in p for p in problems))

    def test_point_5_catches_an_unedited_file_anywhere_in_the_output(self):
        fixtures.write(os.path.join(self.export, "uploads/2020/01/edit-150x150.png"), fixtures.png(150, 150, b"secret"))
        self.assertIn("confirmed", self.verify().points[5]["notes"][0])
        # An uninventoried variant of an edited image, and a dropped photo under another name.
        shutil.copy(os.path.join(self.export, "uploads/2020/01/edit-150x150.png"),
                    self.path("static", "wp-content", "uploads", "2020", "01", "edit-150x150.png"))
        shutil.copy(os.path.join(self.export, "uploads/2020/01/dropped.jpg"), self.path("static", "renamed.jpg"))
        results = self.verify()
        problems = [p for s, p in results.points[5]["failures"] if s == "(media tree)"]
        self.assertEqual(len(problems), 2)
        self.assertIn("FAILED", results.points[5]["notes"][0])
        public, log = self.build_public()                      # the copies are carried into the build
        problems = [p for s, p in self.verify(public=public, hugo_log=log).points[5]["failures"] if s == "(media tree)"]
        self.assertEqual(len(problems), 4)

    def test_point_6_catches_each_forbidden_string(self):
        self.edit_post("Opening line", 'Opening https://www.old.example/x track.example [caption lang:ps decode:true '
                       '<script <iframe style="x" mce_y ![v](/wp-content/uploads/2020/01/photo-300x200.jpg) '
                       '![h](http://www.old.example/wp-content/uploads/2020/01/plain.png)')
        problems = self.failures(self.verify(), 6)
        for needle in ("old site host", "tracking-redirect host", "[caption", "lang:", "decode:true", "<script",
                       "<iframe", "style=", "mce_", "resized variant", "http:// asset URL"):
            self.assertTrue(any(needle in p for p in problems), needle)

    BAD = 'https://www.old.example/x track.example [caption lang:ps decode:true <script <iframe style="x" mce_y'

    def test_point_6_allows_forbidden_strings_inside_a_fenced_code_block(self):
        # Point 4 wins there: the block must match the source, whatever it says.
        self.edit_post("Get-Thing |", self.BAD + " Get-Thing |")
        results = self.verify()
        self.assertEqual(self.failures(results, 6), [])
        self.assertEqual(len(self.failures(results, 4)), 1)      # and point 4 still guards the block

    def test_point_6_exemption_ends_with_the_fence(self):
        self.edit_post("- one\n", "- one\n\n````\n```\n" + self.BAD + "\n```\n````\n\n" + self.BAD + "\n\n")
        import re
        lines = {re.search(r" on line (\d+): ", p).group(1) for p in self.failures(self.verify(), 6)}
        self.assertEqual(len(lines), 1)                          # only the line after the closing fence

    def with_opening(self, text):
        original = self.read("content", "posts", "main-post.md")
        fixtures.write(self.path("content", "posts", "main-post.md"), original.replace("Opening line", text))
        try:
            return self.verify()
        finally:
            fixtures.write(self.path("content", "posts", "main-post.md"), original)

    def test_point_6_other_strings_still_fail_outside_code_blocks(self):
        cases = {
            "prose": "See track.example for more.",
            "inline code": "Run `fetch [caption x` now.",
            "inline HTML": '<span style="color: red;">alarm</span>',
            "link target": "[here](http://track.example/c/abc)",
            "shortcode": '{{< img src="/wp-content/uploads/2020/01/plain.png" alt="x" caption="mce_y" >}}',
            "fence info line": "```lang:ps\nx\n```",
        }
        for where, text in cases.items():
            self.assertEqual(len(self.failures(self.with_opening(text), 6)), 1, where)

    def test_point_6_old_domain_as_a_live_reference_fails(self):
        cases = {
            "link target": "[here](https://www.old.example/second-post/)",
            "bracketed link target": "[here](<https://old.example/a (b)>)",
            "image source": "![x](https://old.example/pic.png)",
            "shortcode src": '{{< img src="https://www.old.example/pic.png" alt="x" >}}',
            "shortcode link": '{{< img src="/wp-content/uploads/2020/01/plain.png" alt="x" link="https://old.example/p.png" >}}',
            "raw href": '<a href="https://WWW.OLD.EXAMPLE/x">x</a>',
            "raw src": '<img src="https://old.example/pic.png" alt="x">',
            "other URL attribute": '<video poster="https://old.example/p.png"></video>',
        }
        for where, text in cases.items():
            problems = self.failures(self.with_opening(text), 6)
            self.assertEqual(len([p for p in problems if "live reference" in p]), 1, where)
        self.edit_post('url: "/main-post/"', 'url: "https://www.old.example/main-post/"')
        self.assertEqual(len([p for p in self.failures(self.verify(), 6) if "live reference" in p]), 1, "front matter")

    def test_point_6_old_domain_as_plain_text_is_allowed_and_counted(self):
        text = ('The rule matches "www.old.example/" and `fetch http://old.example/cert.pem`.\n\n'
                '![Shows "www.old.example/" removed](/wp-content/uploads/2020/01/plain.png)\n\n'
                '{{< img src="/wp-content/uploads/2020/01/plain.png" alt="x" caption="from old.example" >}}\n\n'
                "[old.example](https://new.example/)\n\n```\ncurl https://old.example/\n```")
        results = self.with_opening(text)
        self.assertEqual(self.failures(results, 6), [])
        self.assertEqual(results.points[6]["info"],
                         [("main-post", "6 plain-text mentions of the old domain (allowed)")])

    def test_point_6_counts_mentions_apart_from_live_references(self):
        results = self.with_opening("[www.old.example](https://www.old.example/second-post/) and old.example")
        self.assertEqual(len(self.failures(results, 6)), 1)
        self.assertEqual(results.points[6]["info"], [("main-post", "2 plain-text mentions of the old domain (allowed)")])

    def test_point_2_allows_a_rewritten_github_link_label(self):
        root = os.path.join(self.tmp.name, "gh2")
        old, new = "https://github.com/olduser/tool/tree/main", "https://github.com/newuser/tool/tree/main"
        body = 'Code: <a href="%s">%s</a> or <a href="https://github.com/olduser/notes">olduser notes</a>.' % (old, old)
        export = fixtures.make_export(root, [fixtures.item("gh-post", "GH", body, [("category", "networking")])])
        out, supplements = os.path.join(root, "out"), os.path.join(export, "supplements")
        conv.convert(export, out, RULES, overrides=fixtures.make_overrides(root), supplements=supplements)
        with open(os.path.join(out, "content", "posts", "gh-post.md")) as handle:
            self.assertIn("[%s](%s)" % (new, new), handle.read())
        public = os.path.join(root, "public")

        def result(label):
            page = '<p>Code: <a href="%s">%s</a> or <a href="https://github.com/newuser/notes">olduser notes</a>.</p>' % (new, label)
            fixtures.write(os.path.join(public, "gh-post", "index.html"), PAGE % {"title": "GH", "body": page})
            results = ver.verify(export, out, RULES, public=public, supplements=supplements)
            return [p for s, p in results.points[2]["failures"] if s == "gh-post"]

        self.assertEqual(result(new), [])                 # the label follows the new address
        self.assertEqual(len(result(old)), 1)             # the old label is no longer what is expected

    def test_point_7_catches_a_fragment_with_no_id(self):
        self.edit_post(" {#target}", "")
        self.assertEqual(self.failures(self.verify(), 7), ["#target has no matching id in the Markdown"])

    def test_point_8_catches_a_warning_and_a_broken_internal_link(self):
        public, log = self.build_public()
        fixtures.write(log, "WARN  something deprecated\n")
        os.remove(os.path.join(public, "second-post", "index.html"))
        problems = self.failures(self.verify(public=public, hugo_log=log), 8)
        self.assertTrue(any("WARN" in p for p in problems))
        self.assertTrue(any("/second-post/" in p for p in problems))

    def test_point_9_catches_a_missing_old_path_and_a_published_dropped_file(self):
        public, log = self.build_public()
        os.remove(os.path.join(public, "wp-content/uploads/2020/01/photo-300x200.jpg"))
        fixtures.write(os.path.join(public, "wp-content/uploads/2020/01/dropped.jpg"), b"x")
        problems = self.failures(self.verify(public=public, hugo_log=log), 9)
        self.assertEqual(len(problems), 2)


if __name__ == "__main__":
    unittest.main()
