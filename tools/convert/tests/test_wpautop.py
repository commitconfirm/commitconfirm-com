import unittest

import fixtures  # noqa: F401  (puts the tool on the import path)
from wpautop import wpautop


class WpautopTest(unittest.TestCase):
    def test_blank_line_makes_paragraphs_and_newline_makes_a_break(self):
        self.assertEqual(wpautop("one\ntwo\n\nthree"), "<p>one<br />\ntwo</p>\n<p>three</p>\n")

    def test_empty_input(self):
        self.assertEqual(wpautop("  \n "), "")

    def test_pre_is_left_alone(self):
        out = wpautop("before\n<pre>a\n\nb\n  c</pre>\nafter")
        self.assertIn("<pre>a\n\nb\n  c</pre>", out)
        self.assertEqual(out, "<p>before</p>\n<pre>a\n\nb\n  c</pre>\n<p>after</p>\n")

    def test_block_elements_are_not_wrapped(self):
        out = wpautop("text\n<h2>Title</h2>\nmore\n<ul>\n \t<li>a\nb</li>\n</ul>")
        self.assertEqual(out, "<p>text</p>\n<h2>Title</h2>\n<p>more</p>\n<ul>\n<li>a<br />\nb</li>\n</ul>\n")

    def test_blockquote_gets_an_inner_paragraph(self):
        self.assertEqual(wpautop("<blockquote>q1\nq2</blockquote>"),
                         "<blockquote><p>q1<br />\nq2</p></blockquote>\n")

    def test_existing_paragraph_is_kept_once(self):
        self.assertEqual(wpautop('<p id="x">a\nb</p>'), '<p id="x">a<br />\nb</p>\n')

    def test_double_break_becomes_a_paragraph(self):
        self.assertEqual(wpautop("a<br /><br />b"), "<p>a</p>\n<p>b</p>\n")

    def test_newline_inside_a_tag_is_not_a_break(self):
        self.assertEqual(wpautop('<a\nhref="x">t</a>'), '<p><a\nhref="x">t</a></p>\n')


if __name__ == "__main__":
    unittest.main()
