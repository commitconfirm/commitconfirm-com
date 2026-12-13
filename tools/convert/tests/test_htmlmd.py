"""One test (or more) per fidelity rule, on synthetic snippets."""
import os
import tempfile
import unittest

import fixtures
from fixtures import HOT_URL, OLD, RULES, UP
import convert as conv
from htmlmd import ConversionError, convert_body, escape_text


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        export = fixtures.make_export(self.tmp.name)
        self.site = conv.Site(RULES, conv.read_inventory(export), {"main-post", "second-post"},
                              os.path.join(export, "supplements"))
        self.site.slug = "main-post"

    def md(self, body):
        return convert_body(body, self.site)


class Paragraphs(Base):
    def test_paragraphs_and_single_newline_breaks(self):
        self.assertEqual(self.md("one\ntwo\n\nthree"), "one\\\ntwo\n\nthree\n")

    def test_padding_style_paragraph_becomes_a_plain_paragraph(self):
        self.assertEqual(self.md('<p style="padding-left: 30px;"><a href="#a">A</a>\n<a href="#b">B</a></p>'),
                         "[A](#a)\\\n[B](#b)\n")

    def test_nbsp_spacer_paragraph_is_written_visibly(self):
        self.assertEqual(self.md("a\n\n&nbsp;\n\nb"), "a\n\n&nbsp;\n\nb\n")

    def test_headings(self):
        self.assertEqual(self.md("<h2>Two</h2>\ntext\n<h4>Four &amp; more</h4>"), "## Two\n\ntext\n\n#### Four & more\n")

    def test_lists_nested_with_breaks(self):
        body = "<ol>\n \t<li><strong>A</strong>\nline</li>\n \t<li>B\n<ul>\n \t<li>inner</li>\n</ul>\n</li>\n</ol>"
        self.assertEqual(self.md(body), "1. **A**\\\n   line\n2. B\n   - inner\n")

    def test_blockquote(self):
        self.assertEqual(self.md("<blockquote>q1\nq2</blockquote>"), "> q1\\\n> q2\n")

    def test_unknown_tag_stops_the_run(self):
        with self.assertRaises(ConversionError):
            self.md("<table><tr><td>x</td></tr></table>")

    def test_unknown_shortcode_stops_the_run(self):
        with self.assertRaises(ConversionError):
            self.md('[gallery ids="1,2"]')


class InlineHtml(Base):
    def test_span_id_is_kept(self):
        self.assertEqual(self.md('<h3><span id="part1">Part 1</span>: rest</h3>'),
                         '### <span id="part1">Part 1</span>: rest\n')

    def test_p_id_is_kept_as_html(self):
        out = self.md('<p id="keep"><img class="aligncenter wp-image-1" src="%s2020/01/plain.png" alt="Plain" width="40" height="30" /></p>' % UP)
        self.assertEqual(out, '<p id="keep"><img src="/wp-content/uploads/2020/01/plain.png" alt="Plain"></p>\n')

    def test_heading_id_uses_the_attribute_syntax(self):
        self.assertEqual(self.md('<h2 id="target">Heading</h2>'), "## Heading {#target}\n")

    def test_red_and_underline_become_classes_never_style(self):
        out = self.md('<span style="color: #ff0000;">alarm</span> and '
                      '<em><span style="text-decoration: underline;">under</span></em>')
        self.assertEqual(out, '<span class="text-red">alarm</span> and *<span class="underline">under</span>*\n')
        self.assertNotIn("style=", out)

    def test_unknown_style_stops_the_run(self):
        with self.assertRaises(ConversionError):
            self.md('<span style="font-size: 30px;">big</span>')

    def test_del_becomes_tildes(self):
        self.assertEqual(self.md("<del>gone</del> kept"), "~~gone~~ kept\n")

    def test_tinymce_bookmark_spans_are_dropped(self):
        body = ('a<span style="display: inline-block; width: 0px;" data-mce-type="bookmark" class="mce_SELRES_start">'
                '\ufeff</span>b')
        self.assertEqual(self.md(body), "ab\n")

    def test_emphasis_moves_edge_spaces_outside(self):
        self.assertEqual(self.md("<strong>Note: </strong>text and <em>\u00a0</em>x"), "**Note:** text and \u00a0x\n")

    def test_emphasis_that_markdown_cannot_express_falls_back_to_html(self):
        self.assertEqual(self.md("a<em>(b)</em>c"), "a<em>(b)</em>c\n")
        self.assertEqual(self.md("<em>a</em><em>b</em>"), "<em>a</em><em>b</em>\n")

    def test_markdown_characters_in_text_are_escaped(self):
        self.assertEqual(self.md("2 * 3 `x` [t] a_b _c &lt;d&gt; ~1 C:\\dir"),
                         "2 \\* 3 \\`x\\` \\[t\\] a_b \\_c &lt;d&gt; \\~1 C:\\\\dir\n")
        self.assertEqual(self.md("# not a heading\n- not a list\n1. not a list"),
                         "\\# not a heading\\\n\\- not a list\\\n1\\. not a list\n")
        self.assertEqual(escape_text("AT&T &amp; {{% x"), "AT&T &amp;amp; {{\\% x")


