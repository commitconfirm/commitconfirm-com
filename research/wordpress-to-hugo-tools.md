# WordPress-to-Hugo conversion tools for classic-editor content

Research for issue #4. Snapshot date: 2026-12-11.

Method: each tool's repository was read (README, conversion source, issue tracker, release list) through the GitHub API. Nothing was installed or run, and the WordPress site was not fetched. Every fidelity statement below is therefore a reading of the code path, not an observed result. Where a statement is an inference rather than something a specific line of code says, it is marked "(inferred)".

This note states facts and trade-offs. It does not pick an approach.

## 1. The input matters as much as the tool

The ticket's markup list mixes two forms of the same content, and each tool sees only one of them.

| Form | Where it comes from | What it contains |
|---|---|---|
| Raw `post_content` | WXR export (`<content:encoded>`), REST `content.raw` | What the classic editor stored: `[caption]…[/caption]` shortcodes, `<pre class="lang:ps decode:true">`, plain `<img>` without `srcset`, paragraphs separated by blank lines rather than `<p>` tags |
| Rendered HTML | A plugin running inside WordPress, REST `content.rendered` | Output of the `the_content` filter: `<figure class="wp-caption">` with `<figcaption>`, `<img srcset=…>`, `<p>` tags |

Sources in WordPress core ([WordPress/wordpress-develop](https://github.com/WordPress/wordpress-develop), trunk):

- The WXR exporter writes `apply_filters( 'the_content_export', $post->post_content )`, not `the_content`: [`src/wp-admin/includes/export.php`](https://github.com/WordPress/wordpress-develop/blob/trunk/src/wp-admin/includes/export.php). Shortcodes are not expanded.
- `<figure class="wp-caption …">` and `<figcaption class="wp-caption-text">` are produced at render time by `img_caption_shortcode()`, and only when the theme declares HTML5 caption support; otherwise the wrapper is a `<div>` and the caption a `<p>`: [`src/wp-includes/media.php`](https://github.com/WordPress/wordpress-develop/blob/trunk/src/wp-includes/media.php).
- `srcset` is added at render time by `wp_filter_content_tags()` / `wp_calculate_image_srcset()` in the same file.
- REST `content.rendered` is `apply_filters( 'the_content', $post->post_content )`; `content.raw` is the stored text: [`class-wp-rest-posts-controller.php`](https://github.com/WordPress/wordpress-develop/blob/trunk/src/wp-includes/rest-api/endpoints/class-wp-rest-posts-controller.php). `content.raw` is only returned in the `edit` context, which needs an authenticated request (from the REST schema; not re-verified line by line).

Consequences:

- `<figure class="wp-caption">` and `srcset` in the ticket describe the rendered form. A tool that reads WXR will meet `[caption]` shortcodes and no `srcset` instead.
- The Crayon `<pre class="lang:ps decode:true">` blocks are the same in both forms if the Crayon plugin is no longer active ("leftover" in the ticket suggests this). If Crayon were still active, the rendered form would be Crayon's own table markup instead.
- The gist `<script>` tags, iframes, PDF links and `http://` upload URLs are stored literally and are the same in both forms.

## 2. Maintenance status

Figures from the GitHub API on 2026-12-11. "Open issues" excludes pull requests.

| Tool | Language / input | Last commit | Latest release | Open issues / PRs | Listed in Hugo docs | Read |
|---|---|---|---|---|---|---|
| [wp2hugo](https://github.com/ashishb/wp2hugo) | Go binary; WXR file | 2026-12-02 | 1.41.0, 2026-12-02 (1.39.0 and 1.40.0 in the prior month) | 0 / 0 | Yes | Actively maintained; issues are being closed, not just opened |
| [wordpress-export-to-markdown](https://github.com/lonekorean/wordpress-export-to-markdown) | Node (`npx`); WXR file | 2026-07-05 | v3.0.6, 2026-07-05 | 21 / 13 | No | Maintained at a slow cadence (two releases in 2026, one in 2025); a backlog of unmerged PRs |
| [wordpress-to-hugo-exporter](https://github.com/SchumacherFM/wordpress-to-hugo-exporter) | PHP plugin; runs inside WordPress | 2026-01-31 | No releases published | 14 / 0 | Yes | Sporadic. The 2025-12/2026-01 commits are one contributor's CLI feature (no-zip, incremental). Conversion-quality issues from 2023 (#104, #105, #106) and 2025 (#115) are open and unanswered in code |
| [blog2md](https://github.com/palaniraja/blog2md) | Node script; WXR or Blogger XML | 2022-04-26 | No releases published | 12 / 11 | Yes | Dormant. Depends on `turndown ^5.0.1` (current is 7.x). No licence file detected by GitHub |
| [wordhugopress](https://github.com/nantipov/wordhugopress) | Java; reads the WordPress database | 2025-06-28 | not checked | 10 open (issues + PRs) | Yes | Low activity, 10 stars. Needs database access, not a WXR file; not read in depth |
| [wordpress-to-jekyll-exporter](https://github.com/benbalter/wordpress-to-jekyll-exporter) + `hugo import jekyll` | PHP plugin, then Hugo's built-in importer | 2026-12-11 | v4.6.1, 2026-12-01 | 3 open (issues + PRs) | Yes, as the fallback | The upstream that wordpress-to-hugo-exporter was forked from, and actively maintained. Conversion code not read for this note |

Hugo's own list is [`docs/content/en/tools/migrations.md`](https://github.com/gohugoio/hugo/blob/master/docs/content/en/tools/migrations.md) (published at <https://gohugo.io/tools/migrations/>; file last changed 2026-10-11). Its WordPress section names exactly four tools: wordpress-to-hugo-exporter, blog2md, wordhugopress and wp2hugo, plus the Jekyll-exporter fallback in a parenthetical. The page describes them as "independently developed projects"; Hugo has no built-in WordPress importer.

Licence note for wp2hugo: the README still says commercial use is restricted, but the `LICENSE` file is plain Apache-2.0 and its last commit (2026-10-26) is titled "Make the tool completely free for anyone and everyone". The README text looks stale.

## 3. What each tool does

Source versions read: wp2hugo `baf09fa` (1.41.0), wordpress-export-to-markdown `0d791ff` (v3.0.6), wordpress-to-hugo-exporter `91e29a3`, blog2md `67509ab`.

### 3.1 wp2hugo

- **Input**: the WXR file. Media is fetched over HTTP from the live site (`--download-media` for media referenced in content, `--download-all` for the whole library). No option to read a local uploads folder was found in the README or flags; there is a `--media-cache-dir`, and whether it can be pre-seeded from a local copy was not determined.
- **Output shape**: a complete generated Hugo site. Posts are flat files `content/posts/<slug>.md` (or under year / year-month folders with `--content-date-folder-structure`). Media goes to `static/wp-content/uploads/…`, keeping the original paths ([`doc/getting-started.md`](https://github.com/ashishb/wp2hugo/blob/main/doc/getting-started.md), [`doc/media.md`](https://github.com/ashishb/wp2hugo/blob/main/doc/media.md)). Not page bundles. The companion `hugomanager move-post-next-to-attachments` command exists to move posts next to their attachments afterwards; it was not read in depth.
- **It generates more than content**: it clones the PaperMod theme, writes its own `hugo.yaml` with `markup.goldmark.renderer.unsafe` enabled, custom shortcodes under `layouts/`, `content/archives.md` and `content/search.md`, and optionally an Nginx redirect config ([`hugo_gen_setup.go`](https://github.com/ashishb/wp2hugo/blob/main/src/wp2hugo/internal/hugogenerator/hugo_gen_setup.go), [`custom_shortcodes.go`](https://github.com/ashishb/wp2hugo/blob/main/src/wp2hugo/internal/hugogenerator/custom_shortcodes.go)). For an existing site, only `content/`, `static/`, `data/` and the needed shortcodes would be lifted out.
- **Converter**: [JohannesKaufmann/html-to-markdown](https://github.com/JohannesKaufmann/html-to-markdown) **v1.6.0** (the old v1 line, per `go.mod`), wrapped in regex pre- and post-processing ([`hugo_page.go`](https://github.com/ashishb/wp2hugo/blob/main/src/wp2hugo/internal/hugogenerator/hugopage/hugo_page.go), [`html_to_markdown_converter.go`](https://github.com/ashishb/wp2hugo/blob/main/src/wp2hugo/internal/hugogenerator/hugopage/html_to_markdown_converter.go)).
- **Front matter** (YAML, `getMetadata` in `hugo_page.go`): `title`, `date` (with UTC offset), `url` (the path of the original permalink, so old URLs are preserved regardless of file name), `author`, `post_id`, `parent_post_id`, `guid`, `categories` and `tags` (display names, sorted, de-duplicated), `draft` for draft/pending, `cover` for a featured image, plus every WordPress custom field as its own key. The README itself says front matter "may need some manual cleanup after migration". The file name is the last segment of the permalink.
- **Comments**: yes. Approved comments only (`comment_approved == 1`) are written to `data/comments.yaml` with a `layouts/partials/comments.html` partial to render them, threaded via `parent_id` ([`doc/comments.md`](https://github.com/ashishb/wp2hugo/blob/main/doc/comments.md)). **Each record includes `author_email`** and `author_url`. In a public repository that file would publish commenters' email addresses unless the field is stripped first.

### 3.2 wordpress-export-to-markdown

- **Input**: the WXR file. Images are downloaded over HTTP from the URLs in the export. No option for a local uploads folder.
- **Output shape**: selectable. `--post-folders=true` (the default) writes `<slug>/index.md` with an `images/` folder beside it, which is a Hugo leaf bundle layout; `--post-folders=false` writes `<slug>.md` files and one shared `images/` folder. Optional date prefix and year / year-month folders ([README](https://github.com/lonekorean/wordpress-export-to-markdown/blob/master/README.md)). It writes only content, no site scaffolding.
- **Converter**: [turndown](https://github.com/mixmark-io/turndown) `^7.2.4` with the GFM tables plugin and a handful of custom rules ([`src/translator.js`](https://github.com/lonekorean/wordpress-export-to-markdown/blob/master/src/translator.js)).
- **Front matter** ([`src/frontmatter.js`](https://github.com/lonekorean/wordpress-export-to-markdown/blob/master/src/frontmatter.js)): default fields `title,date,categories,tags,coverImage,draft`; `author`, `excerpt`, `id`, `slug` and `type` are available through `--frontmatter-fields`, with renaming (`date:created`). Dates default to `YYYY-MM-DD` in UTC with no time; `--include-time`, `--timezone` and `--date-format` change that. **Categories and tags are written as their slugs (`nicename`), not display names**, and `uncategorized` is dropped. There is no `url` or `aliases` field, so preserving old permalinks depends on the slug plus the site's permalink configuration.
- **Comments**: not exported. Open request: [#134 "Preserve blog comments"](https://github.com/lonekorean/wordpress-export-to-markdown/issues/134) (opened 2025-01-14).
- **Shortcodes**: not processed. Open: [#159 "shortcodes kept in resultant markdown"](https://github.com/lonekorean/wordpress-export-to-markdown/issues/159).

### 3.3 wordpress-to-hugo-exporter

- **Input**: none; it is a WordPress plugin (or `php hugo-export-cli.php`, or `wp hugo-export`) and must run inside a working WordPress install with the PHP zip extension. With only a WXR file, the README's route is to stand up a local WordPress, import, then export ([README](https://github.com/SchumacherFM/wordpress-to-hugo-exporter/blob/master/README.md)).
- **Sees rendered HTML**: content goes through `apply_filters('the_content', …)` before conversion ([`hugo-export.php`](https://github.com/SchumacherFM/wordpress-to-hugo-exporter/blob/master/hugo-export.php), `convert_content`). This is the one candidate that receives `<figure class="wp-caption">` and `srcset` exactly as the ticket lists them.
- **Output shape**: a zip (or folder with `--no-zip`) containing `posts/YYYY-MM-DD-<slug>.md`, pages as `<slug>/index.md`, a `config.yaml`, and **a full recursive copy of the uploads directory** under `wp-content/uploads/` (`convert_uploads`). Shared folder, not bundles. Because it copies the folder from disk, every original, every `-WxH` variant and every PDF comes along without any HTTP fetching.
- **Converter**: a bundled copy of Markdownify, `ConverterExtra`, with `MDFY_KEEPHTML` defined as `true` ([`includes/markdownify/Converter.php`](https://github.com/SchumacherFM/wordpress-to-hugo-exporter/blob/master/includes/markdownify/Converter.php)). In that mode any tag carrying an attribute outside a short allow-list is left as raw HTML: `<img>` allows only `src`, `alt`, `title`; `<a>` only `href`, `title`; `<pre>` and `<code>` allow none. `script` and `iframe` are in the `$drop` list and are discarded with their contents. One more fallback: if the converted Markdown contains `[]: `, the whole post body is returned as unconverted HTML.
- **Front matter** (YAML, `convert_meta` / `convert_terms`): `title`, `author` (display name), `type`, `date` (ISO 8601 from `post_date_gmt`), `url` (permalink path), `excerpt`, `featured_image`, `draft` (also set for private posts, with `private: true`), `categories` and `tags` as display names, and all non-underscore custom fields.
- **Comments**: optional, off by default, enabled by editing a private property in the PHP source (`$include_comments`). Comments are appended to the post body as Markdown headings (`### Comment by <name> on <date>`); pingbacks are excluded; no email addresses are written. No threading.
- **Open signals**: [#115](https://github.com/SchumacherFM/wordpress-to-hugo-exporter/issues/115) "Exporting posts with images results in raw html, which current Hugo ignores" (2025-02), [#106](https://github.com/SchumacherFM/wordpress-to-hugo-exporter/issues/106) "Some html markup tags are not converted to markdown", [#105](https://github.com/SchumacherFM/wordpress-to-hugo-exporter/issues/105) "Exporter failed to convert HTML hyperlinks to md", [#116](https://github.com/SchumacherFM/wordpress-to-hugo-exporter/issues/116) "Exported draft posts break build". All follow from the keep-HTML behaviour above and all are open.

### 3.4 blog2md

- **Input**: the WXR file (`node index.js w export.xml out`).
- **Output shape**: flat `<slug>.md` files in one folder. No media handling at all; the README says the author gave up on downloading assets. URLs in content are left as they were.
- **Converter**: turndown `^5.0.1` with one custom rule that wraps every `<pre>` in a bare fence ([`index.js`](https://github.com/palaniraja/blog2md/blob/master/index.js)).
- **Front matter**: hand-built string with `title`, `date` (the RSS `pubDate` string), `draft`, and `tags`. **Categories and tags are merged into the single `tags` list.** No `slug` or `url` field; the file name is `wp:post_name`.
- **Comments**: yes, approved only, as `<slug>-comments.md` or merged into the post with the `m` flag. The comment template writes the author's email address into the Markdown link title (`[name](url "email")`), the same exposure concern as wp2hugo.

## 4. Comparison against the ticket's markup

Read the "input" row first: the first three tools see raw `post_content`, the plugin sees rendered HTML. "Raw HTML" in a cell means the tool leaves literal HTML in the `.md` file; see section 6 for what Hugo does with that.

| Markup item | wp2hugo | wordpress-export-to-markdown | wordpress-to-hugo-exporter | blog2md |
|---|---|---|---|---|
| **Input form** | Raw (WXR) | Raw (WXR) | Rendered (`the_content`) | Raw (WXR) |
| **`<pre class="lang:ps decode:true">`** | Handled by a dedicated regex (`<pre class=".*?lang:([^" ]+)…`) that rewrites to `<pre><code class="ps">`, giving a fence tagged ` ```ps `. The other Crayon attributes are discarded. `ps` is not a Chroma lexer alias (PowerShell's are `powershell`, `posh`, `ps1`, `psm1`, `psd1`, `pwsh`), so the tag needs renaming. Blank lines inside the block are explicitly protected | Fenced block from `textContent`, so the code text survives and entities are decoded, but **no language**: the language is only taken from a Gutenberg block comment. The Crayon class is dropped | Left as **raw HTML** `<pre class="lang:ps decode:true">…</pre>`, because `<pre>` with any attribute is not convertible in keep-HTML mode | Bare fence with no language. The body is turndown's already-converted child content, so Markdown-escaping backslashes can appear inside the code (inferred) |
| **Inline `<code>`** | Backticks | Backticks | Backticks when the tag has no attributes; raw HTML if it has any | Backticks |
| **Captions** (`[caption]` raw / `<figure class="wp-caption">` rendered) | `[caption]` is matched by regex and becomes `{{< figure align=… width=… src=… alt=… caption=… >}}`. Two losses visible in `captionReplacementFunction`: **`caption` is filled from the `alt` text, the real caption text is captured but not used**, and the wrapping `<a href>` to the full-size image is dropped. The regex expects `id`, `align`, `width` in that order | No shortcode handling. The `[caption …]` text stays in the output as literal (escaped) text around the image (inferred from the absence of any caption code plus open #159). Its `<figure>`/`<figcaption>` rule only helps content that already holds those tags, which raw classic content does not | `<figure>` and `<figcaption>` are not convertible tags, so they stay as **raw HTML**, and the `<img>` inside stays raw too (see next row) | No shortcode handling; same literal `[caption]` leftover (inferred) |
| **Image wrapped in link to original, `srcset`, `-WxH` variants** | `[![alt](thumb)](original)` via the converter; `class`, `width`, `height` dropped (no `srcset` in raw input). With `--download-media`, a `-WxH` URL is replaced by the full-size original when that downloads, otherwise the variant is kept. Files land in `static/wp-content/uploads/…` | `[![alt](images/<file>)](<absolute old URL>)`. The `<img src>` is rewritten to the local `images/` folder and that exact file (the `-WxH` variant as referenced) is downloaded. **The wrapping link's `href` is not rewritten** and keeps pointing at the old site. `--save-images=all` also saves attached originals into the post's folder | `<img>` in rendered HTML carries `class`, `width`, `height`, `srcset`, `sizes`, `loading`, so it is left as **raw HTML** complete with `srcset`; a wrapping `<a>` survives as Markdown only if it has no attributes beyond `href`/`title`. All files, variants included, are present because the uploads folder is copied whole. URLs are not rewritten | `[![alt](abs URL)](abs URL)`; nothing downloaded, nothing rewritten |
| **Gist `<script>` embeds (2)** | **Dropped silently.** html-to-markdown v1 removes `<script>` by default, and wp2hugo's gist rules only match the `[gist url]` shortcode form and Gutenberg embed blocks | **Preserved** as a raw `<script src=…>` line by an explicit rule ("preserve embedded scripts (for tweets, codepens, gists, etc.)"; see closed #124) | **Dropped** (`script` is in Markdownify's `$drop` list) | Dropped (no keep rule; inferred) |
| **Iframes (2)** | YouTube, Vimeo and Google Maps become shortcodes; any other iframe is kept as raw HTML by an explicit fallback rule | Preserved as raw HTML by an explicit rule | **Dropped** (`iframe` is in `$drop`) | Dropped (no keep rule; inferred) |
| **Linked PDFs (2)** | Links ending in `.pdf` are collected and downloaded with `--download-media`; link becomes site-relative | Link text preserved, **file not downloaded** (images only), `href` stays absolute to the old site | Files copied with the uploads folder; `href` unchanged (absolute) | Link preserved, nothing downloaded |
| **Mixed `http://` upload URLs** | Both `http://<host>/` and `https://<host>/` are rewritten to `/` for the host found in the export. A different host spelling (for example `www.` versus bare) would not match (inferred) | `<img src>` is rewritten whatever the scheme; link `href`s are untouched | Not rewritten; `http://` URLs stay | Not rewritten |
| **Paragraphs in raw classic content** (no `<p>` tags) | Converts runs of `<br>` and relies on the converter for blank lines; not traced in detail | Explicit trick: an empty `<div>` is inserted between double line breaks so paragraphs stay separated | Not an issue; `the_content` has already added `<p>` tags | Opt-in `paragraph-fix` flag |

## 5. Front matter and comments side by side

| | wp2hugo | wordpress-export-to-markdown | wordpress-to-hugo-exporter | blog2md |
|---|---|---|---|---|
| Output shape | Flat `content/posts/<slug>.md`; media in `static/wp-content/uploads/` | Leaf bundles `<slug>/index.md` + `images/` (default), or flat with shared `images/` | `posts/YYYY-MM-DD-<slug>.md`; full `wp-content/uploads/` copy | Flat `<slug>.md`; no media |
| Slug | File name from the permalink's last segment; `url:` holds the full original path | File or folder name; optional `slug` field | In the file name; `url:` holds the full original path | File name only |
| Date | `date:` with time and offset | `date:` as `YYYY-MM-DD` UTC by default; time, zone and format are options | `date:` ISO 8601 from GMT | `date:` as the RSS `pubDate` string |
| Categories | `categories:` display names | `categories:` **slugs**; `uncategorized` removed | `categories:` display names | Merged into `tags` |
| Tags | `tags:` display names | `tags:` **slugs** | `tags:` display names | `tags:` (with categories mixed in) |
| Extra keys | `author`, `post_id`, `parent_post_id`, `guid`, `cover`, all custom fields | `coverImage`, `draft`; others opt-in | `author`, `type`, `excerpt`, `featured_image`, custom fields | `draft` |
| Comments | `data/comments.yaml` + partial; approved only; threaded; **includes commenter emails** | None (open #134) | Appended to post body; needs a source edit to enable; no emails | Separate or merged `.md`; approved only; **includes commenter emails** |

## 6. Raw HTML and shortcodes in Hugo

Several cells above end in "raw HTML". Hugo's Goldmark renderer omits raw HTML from Markdown unless `markup.goldmark.renderer.unsafe` is `true` (<https://gohugo.io/configuration/markup/>); exporter issue #115 shows the symptom (`<!-- raw HTML omitted -->`). This repository's `hugo.toml` does not set that option today. So any gist `<script>`, iframe, `<figure>` or `<pre class=…>` that a tool preserves as HTML will either need that setting turned on site-wide, or need converting to a shortcode or Markdown.

On gists specifically: `gist.md` is no longer in Hugo's embedded-shortcode docs ([`docs/content/en/shortcodes/`](https://github.com/gohugoio/hugo/tree/master/docs/content/en/shortcodes) lists details, figure, highlight, instagram, param, qr, ref, relref, vimeo, x, youtube). A comment in wp2hugo's `custom_shortcodes.go` states the built-in `gist` shortcode was removed in Hugo v0.156.0, which is why wp2hugo ships its own one-line replacement. The version number was not checked against Hugo's release notes. Either way, a gist embed in current Hugo needs a site-provided shortcode or raw HTML.

`figure` is still an embedded shortcode and accepts `src`, `link`, `alt`, `caption`, `width` and more (<https://gohugo.io/shortcodes/figure/>), which covers "image linking to its original, with a caption" in one construct.

## 7. The custom-script option

A small script reading either the WXR file or the REST API, with an HTML-to-Markdown library and a few custom rules. Two of the existing tools are already exactly this shape (wordpress-export-to-markdown is about 150 lines of turndown rules; wp2hugo is html-to-markdown v1 plus regexes), which gives a sense of the size.

**Source choice**

- WXR plus the local uploads folder: everything is offline and repeatable. Content is raw, so the script must handle `[caption]` itself and split paragraphs on blank lines. Comments are in the file (`<wp:comment>`, including `comment_author_email`).
- REST API (`/wp-json/wp/v2/posts`, `…/categories`, `…/tags`, `…/comments`, `…/media`): `content.rendered` gives HTML with `<p>` tags and expanded captions, at the price of `srcset`/`sizes` noise and theme-dependent caption markup; `slug`, `date`, `date_gmt`, and category/tag IDs come as fields. Needs the site to be reachable while the script runs. Endpoint list is from the REST handbook and was not re-verified here beyond the posts controller source cited in section 1.

**Credible libraries** (GitHub API, 2026-12-11)

| Library | Language | Latest release | Notes relevant here |
|---|---|---|---|
| [turndown](https://github.com/mixmark-io/turndown) | JavaScript | v7.2.5, 2026-11-04; commits 2026-12-06 | Rule-based (`addRule`, `keep`, `remove`). Default fenced-code rule fires only for `<pre><code>` and reads the language from a `language-*` class, so Crayon `<pre>` needs one custom rule. Image rule emits `alt`, `src`, `title` only, dropping `srcset`. 114 open issues, 47 open PRs |
| [JohannesKaufmann/html-to-markdown](https://github.com/JohannesKaufmann/html-to-markdown) | Go | v2.5.2, 2026-06-07 | v2 is a plugin-based rewrite (base, commonmark, table, strikethrough plugins; keep/remove by tag). wp2hugo is still on v1.6.0. 24 open issues |
| [python-markdownify](https://github.com/matthewwithanm/python-markdownify) | Python | 1.2.4, 2026-11-18 | Subclass `MarkdownConverter` and override `convert_<tag>`; has `code_language` and `code_language_callback` options, the latter being a direct hook for mapping a `<pre>` element to a fence language |
| [pandoc](https://github.com/jgm/pandoc) | Haskell CLI | 3.14, 2026-11-12 | General converter with Lua filters for custom handling; heavier dependency; not examined against this markup |
| [league/html-to-markdown](https://github.com/thephpleague/html-to-markdown) | PHP | 5.2.4, 2026-12-05 | Maintained PHP option; only relevant if the script runs in PHP |
| [html2text](https://github.com/Alir3z4/html2text) | Python | 2025.4.15 | Last commit 2025-10-28; 87 open issues; GPL-3.0. Option-driven rather than rule-driven, so less suited to per-tag custom handling |

**What the script would have to implement**, each of which is a known gap in at least one off-the-shelf tool: Crayon class to fence language with a `ps` to `powershell` mapping; `[caption]` (or `figure.wp-caption`) to a `figure` shortcode or equivalent keeping caption text and link target; `-WxH` suffix stripping and locating the original in the local uploads folder; gist `<script>` to a shortcode; iframe handling; copying PDFs; normalising `http://` and absolute upload URLs; front matter mapping; comment extraction with emails removed. The trade-off is owning that code and its edge cases against a one-off migration of 44 posts, versus post-processing another tool's output for the same items.

## 8. What needs hand or script work whichever tool is chosen

No candidate handles the whole list. By item:

- **Code fence language**: only wp2hugo carries the Crayon language through, and it emits `ps`, which Chroma does not recognise. Every route ends with a rename or a tagging pass.
- **Captions**: no tool produces a correct captioned, linked figure. wp2hugo loses the caption text and the link; the plugin leaves raw `<figure>` HTML; the other two leave `[caption]` text.
- **Gist embeds**: preserved only by wordpress-export-to-markdown, and then as raw `<script>`; they still need a shortcode or the unsafe renderer. Two instances.
- **Iframes**: kept by wp2hugo and wordpress-export-to-markdown, as raw HTML unless they are YouTube/Vimeo (wp2hugo). Two instances.
- **Image originals versus variants**: each tool makes a different choice (swap to original, keep the variant, keep everything) and none uses Hugo image processing or produces responsive output. wp2hugo's own docs say moving images out of `static/` for processing "requires writing additional code".
- **Page bundles**: only wordpress-export-to-markdown writes them directly. wp2hugo and the plugin write a shared uploads tree mirroring `wp-content/uploads/`.
- **Local uploads folder**: only the plugin uses files from disk, and it needs a running WordPress. wp2hugo and wordpress-export-to-markdown download from the live site, so the site must stay up during conversion; using the local uploads folder with them means a separate copy step.
- **PDFs**: fetched by wp2hugo, copied by the plugin, ignored by the rest. Two instances.
- **Old URLs**: wp2hugo and the plugin write `url:` with the original path. wordpress-export-to-markdown needs the site's permalink pattern to reproduce it, or the `slug` field added.
- **Taxonomy terms**: wordpress-export-to-markdown writes slugs, not names; blog2md merges categories into tags.
- **Comments**: wp2hugo (data file, threaded), blog2md (Markdown) and the plugin (appended to body, source edit needed) can export them. Two of those three write commenter email addresses, which matters for a public repository.
- **Volume**: with 44 posts and counts of two for gists, iframes and PDFs, the low-count items are small enough to fix by hand under any route; the per-post items (code blocks, captions, images) are the ones that decide how much scripting is needed.

## 9. Not verified

- Nothing was run. All conversion behaviour is from reading source at the commits listed in section 3; cells marked "(inferred)" have no single line of code behind them.
- Which form the ticket's inventory was taken from (WXR or rendered pages) is not known; section 1 assumes it describes rendered HTML for captions and `srcset`.
- Whether the Crayon plugin is still active on the source site, which changes the rendered form of code blocks.
- Whether wp2hugo's media cache directory can be pre-seeded from a local uploads folder.
- The Hugo version in which the embedded `gist` shortcode was removed (v0.156.0 is wp2hugo's claim).
- wordhugopress and the Jekyll-exporter route were checked for activity only, not for conversion behaviour.
- REST API details beyond `content.raw` / `content.rendered` (auth requirement for `raw`, the comments and media endpoints) are from the REST handbook as recalled, not re-read.
- blog2md's handling of `<script>` and `<iframe>` under turndown 5 was inferred from the absence of a keep rule, not traced through that turndown version.
