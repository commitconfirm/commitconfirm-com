"""The comments data file: what the script keeps, what it must never write,
and a guard on the committed file. Every fixture is invented."""
import json
import os
import re
import tempfile
import unittest

import fixtures
from fixtures import comment, commented_item, comments_wxr, migrated_post
import comments as com
import verify as ver
from htmlmd import ConversionError

ALLOWED_KEYS = {"id", "parent", "name", "date", "text", "author"}


def private_data_problems(text):
    """What the published data file must not contain, found in its raw text."""
    problems = []
    if com.EMAIL.search(text):
        problems.append("an email address")
    if re.search(r"http|ftp://", text, re.I):
        problems.append("a URL (or the word http)")
    public = [address for address, private in com.ipv4_addresses(text) if not private]
    if public:
        problems.append("an IPv4 address")
    if com.ipv6_addresses(text):
        problems.append("an IPv6 address")
    if com.phone_numbers(text):
        problems.append("a phone number")
    return problems


def build(items, slugs=("kept-post",), drop_ids=frozenset(), text_rules=None):
    with tempfile.TemporaryDirectory() as root:
        path = os.path.join(root, "export.xml")
        fixtures.write(path, comments_wxr(items))
        return com.build(path, set(slugs), drop_ids, text_rules or {}, fixtures.RULES)


class Selection(unittest.TestCase):
    def setUp(self):
        self.data, self.report = build([
            commented_item("kept-post", [
                comment(10, "Ada Lovelace", "First!"),
                comment(11, "owner", "Thanks.", parent=10, user=1, akismet=None,
                        date="2020-02-03 23:30:00", gmt="2020-02-04 06:30:00"),
                comment(12, "Pending Person", "Waiting.", approved="0"),
                comment(13, "Spammer", "Buy.", approved="spam"),
                comment(14, "Trashed", "Gone.", approved="trash"),
                comment(15, "Other Blog", "[...] linked [...]", kind="pingback"),
                comment(16, "Track", "[...] tracked [...]", kind="trackback"),
                comment(17, "Win BTC now", "x1y2z3", akismet=None),
                comment(18, "Flagged", "Caught.", akismet="true"),
                comment(19, "Bo", "Reply to the pending one.", parent=12),
                comment(20, "Subscriber", "Logged in, not the author.", user=7),
            ]),
            commented_item("moving-notice", [comment(30, "Cy", "On a post that did not migrate.")]),
            commented_item("about", [comment(31, "Di", "On a page.")], post_type="page"),
        ])

    def test_keeps_only_genuine_approved_comments(self):
        self.assertEqual(list(self.data), ["kept-post"])
        self.assertEqual([c["id"] for c in self.data["kept-post"]], [10, 19, 20, 11])

    def test_entry_holds_only_the_decided_fields(self):
        for entry in self.data["kept-post"]:
            self.assertEqual(set(entry), ALLOWED_KEYS)
        first = self.data["kept-post"][0]
        self.assertEqual(first, {"id": 10, "parent": 0, "name": "Ada", "date": "2020-02-03T10:00:00-07:00",
                                 "text": "First!", "author": False})

    def test_author_reply_is_marked_and_threaded(self):
        reply = self.data["kept-post"][-1]
        self.assertEqual((reply["author"], reply["parent"], reply["date"]),
                         (True, 10, "2020-02-03T23:30:00-07:00"))
        self.assertFalse(any(c["author"] for c in self.data["kept-post"][:-1]))

    def test_reply_to_an_unpublished_comment_becomes_top_level(self):
        orphan = [c for c in self.data["kept-post"] if c["id"] == 19][0]
        self.assertEqual(orphan["parent"], 0)
        self.assertTrue(any(f[2] == 19 and "parent" in f[3] for f in self.report["flags"]))

    def test_counts_by_reason(self):
        self.assertEqual(self.report["total"], 13)
        self.assertEqual(self.report["kept"], 4)
        self.assertEqual(self.report["kept_by_author"], 1)
        self.assertEqual(self.report["dropped"], {
            com.NOT_APPROVED: 3, com.NOT_COMMENT: 2, com.NO_AKISMET_PASS: 2, com.NOT_MIGRATED: 2})

    def test_no_private_field_reaches_the_output_or_the_report(self):
        out = com.dump(self.data) + com.format_report(self.report)
        for leak in ("example.org", "example.net", "203.0.113", "secretmod", "Lovelace", "Spammer", "Pending",
                     "Trashed", "Other Blog", "linked", "Win BTC", "x1y2z3", "Caught", "akismet_history"):
            self.assertNotIn(leak, out)
        self.assertEqual(private_data_problems(com.dump(self.data)), [])

    def test_owner_drop_list(self):
        data, report = build([commented_item("kept-post", [comment(10, "Ada", "One."), comment(11, "Bo", "Two.")])],
                             drop_ids=frozenset({11}))
        self.assertEqual([c["id"] for c in data["kept-post"]], [10])
        self.assertEqual(report["dropped"], {com.OWNER_DROPPED: 1})

    def test_migrated_slugs_come_from_front_matter(self):
        with tempfile.TemporaryDirectory() as root:
            fixtures.write(os.path.join(root, "kept-post.md"), migrated_post("kept-post"))
            fixtures.write(os.path.join(root, "new-post.md"), migrated_post("new-post", migrated=False))
            fixtures.write(os.path.join(root, "bundle", "index.md"), migrated_post("bundle"))
            self.assertEqual(com.migrated_slugs(root), {"kept-post"})


