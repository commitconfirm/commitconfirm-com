# WordPress conversion script

Turns the WordPress export of the old blog into Hugo content: one Markdown file
per migrating post, the media tree, and a draft tag mapping table. It also holds
the verifier for the nine-point "converted correctly" checklist.

This folder holds the script and its tests only. The converted posts and media
are produced by running it; they are not stored here.

## Never commit

- **The export folder, or anything copied from it.** The WordPress export file
  holds commenter email addresses and IP addresses. `convert.py` reads post
  content and terms from it and never reads comments; `comments.py` reads
  comments but never their email, IP or URL fields. The file itself must
  stay off this public repository and off any outside service.
- **The private media decisions file and its reasons.** `rules.py` carries only
  bare file names (drop, replace, strip metadata). Why each file is on a list
  is recorded privately with the export.
- **The unedited originals of the files on the replace list.** The script never
  copies them; do not add them by hand.
- **Output of a run against the real export, from this folder's work.** Write it
  outside the repository. The converted posts, media and tag table are added by
  the later change that is meant to carry them, after review.

Tests use synthetic fixtures written for the purpose (`tests/fixtures.py`). Do
not add real post content or export data to them.

## What it reads

From the export folder (first argument):

| Path | Used for |
| --- | --- |
| `wxr/*.xml` (exactly one) | Published posts: title, slug, dates, content, categories and tags. Private items, pages and the move announcement are skipped. |
| `uploads/` | The media files. |
| `public-inventory/content-upload-refs.tsv` | Which originals and size variants to publish. Nothing else in `uploads/` is copied. |
| `public-inventory/posts.tsv` | Cross-check: the published slugs must match the export. |
| `supplements/` | Three public files that are not in the export (see below). |

## How to run

Python 3.9 or newer, standard library only. Nothing to install.

```sh
# 1. Once: fetch the two gists and the one hotlinked image (public URLs only).
python3 tools/convert/fetch_supplements.py ~/export/supplements

# 2. Convert. Keep the output directory outside the repository.
python3 tools/convert/convert.py ~/export ~/export/converted --overrides ~/export/overrides

# 3. Verify.
python3 tools/convert/verify.py ~/export ~/export/converted

# Tests.
python3 -m unittest discover -s tools/convert/tests
```

`convert.py` does not use the network. It stops with a message, and writes
nothing, on anything it does not recognise: an unknown tag, attribute, inline
style, shortcode, embed, code language, or a link into the old site that is
neither a migrating post nor an inventoried upload.

### Output

```
OUT/content/posts/<slug>.md                    front matter and Markdown body
OUT/static/wp-content/uploads/YYYY/MM/<file>   originals and inventoried size variants
OUT/tag-mapping.md                             the tag mapping as a page to review
OUT/tag-mapping.tsv                            every old category and tag -> new tag, with the rule applied
OUT/term-table.tsv                             the same mapping, in the form the redirect map generator reads
OUT/post-tags.tsv                              each post's old terms and new tags
OUT/conversion-report.json                     counts, per-file status and checksums, link lists
```

Front matter:

```yaml
---
title: "Exact original title"
date: 2018-03-23T15:58:47-06:00   # original publish time, with the offset WordPress recorded
url: "/original-slug/"
migrated: true                    # the hidden marker the templates select on
tags: ["juniper", "networking"]
---
```

### Edited images (`--overrides`)

Some images must be edited before they are published. The script does not edit
pixels. It takes the edited files from `--overrides DIR`, laid out like
`uploads/` (`DIR/YYYY/MM/<file>`), and needs one for the original and for each
of its inventoried size variants.

- A missing replacement stops the run and names every missing file.
- A replacement identical to the export's file is refused.
- A replacement variant must have the pixel size its file name states.
- No byte copy of a dropped file, a file awaiting edits, or any size variant of
  either (inventoried or not) is ever written, under any flag: each file is
  checked against the export before it is written, and the finished `static/`
  tree is scanned again. The verifier repeats the scan (point 5).
- Only inventoried paths are published. Replacement files for variants the
  inventory does not list are ignored, as the export's own copies are.
- `--skip-missing-overrides` converts anyway and **leaves those files out**
  (they are never copied unedited). The verifier then reports them as failures,
  which is the intended reminder.

Files on the metadata list are copied with their metadata segments removed
(EXIF, XMP, IPTC, comments); the image data is copied byte for byte.

## What the converter does

- **Paragraphs:** `wpautop.py` is a port of WordPress's own auto-paragraphing.
  A single newline in the source is a line break, written as a trailing `\`.
- **Inline HTML kept:** `<span id>` and `<p id>`, and two classes in place of
  inline styles: `text-red` and `underline`. No `style=` is ever written.
  `<del>` becomes `~~`. TinyMCE bookmark spans are dropped.
- **Code:** `<pre>` becomes a fenced block; `lang:ps` is tagged `powershell`,
  everything else is untagged. Entities are decoded exactly once.
- **Images:** always the original file, at `/wp-content/uploads/...`. A plain
  image is written as Markdown. A captioned image or a 300px thumbnail uses the
  `img` shortcode.
- **Gists:** the small one is inlined as a `python` block followed by a link;
  the large one is a link. **YouTube:** a plain link. **A URL alone on a
  line:** an ordinary link.
- **Links:** tracking-redirect links are decoded to their target; links to the
  old site's uploads and posts become root-relative; external `http://` links
  are upgraded to `https://` only if they are listed in `https_upgrades` in
  `rules.py`; the rest are left as they are and listed in the report.
  `convert.py` contacts no host. `probe_https.py` is the separate step that
  asks each host and prints which links answered 200 over https.
  Links to the old GitHub account's repositories point at the new account, for
  the repositories listed in `rules.py`. A link label that is the URL itself
  is rewritten with it; any other label is the author's text and stays.