class Code(Base):
    def test_powershell_block_is_tagged_and_decoded_once(self):
        out = self.md('<pre class="lang:ps decode:true ">Get-X | Where { $_ -gt 1 &amp;&amp; $y }</pre>')
        self.assertEqual(out, "```powershell\nGet-X | Where { $_ -gt 1 && $y }\n```\n")

    def test_default_and_plain_blocks_are_untagged(self):
        self.assertEqual(self.md('<pre class="wrap:true lang:default decode:true">a &lt;b&gt;</pre>'), "```\na <b>\n```\n")
        self.assertEqual(self.md("<pre><code>x\n  y\n\nz</code></pre>"), "```\nx\n  y\n\nz\n```\n")

    def test_entities_are_decoded_only_once(self):
        self.assertEqual(self.md("<pre>&amp;lt;tag&amp;gt; &amp;amp;</pre>"), "```\n&lt;tag&gt; &amp;\n```\n")

    def test_block_with_backtick_fence_gets_a_longer_fence(self):
        self.assertEqual(self.md("<pre>```\nx\n```</pre>"), "````\n```\nx\n```\n````\n")

    def test_block_inside_a_list_item_is_indented(self):
        self.assertEqual(self.md("<ol>\n<li>run:\n<pre>a\n\n  b</pre>\n</li>\n</ol>"),
                         "1. run:\n   ```\n   a\n\n     b\n   ```\n")

    def test_unknown_language_stops_the_run(self):
        with self.assertRaises(ConversionError):
            self.md('<pre class="lang:cobol decode:true">x</pre>')

    def test_inline_code(self):
        self.assertEqual(self.md("run <code>a &lt;b&gt; `c`</code> now"), "run `` a <b> `c` `` now\n")

    def test_multi_line_inline_code_becomes_one_span_per_line(self):
        self.assertEqual(self.md("<code>first\n&gt; second</code>"), "`first`\\\n`> second`\n")

    def test_shortcode_delimiters_in_code_stop_the_run(self):
        with self.assertRaises(ConversionError):
            self.md("<pre>{{< danger >}}</pre>")