class Names(unittest.TestCase):
    def test_first_word_only(self):
        self.assertEqual(com.display_name("Ada Lovelace")[0], "Ada")
        self.assertEqual(com.display_name("  handle_99 ")[0], "handle_99")
        self.assertEqual(com.display_name("Ada, Countess")[0], "Ada")

    def test_names_that_are_not_names_are_flagged(self):
        self.assertTrue(com.display_name("Mr Example")[1])
        self.assertTrue(com.display_name("Why oh why")[1])
        self.assertEqual(com.display_name("Ada Lovelace")[1], [])

    def test_email_or_empty_name_is_anonymous(self):
        for raw in ("", "ada@mail.example.org", "http://site.example.net"):
            name, notes = com.display_name(raw)
            self.assertEqual(name, "Anonymous")
            self.assertTrue(notes)

    def test_surname_typed_in_the_text_is_flagged(self):
        _, report = build([commented_item("kept-post", [comment(10, "Ada Lovelace", "Regards, Ada Lovelace")])])
        self.assertTrue(any("rest of the commenter" in f[3] for f in report["flags"]))


class Text(unittest.TestCase):
    def test_html_becomes_plain_text(self):
        text, notes = com.plain_text(
            'See <a href="http://spam.example.net/x" rel="nofollow">my site</a>, <em>really</em> '
            '<del datetime="2020-01-01T00:00:00+00:00">old</del> new<br />next &amp; a &gt; b')
        self.assertEqual(text, "See my site, *really* ~~old~~ new\nnext & a > b")
        self.assertEqual(notes, [])

    def test_no_markup_or_style_survives(self):
        text, _ = com.plain_text('<p style="color:red">One</p><span style="x">two</span> <strong>three</strong>')
        self.assertEqual(text, "Onetwo **three**")
        self.assertNotIn("style", text)

    def test_placeholder_in_angle_brackets_is_kept(self):
        self.assertEqual(com.plain_text('name it "DB_<SiteCode>" then')[0], 'name it "DB_<SiteCode>" then')

    def test_unknown_html_element_stops_the_run(self):
        for source in ('<script>alert(1)</script>', '<img src="x.png">', '<iframe src="x"></iframe>'):
            with self.assertRaises(ConversionError):
                com.plain_text(source)

    def test_url_schemes_are_removed(self):
        text, _ = com.plain_text("Docs: https://docs.example.com/a?b=1 and HTTP://old.example.com/x")
        self.assertEqual(text, "Docs: docs.example.com/a?b=1 and old.example.com/x")

    def test_email_and_phone_are_masked_and_flagged(self):
        text, notes = com.plain_text("Mail me at ada.l@mail.example.org or call +1 (208) 555-0100 today.")
        self.assertEqual(text, "Mail me at %s or call %s today." % (com.EMAIL_MASK, com.PHONE_MASK))
        self.assertEqual(len(notes), 2)

    def test_public_address_is_masked_private_one_is_kept_and_flagged(self):
        text, notes = com.plain_text("Mine is 203.0.113.9 or 2001:db8::1; the lab uses 10.1.2.3.txt")
        self.assertEqual(text, "Mine is %s or %s; the lab uses 10.1.2.3.txt" % (com.ADDRESS_MASK, com.ADDRESS_MASK))
        self.assertEqual(len(notes), 2)

    def test_versions_times_and_prompts_are_not_addresses(self):
        source = ("PoE firmware 2.1.1.19.3 on 18.2R3-S3.11\nSep  9 10:00:04 host chassism[1231]: failed\n"
                  "root@sw1-lab> show poe {master:0} 10.2 CFM, 1.2.3 and std::map")
        text, notes = com.plain_text(source)
        self.assertEqual(text, source)
        self.assertEqual(notes, [])

    def test_whitespace(self):
        self.assertEqual(com.plain_text("a  \r\n\r\n\r\n\r\n    b\n")[0], "a\n\n    b")