- **Tags:** the rules are in `tags.py`; the duplicate list and the hand-assigned
  tags are in `rules.py` and are a draft for the owner to review.

### What the templates must provide

The converted Markdown relies on these, none of which this folder changes:

- The `img` shortcode accepts `src`, `alt`, `title`, `width`, `caption` and
  `link`. The converter writes `width="300px"` for a thumbnail and
  `width="auto"` (the image's own size) for every other shortcode image.
  `caption` holds inline Markdown (two captions contain a link or a line
  break). `link` is the click-to-enlarge target.
- The Markdown image render hook leaves a destination starting with `/` alone.
- The site CSS defines `.text-red` and `.underline`.
- `unsafe = true` stays on for Markdown, and heading attributes (`{#id}`) stay
  enabled (Hugo's default).

## Legacy comments (`comments.py`)

Writes `data/legacy_comments.json`, the one file from the export's comments
that is committed and published. The `legacy-comments.html` partial draws it
as a closed, read-only list under each migrated post.

```sh
python3 tools/convert/comments.py ~/export          # writes data/legacy_comments.json, prints the review report
```

Per migrated post slug, each comment holds only `id`, `parent`, `name`, `date`,
`text` and `author`.

- **Kept:** approved comments of type comment, on a post that migrated, that
  Akismet checked and passed, plus the post author's own replies (marked
  `author: true`).
- **Left out, with nothing of them written:** pingbacks and trackbacks;
  pending, spam and trashed comments; comments on items that did not migrate;
  approved comments that carry no Akismet "not spam" verdict (on this export
  those are all spam that arrived around the filter); ids listed in `DROP_IDS`
  at the top of the script, which is where a removal request goes.
- **Name:** the first word of the display name. Never the email, URL or IP.
- **Text:** plain text. Links keep their label only; `<em>` and `<del>` become
  `*` and `~~` marks; entities are decoded once; URL schemes (`https://`) are
  removed, so the text holds addresses as words, not links. Any other HTML
  element stops the run.
- **Masked and reported:** an email address, a phone number or a public IP
  address typed into a comment is replaced with a marker such as
  `[email removed]`. A private-range address (RFC 1918, loopback) is kept and
  reported.
- **Owner's edits:** `TEXT_RULES` at the top of the script lists, by comment
  id, edits the owner decided on: dropping trailing lines, or replacing text
  found by its position (the host in a prompt or a log line). The rules do not
  spell out what they remove, and a rule that no longer fits stops the run.
  An address under the old GitHub account is pointed at the new one for the
  repositories that moved, as in the posts.
- **Threading:** `parent` is the id of the comment replied to, or 0. A reply
  whose parent is not published becomes a top-level comment.

The report printed at the end gives the counts, the comments per post, the
names as they will appear and the comments to look at. It quotes no comment
text. Paste it into the pull request that changes the data file; the owner
reviews the file there.

`tests/test_comments.py` runs in CI and fails if the committed file contains
an email address, a public IPv4 or any IPv6 address, a phone number or the
string `http`.

## The verifier

`verify.py` re-reads the export and checks the converter's output against it.

| Point | Checked | Needs a build |
| --- | --- | --- |
| 1 | Front matter: title, date, `url`, marker, tags against the mapping table | no |
| 2 | Visible text of the built page equals the source text | yes |
| 3 | Counts of images, links, headings, list items, code blocks, blockquotes, captions | no |
| 4 | Code blocks byte-identical to the decoded source; language `powershell` or none | no |
| 5 | Every image and upload link resolves to a file with the export's checksum | partly |
| 6 | No live reference to the old domain; no other forbidden string outside fenced code blocks | no |
| 7 | Every `#fragment` has a matching id | partly |
| 8 | Hugo builds with no warnings; internal links resolve | yes |
| 9 | Every old upload path exists in the built site | yes |

```sh
./build.sh 2>&1 | tee /tmp/hugo.log
python3 tools/convert/verify.py ~/export ~/export/converted --public public --hugo-log /tmp/hugo.log
```

Without `--public`, points 2, 8 and 9 are reported as skipped, and points 5 and
7 say that only the converted files were checked. Exit status is 1 if any check
that ran failed.

Notes on how points are read:

- **Point 2** compares text with all whitespace removed and with typographic
  quotes, dashes and ellipses folded back to plain ones, because Hugo's
  renderer makes those substitutions and the link template adds whitespace
  inside links. The inlined gist and its link are left out, as the checklist
  says, and so is the legacy comments block under the post (its text and its
  ids are not the post's).
- **Point 3** does not count the link that wraps an image in its own file (the
  theme redraws it), and counts each embed (iframe, gist, bare URL) as one link.
- **Point 5** requires a file on the replace list to *differ* from the export's
  file, so an unedited original cannot pass.
- **Point 6** has two parts (two amendments to the fidelity decision).
  The old domain is forbidden only as a live reference: a link target, an
  image or media source, any other URL attribute, or the front matter `url`.
  Naming it as plain text (prose, inline code, a code block, an image
  description, a caption, a link label) is the author's text and is kept; the
  verifier prints the number of such mentions per post as `info`, not as a
  failure. The other strings are forbidden everywhere outside fenced code
  blocks. The content of a fenced block is exempt, because point 4 requires it
  to match the source byte for byte.
- **Point 2** expects one deliberate difference besides the embeds: a
  rewritten GitHub link whose label was its own URL shows the new URL.
