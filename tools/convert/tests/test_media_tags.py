import unittest

import fixtures
from fixtures import RULES
import media
import tags as tagmod


class MediaTest(unittest.TestCase):
    def test_image_sizes(self):
        self.assertEqual(media.image_size(fixtures.png(300, 200)), (300, 200))
        self.assertEqual(media.image_size(fixtures.jpeg(640, 480)), (640, 480))
        self.assertEqual(media.image_size(b"GIF89a" + (7).to_bytes(2, "little") + (9).to_bytes(2, "little")), (7, 9))
        self.assertIsNone(media.image_size(b"%PDF-1.4"))

    def test_variant_names(self):
        self.assertEqual(media.original_name("2020/01/a-b-300x200.png"), "2020/01/a-b.png")
        self.assertEqual(media.original_name("2020/01/shot-10.54.42.png"), "2020/01/shot-10.54.42.png")
        self.assertEqual(media.variant_size("x-1024x576.jpeg"), (1024, 576))
        self.assertIsNone(media.variant_size("x.jpeg"))

    def test_jpeg_metadata_is_removed_and_the_image_kept(self):
        with_meta, clean = fixtures.jpeg(64, 48, True), fixtures.jpeg(64, 48, False)
        stripped = media.strip_jpeg_metadata(with_meta)
        self.assertEqual(stripped, clean)                 # JFIF, ICC profile and image data survive
        self.assertNotIn(b"owner=somebody", stripped)
        self.assertNotIn(b"a comment", stripped)
        self.assertEqual(media.strip_jpeg_metadata(clean), clean)
        with self.assertRaises(ValueError):
            media.strip_jpeg_metadata(fixtures.png(1, 1))


class TagsTest(unittest.TestCase):
    DEFS = [("category", "networking", "Networking"), ("category", "quick-notes", "Quick Notes"),
            ("category", "unused", "Unused"), ("category", "python", "Python"),
            ("tag", "python", "python"), ("tag", "vlan", "vlan"), ("tag", "vlans", "vlans"),
            ("tag", "once", "once"), ("tag", "twice", "twice"), ("tag", "quick-notes", "quick notes")]
    POSTS = {
        "a": [("category", "networking"), ("category", "quick-notes"), ("tag", "vlans"), ("tag", "once"), ("tag", "twice")],
        "b": [("category", "python"), ("tag", "python"), ("tag", "vlan"), ("tag", "twice"), ("tag", "quick-notes")],
        "untagged-post": [("category", "quick-notes")],
    }

    def setUp(self):
        self.rows, self.post_tags = tagmod.build(self.DEFS, self.POSTS, RULES)
        self.by = {(r["type"], r["old_slug"]): r for r in self.rows}

    def test_one_row_per_old_term(self):
        self.assertEqual(len(self.rows), len(self.DEFS))

    def test_rule_1_used_topic_category_becomes_a_tag(self):
        self.assertEqual(self.by["category", "networking"]["new_tag"], "networking")
        self.assertEqual(self.by["category", "unused"]["new_tag"], "")

    def test_rule_2_tag_needs_two_posts(self):
        self.assertEqual(self.by["tag", "once"]["new_tag"], "")
        self.assertEqual(self.by["tag", "twice"]["new_tag"], "twice")

    def test_rule_3_same_name_is_one_tag(self):
        self.assertEqual(self.by["tag", "python"]["new_tag"], "python")
        self.assertEqual(self.by["category", "python"]["new_tag"], "python")

    def test_rule_4_duplicates_fold_and_count_together(self):
        self.assertEqual(self.by["tag", "vlans"]["new_tag"], "vlan")
        self.assertEqual(self.by["tag", "vlan"]["new_tag"], "vlan")
        self.assertIn("rule 4", self.by["tag", "vlans"]["rule"])

    def test_rule_5_kind_categories_are_dropped_with_their_tag_twin(self):
        self.assertEqual(self.by["category", "quick-notes"]["new_tag"], "")
        self.assertEqual(self.by["tag", "quick-notes"]["new_tag"], "")

    def test_rule_6_every_post_has_a_tag(self):
        self.assertEqual(self.post_tags, {"a": ["networking", "twice", "vlan"], "b": ["python", "twice", "vlan"],
                                          "untagged-post": ["meta"]})
        posts = dict(self.POSTS, another=[("category", "quick-notes")])
        with self.assertRaises(tagmod.TagError) as caught:
            tagmod.build(self.DEFS, posts, RULES)
        self.assertIn("another", str(caught.exception))

    def test_dropped_terms_redirect_to_the_post_list(self):
        self.assertEqual(self.by["tag", "once"]["redirect_to"], "/posts/")
        self.assertEqual(self.by["tag", "vlans"]["redirect_to"], "/tags/vlan/")

    def test_table_round_trips(self):
        self.assertEqual([dict(r, posts=str(r["posts"])) for r in self.rows],
                         tagmod.read_table(tagmod.table_tsv(self.rows)))


if __name__ == "__main__":
    unittest.main()