class TextRules(unittest.TestCase):
    OUTPUT = ("It fails:\n\nroot@lab-sw-9> show thing\nok\n\nroot@lab-sw-9> show log\n"
              "Jan  2 03:04:05 LAB-SW-9 daemon[12]: PoE: failed\nJan  2 03:04:06  LAB-SW-9 other[3]: done\n"
              "The LAB model is fine.\n\nRegards,\nPat Example")

    def test_trailing_lines_are_dropped(self):
        self.assertEqual(com.apply_text_rules("Body.\n\nRegards,\nPat Example", (("drop_last_lines", 1),)),
                         "Body.\n\nRegards,")
        self.assertEqual(com.apply_text_rules("Body.\n\n~ Pat\nAKA: Sam Sample", (("drop_last_lines", 2),)), "Body.")

    def test_hostname_is_replaced_in_prompts_and_log_lines_only(self):
        text = com.apply_text_rules(self.OUTPUT, (("replace",) + com.PROMPT_HOST, ("replace",) + com.SYSLOG_HOST,
                                                  ("drop_last_lines", 1)))
        self.assertEqual(text, "It fails:\n\nroot@switch> show thing\nok\n\nroot@switch> show log\n"
                               "Jan  2 03:04:05 switch daemon[12]: PoE: failed\nJan  2 03:04:06  switch other[3]: done\n"
                               "The LAB model is fine.\n\nRegards,")

    def test_a_rule_that_does_not_fit_stops_the_run(self):
        for text, operations in (("no prompt here", (("replace",) + com.PROMPT_HOST,)),
                                 ("one line", (("drop_last_lines", 1),)),
                                 ("text", (("shorten", 1),))):
            with self.assertRaises(ConversionError):
                com.apply_text_rules(text, operations)

    def test_rules_apply_to_their_comment_only(self):
        items = [commented_item("kept-post", [comment(10, "Pat", "One.\nPat Example"),
                                              comment(11, "Sam", "Two.\nSam Sample")])]
        data, report = build(items, text_rules={11: (("drop_last_lines", 1),)})
        self.assertEqual([c["text"] for c in data["kept-post"]], ["One.\nPat Example", "Two."])
        self.assertEqual(report["edited"], [("kept-post", 11, "drop_last_lines")])
        self.assertNotIn("Sample", com.format_report(report))

    def test_a_rule_for_an_unpublished_comment_stops_the_run(self):
        items = [commented_item("kept-post", [comment(10, "Pat", "One.")])]
        with self.assertRaises(ConversionError):
            build(items, text_rules={99: (("drop_last_lines", 1),)})

    def test_old_github_account_is_rewritten_for_moved_repositories(self):
        source = "See https://github.com/olduser/notes/blob/master/a.md and github.com/olduser/other and github.com/olduser/notesmore"
        self.assertEqual(com.github_rewrite(com.plain_text(source)[0], fixtures.RULES),
                         "See github.com/newuser/notes/blob/master/a.md and github.com/olduser/other "
                         "and github.com/olduser/notesmore")
        items = [commented_item("kept-post", [comment(10, "owner", "At github.com/olduser/Tool", user=1)])]
        data, report = build(items)
        self.assertEqual(data["kept-post"][0]["text"], "At github.com/newuser/Tool")
        self.assertEqual(report["edited"], [("kept-post", 10, "GitHub account name updated")])