class Images(Base):
    def test_linked_full_size_image_is_a_markdown_image(self):
        body = ('<a href="%s2020/01/plain.png"><img class="aligncenter size-full wp-image-1" '
                'src="%s2020/01/plain.png" alt="A [plain] one" width="40" height="30" /></a>' % (UP, UP))
        self.assertEqual(self.md(body), "![A \\[plain\\] one](/wp-content/uploads/2020/01/plain.png)\n")

    def test_resized_source_is_replaced_by_the_original(self):
        body = ('<a href="%s2020/01/photo.jpg"><img class="aligncenter size-large wp-image-2" '
                'src="%s2020/01/photo-300x200.jpg" alt="P" width="648" height="432" /></a>' % (UP, UP))
        self.assertEqual(self.md(body), "![P](/wp-content/uploads/2020/01/photo.jpg)\n")

    def test_thumbnail_uses_the_shortcode_with_width_and_link(self):
        body = ('<a href="%s2020/01/photo.jpg"><img class="size-medium wp-image-2" title="T" '
                'src="%s2020/01/photo-300x200.jpg" alt="P" width="300" height="200" /></a> then text' % (UP, UP))
        self.assertEqual(self.md(body), '{{< img src="/wp-content/uploads/2020/01/photo.jpg" alt="P" title="T" '
                         'width="300px" link="/wp-content/uploads/2020/01/photo.jpg" >}}\n\nthen text\n')

    def test_caption_uses_the_shortcode(self):
        body = ('[caption id="attachment_2" align="aligncenter" width="40"]<a href="%s2020/01/plain.png">'
                '<img class="size-full wp-image-1" src="%s2020/01/plain.png" alt="Say &quot;hi&quot;" width="40" '
                'height="30" /></a> Line one <br />with <a href="https://example.org/c">credit</a>[/caption]' % (UP, UP))
        self.assertEqual(self.md(body), '{{< img src="/wp-content/uploads/2020/01/plain.png" alt=`Say "hi"` width="auto" '
                         'caption="Line one<br>with [credit](https://example.org/c)" '
                         'link="/wp-content/uploads/2020/01/plain.png" >}}\n')

    def test_dropped_image_and_its_caption_are_removed(self):
        body = ('before\n\n[caption id="a" align="aligncenter" width="300"]<img class="size-medium wp-image-3" '
                'src="%s2020/01/dropped-300x225.jpg" alt="Gone" width="300" height="225" /> Dropped caption[/caption]'
                '\n\n<a href="%s2020/01/dropped.jpg"><img class="size-full" src="%s2020/01/dropped.jpg" alt="Gone" '
                'width="800" height="600" /></a>\n\nafter' % (UP, UP, UP))
        self.assertEqual(self.md(body), "before\n\nafter\n")

    def test_hotlinked_image_points_at_its_local_copy(self):
        self.assertEqual(self.md('<img class="aligncenter" src="%s" alt="" />' % HOT_URL),
                         "![](/wp-content/uploads/2020/01/hot.jpg)\n")
        self.assertEqual(self.site.hotlinked_used, {HOT_URL})

    def test_unknown_external_image_stops_the_run(self):
        with self.assertRaises(ConversionError):
            self.md('<img src="https://elsewhere.example/x.png" alt="" />')

    def test_upload_missing_from_the_inventory_stops_the_run(self):
        with self.assertRaises(ConversionError):
            self.md('<img src="%s2020/01/not-inventoried.png" alt="" />' % UP)


class Embeds(Base):
    def test_inline_gist_becomes_a_fence_and_a_link(self):
        out = self.md('<script src="https://gist.github.com/olduser/abc123.js"></script>')
        self.assertEqual(out, "```python\nimport this\nprint('<hi> & bye')\n```\n\n"
                              "[tool.py on GitHub Gist](https://gist.github.com/newuser/abc123)\n")
        self.assertNotIn("<script", out)

    def test_large_gist_is_linked_only(self):
        self.assertEqual(self.md('<script src="https://gist.github.com/olduser/def456.js"></script>'),
                         "[big.txt on GitHub Gist](https://gist.github.com/newuser/def456)\n")

    def test_other_script_stops_the_run(self):
        with self.assertRaises(ConversionError):
            self.md('<script src="https://evil.example/x.js"></script>')

    def test_youtube_iframe_becomes_a_plain_link(self):
        body = ('<div style="text-align: center;"><iframe width="560" height="315" '
                'src="https://www.youtube.com/embed/VID_e-0" frameborder="0" allowfullscreen="allowfullscreen">'
                '</iframe></div>')
        url = "https://www.youtube.com/watch?v=VID_e-0"
        self.assertEqual(self.md("a\n" + body + "\nb"), "a\n\n[%s](%s)\n\nb\n" % (url, url))

    def test_other_iframe_stops_the_run(self):
        with self.assertRaises(ConversionError):
            self.md('<iframe src="https://maps.example/embed"></iframe>')

    def test_bare_url_on_its_own_line_becomes_a_link(self):
        url = "http://embed.example.com/some/page/"
        self.assertEqual(self.md("see here:\n%s\n\nnext" % url), "see here:\\\n[%s](%s)\n\nnext\n" % (url, url))