class VerifierIgnoresComments(unittest.TestCase):
    PAGE = ('<main><section><h2 id="real">Title</h2><p>Post text.</p></section>'
            '<section class="legacy-comments"><h3 id="legacy-comments-title">Comments</h3><ol>'
            '<li id="comment-7"><p>Ada</p><div><p>Comment words<br>more</p></div><ol><li id="comment-8">'
            '<p>Reply words</p></li></ol></li></ol></section><p>After.</p></main>')

    def test_comments_block_is_left_out_of_text_and_ids(self):
        extractor = ver.TextExtractor(ver.skipped_in_page)
        extractor.feed(self.PAGE)
        self.assertEqual(ver.squash(extractor.text()), "TitlePosttext.After.")
        self.assertEqual(extractor.ids, {"real"})

    def test_other_sections_are_read(self):
        self.assertFalse(ver.skipped_in_page("section", {}))
        self.assertFalse(ver.skipped_in_page("section", {"class": "post"}))
        self.assertTrue(ver.skipped_in_page("section", {"class": "x legacy-comments"}))


class CommittedDataFile(unittest.TestCase):
    """The file the site publishes. Fails the build if private data is in it."""

    def setUp(self):
        with open(com.DEFAULT_OUT, encoding="utf-8") as handle:
            self.raw = handle.read()
        self.data = json.loads(self.raw)

    def test_no_email_address_ip_address_or_url(self):
        self.assertEqual(private_data_problems(self.raw), [])

    def test_the_guard_itself_catches_each_kind(self):
        for bad in ("a@b.example.org", "see http://x.example", "HTTPS://x.example", "from 203.0.113.5.",
                    "2001:db8::1", "fe80::1ff:fe23:4567:890a", "+1 208 555 0100"):
            self.assertTrue(private_data_problems('{"text": "%s"}' % bad), bad)
        self.assertEqual(private_data_problems('{"text": "v2.1.1.19.3 at 10:00:04, 10.10.10.1.txt, @you"}'), [])

    def test_shape(self):
        for slug, entries in self.data.items():
            self.assertRegex(slug, r"^[a-z0-9-]+$")
            self.assertTrue(os.path.isfile(os.path.join(com.DEFAULT_CONTENT, slug + ".md")), slug)
            ids = {entry["id"] for entry in entries}
            self.assertEqual(len(ids), len(entries))
            for entry in entries:
                self.assertEqual(set(entry), ALLOWED_KEYS)
                self.assertRegex(entry["name"], r"^\S+$")
                self.assertRegex(entry["date"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$")
                self.assertIn(entry["parent"], ids | {0})
                self.assertIsInstance(entry["author"], bool)
                self.assertNotRegex(entry["text"], r"</?(a|em|del|p|br|span|script|img)\b")
                self.assertTrue(entry["text"])


if __name__ == "__main__":
    unittest.main()