class Links(Base):
    def test_tracking_link_is_decoded_and_its_parameter_stripped(self):
        href = fixtures.tracking_url("https://video.example/1?a=b&__s=xyz") + "?__s=outer"
        out = self.md('<a href="%s" target="_blank" rel="noopener noreferrer" data-auth="NotApplicable">v</a>' % href)
        self.assertEqual(out, "[v](https://video.example/1?a=b)\n")
        self.assertEqual(self.site.tracking_decoded, 1)

    def test_internal_upload_and_post_links_become_root_relative(self):
        out = self.md('<a href="http://www.%s/wp-content/uploads/2020/01/manual.pdf">m</a> '
                      '<a href="https://%s/second-post/#x">p</a>' % (OLD, OLD))
        self.assertEqual(out, "[m](/wp-content/uploads/2020/01/manual.pdf) [p](/second-post/#x)\n")

    def test_link_to_a_post_that_does_not_migrate_stops_the_run(self):
        with self.assertRaises(ConversionError):
            self.md('<a href="https://%s/moving-notice/">gone</a>' % OLD)

    def test_external_http_link_is_left_alone_and_listed(self):
        self.assertEqual(self.md('<a title="T" href="http://plain.example.com/a?b=1&amp;c=2">x</a>'),
                         '[x](http://plain.example.com/a?b=1&c=2 "T")\n')
        self.assertEqual(self.site.external_http, [("main-post", "http://plain.example.com/a?b=1&c=2")])

    def test_old_account_github_links_point_at_the_new_account(self):
        url = "https://github.com/olduser/tool/blob/master/a.py#L3"
        out = self.md('<a href="%s">%s</a> and <a href="http://github.com/OldUser/notes">notes</a>' % (url, url))
        new = "https://github.com/newuser/tool/blob/master/a.py#L3"
        # A label that is the URL itself follows the new address; any other label stays.
        self.assertEqual(out, "[%s](%s) and [notes](https://github.com/newuser/notes)\n" % (new, new))
        self.assertEqual(self.md('<a href="https://github.com/olduser/tool">olduser/tool on GitHub</a>'),
                         "[olduser/tool on GitHub](https://github.com/newuser/tool)\n")
        self.assertEqual(len(self.site.github_rewritten), 3)
        self.assertEqual(self.site.external_http, [])

    def test_old_account_link_to_an_unknown_repository_is_left_and_listed(self):
        out = self.md('<a href="https://github.com/olduser/vanished">v</a> <a href="https://github.com/olduser">me</a> '
                      '<a href="https://github.com/someone/tool">other</a>')
        self.assertEqual(out, "[v](https://github.com/olduser/vanished) [me](https://github.com/olduser) "
                              "[other](https://github.com/someone/tool)\n")
        self.assertEqual(self.site.github_unchanged, [("main-post", "https://github.com/olduser/vanished"),
                                                      ("main-post", "https://github.com/olduser")])
        self.assertEqual(self.site.github_rewritten, [])

    def test_http_link_is_upgraded_only_where_https_was_seen_to_answer(self):
        out = self.md('<a href="http://secure.example.com/page?x=1">a</a> <a href="http://secure.example.com/other">b</a>')
        self.assertEqual(out, "[a](https://secure.example.com/page?x=1) [b](http://secure.example.com/other)\n")
        self.assertEqual(self.site.https_upgraded, [("main-post", "https://secure.example.com/page?x=1")])
        self.assertEqual(self.site.external_http, [("main-post", "http://secure.example.com/other")])

    def test_url_with_parentheses_is_bracketed(self):
        self.assertEqual(self.md('<a href="https://e.example/a_(b)">x</a>'), "[x](<https://e.example/a_(b)>)\n")


if __name__ == "__main__":
    unittest.main()
