# Comment system options for the migrated site

Research for issue #5. Facts and trade-offs only; the decision belongs to a later ticket.
All checks were made on 2026-12-11. Where a claim is an inference from source code rather than
a documented statement, it is marked "(inference)". Nothing here was tested in a browser.
No WordPress comments were fetched or read for this research.

## Starting point in this repository

- `themes/maverick-modified/layouts/partials/comments.html` loads
  `https://utteranc.es/client.js` with `issue-term="pathname"` and `crossorigin="anonymous"`,
  when `params.comments.enabled` is true.
- `hugo.toml` sets `params.comments.githubRepo = 'consentfactory/commitconfirm-com'`. The
  repository is now `commitconfirm/commitconfirm-com`, so the widget is configured with the
  pre-rename name (consequences under "Renames" below).
- The repository's issue list contains only the planning tickets (#1 to #19). There are no
  utterances-created comment issues, so there is nothing to migrate out of utterances.
- GitHub Discussions is not enabled on the repository (`has_discussions: false`).
- There is no `utterances.json` and no `_headers` file in the repository.

## Comparison

| | Keep utterances | Move to giscus | Static legacy comments | No comments |
|---|---|---|---|---|
| Upstream status | Not archived, but last commit on `master` is 2022-02-12 and the deployed `client.js` was last modified 2022-02-11. Issues and PRs still arrive (latest PR 2026-11-30) and are not merged. No releases. | Not archived. Last commit 2026-05-26; the one before it 2025-07-06. Hosted app is being redeployed (`client.js` Last-Modified 2026-12-11). | No upstream; a Hugo template and a data file owned by this repository. | Nothing to maintain. |
| Backing store | GitHub Issues in a repository, via the utterances GitHub App | GitHub Discussions in a repository, via the giscus GitHub App; Discussions must be enabled | A data file committed to this repository | None |
| Legacy WordPress comments | No documented import. GitHub's API cannot set author or date, so an import would post every comment as the importing account with today's date. Issue comments are flat, so the 44 replies lose their threading. | Same API limits. Discussions support one level of replies, so threading can be kept in part. | Yes: names, dates, text and reply structure can be reproduced from the export. | Dropped (or kept offline as an archive). |
| New comments | Yes, GitHub account required | Yes, GitHub account required | No, unless paired with a live system | No |
| Third-party script on the page | `https://utteranc.es/client.js` | `https://giscus.app/client.js`, plus stylesheet `https://giscus.app/default.css` | None | None |
| Third-party frame | `https://utteranc.es/utterances.html` | `https://giscus.app/widget` | None | None |
| Self-host the client script | Not as published: the script derives the frame origin by matching its own `src` against `https://utteranc.es` or localhost, and fails otherwise. Needs a patched copy. | Not as published: the script uses its own `src` origin as the widget origin. Needs a patched copy, the npm web component (which takes a `host`), or a fully self-hosted giscus server. | Not applicable | Not applicable |
| Pin with SRI | URL is unversioned. The file has not changed since 2022, so a hash would currently hold; nothing guarantees it. Covers the loader only, not the frame. | URL is unversioned and served with `max-age=0`; any redeploy that changes the file breaks the hash. Covers the loader only, not the frame. | Not applicable | Not applicable |
| CSP additions on this site | `script-src https://utteranc.es`; `frame-src https://utteranc.es`; an allowance for one injected inline `<style>` block | `script-src https://giscus.app`; `frame-src https://giscus.app`; `style-src https://giscus.app` | None | None |
| Sensitive to a repository or account rename | Yes (see below) | Yes (see below) | No | No |
| Personal data published | GitHub login and avatar of each commenter, by their own action | Same | Whatever the template emits from the export: at minimum the names old commenters typed | None |

"Static legacy comments" can stand alone (read-only archive under each old post) or sit above a
live widget. Combined, the page carries the costs of both columns.

## utterances

**Maintenance.** `utterance/utterances` is not archived. The newest commit on the default
branch `master` is `9e79bda`, 2022-02-12 ("update parcel to 2.3.x"). The repository has no
releases. Open issues and pull requests continue to be filed through 2026 (for example PR #687,
2026-11-30, and issue #691, 2026-12-01) without merges; the most recently merged PR in the
closed list is from 2018. `https://utteranc.es/client.js` and `utterances.html` both report
`Last-Modified: Fri, 11 Feb 2022`.

**What loads.** From `src/client.ts`:

- The loader reads `localStorage['utterances-session']`, collects page URL, title, description
  and `og:title`, and passes them as query parameters to an iframe at
  `https://utteranc.es/utterances.html` (`loading="lazy"`).
- It inserts an inline `<style>` block into `<head>` with `insertAdjacentHTML`.
- It removes its own `<script>` element and listens for `message` events to resize the frame.

Inside the frame (not governed by this site's CSP): a hashed script bundle from `utteranc.es`,
calls to `https://api.github.com/`, the OAuth and token endpoints at `https://api.utteranc.es`
(`src/utterances-api.ts`, `src/oauth.ts`), and GitHub avatars. The privacy policy states it
collects and logs nothing and "sets a cookie to store the github api token".

**Self-hosting and pinning.** The loader computes the frame origin with
`script.src.match(/^https:\/\/utteranc\.es|http:\/\/localhost:\d+/)![0]`. Served from any other
origin the match is null and the script throws (inference from the source). Self-hosting
therefore means carrying a patched build, and the frame, OAuth service and GitHub App stay
third-party unless those are also replaced. There is no versioned URL. The response carries
`Access-Control-Allow-Origin: *`, so an `integrity` attribute is technically usable with the
existing `crossorigin="anonymous"`.

**CSP.** For the embedding page: `script-src https://utteranc.es` and
`frame-src https://utteranc.es`. The injected `<style>` block needs `style-src 'unsafe-inline'`
or a hash of that block (inference from CSP inline-style rules; setting
`container.style.height` from script is not an inline style). No `connect-src` entry is needed
on the parent page because all API calls happen inside the frame.

**Other source-level facts.**

- Issue lookup is a GitHub issue search: `"<term>" type:issue in:title repo:<owner>/<repo>`
  (`src/github.ts`).
- `utterances.json` is read from a hard-coded `master` branch. This repository's default branch
  is `main`. If the file cannot be read, the code falls back to allowing the embedding page's
  own origin (`src/repo-config.ts`), so the origin allow-list cannot be used here without a
  `master` branch. PR #687, which would make the branch configurable, is open and unmerged.
- The landing page source (`src/index.html`) includes Google Analytics; that is the project's
  own site, not the embedded frame document (`src/utterances.html`).

## giscus

**Maintenance.** `giscus/giscus` is not archived. Latest commits: 2026-05-26 and 2026-05-25,
then 2025-07-06. Issues were being closed by the maintainer in August to October 2026. The
README still carries the note that giscus "is still under active development" and that
features "may break or change over time". The component library `giscus/giscus-component` was
last pushed 2025-04-19.

**What loads.** From `client.ts`:

- The loader reads `localStorage['giscus-session']`, collects the page URL, description and the
  mapping term, and builds an iframe at `<origin of the script>/widget` with
  `allow="clipboard-write"`; lazy loading is opt-in (`data-loading="lazy"`).
- It adds `<link rel="stylesheet" href="<origin>/default.css">` to `<head>`.
- A custom theme given as a URL is loaded inside the frame, not on the parent page.

The widget is a hosted server application (Next.js on Vercel). It talks to GitHub's GraphQL API
server-side with an app token for anonymous readers, and with the visitor's token once signed
in. The privacy policy states no data is collected or stored and no cookies are used; a
server-encrypted token is kept in the visitor's `localStorage` after sign-in.

**Self-hosting and pinning.** `SELF-HOSTING.md` documents running the whole service: register
your own GitHub App (Discussions read and write is the only permission), deploy the web app,
optionally add a token cache. Because the loader uses `new URL(script.src).origin` as the
widget origin, copying only `client.js` to this site would point the frame at this site
(inference). The web component in `giscus-component` has a `host` property defaulting to
`https://giscus.app` and can be bundled locally, which removes the third-party script but not
the third-party frame. `client.js` is served unversioned with
`Cache-Control: public, max-age=0, stale-while-revalidate=604800` and
`Access-Control-Allow-Origin: *`; its `Last-Modified` was the day of this check, so an SRI hash
has no stability guarantee.

**CSP.** For the embedding page: `script-src https://giscus.app`,
`frame-src https://giscus.app`, `style-src https://giscus.app`. The loader sets opacity and
height through the DOM style API, which is not an inline style under CSP (inference). giscus
itself sends `Content-Security-Policy: frame-ancestors 'self'` on its own pages while the
widget remains embeddable; that header is theirs and needs nothing from this site.

**Other documented facts.**

- `giscus.json` at the repository root can restrict which site origins may load the
  repository's discussions (`origins`, `originsRegex`).
- `data-strict="1"` switches matching from fuzzy title search to a SHA-1 of the title stored in
  the discussion body.
- The README's migration path from utterances is GitHub's "convert issue to discussion". It
  does not apply here because no utterances issues exist.

## Renames of the repository or account

GitHub documents that after a repository rename "all existing information, with the exception
of project site URLs, is automatically redirected to the new name", listing issues, wikis,
stars and followers, and that web traffic and git operations keep working. It warns that
reusing the old name breaks the redirects. For a username change it documents that repository
references are redirected, that the old username "becomes available for anyone else to claim",
and that a same-named repository created under the old username overrides the redirect.
Neither page says anything about API requests or search.

Observed against the live API on 2026-12-11, using this repository's own rename:

- `GET /repos/consentfactory/commitconfirm-com` resolves to
  `commitconfirm/commitconfirm-com`.
- Issue search with `repo:consentfactory/commitconfirm-com` returns HTTP 422 ("cannot be
  searched either because the resources do not exist or you do not have permission").

Consequences:

- utterances finds a page's thread only through that search qualifier, so the widget as
  currently configured cannot find or list threads until `githubRepo` is updated (inference
  from the observed 422 plus `src/github.ts`; not observed in a browser).
- giscus also finds discussions with a `repo:<owner>/<name>` search (`services/github/
  getDiscussion.ts`). It additionally stores `data-repo-id`, which is a node ID and does not
  change on rename, but the lookup uses the name. Whether the GraphQL discussion search
  rejects an old name the same way was not tested.
- In both systems the comments themselves stay with the repository through a rename; only the
  site's configured name has to follow. Both also depend on the GitHub App installation
  remaining on the repository.
- An old owner name that someone else later claims can end the redirect entirely.
- Static comments and no comments have no such dependency.

## Getting comments out of WordPress

**WXR export (Tools, Export).** `wp-admin/includes/export.php` (WXR 1.2) writes, for each
comment on an exported post: `comment_id`, `comment_author`, `comment_author_email`,
`comment_author_url`, `comment_author_IP`, `comment_date`, `comment_date_gmt`,
`comment_content`, `comment_approved`, `comment_type`, `comment_parent`, `comment_user_id`, and
any `commentmeta` rows. The query excludes only `comment_approved = 'spam'`, so pending and
trashed comments are in the file alongside approved ones, as are pingbacks and trackbacks
(distinguished by `comment_type`). `comment_parent` carries the reply structure.

**REST API (`/wp/v2/comments`).** In the default `view` context a comment exposes `id`,
`author`, `author_name`, `author_url`, `content`, `date`, `date_gmt`, `link`, `parent`, `post`,
`status`, `type`, `author_avatar_urls` and `meta`. `author_email`, `author_ip` and
`author_user_agent` appear only in the `edit` context, which requires authentication. Listing
defaults to approved comments, 10 per page.

**Personal data in an export.**

| Field | In WXR | In REST `view` | Notes |
|---|---|---|---|
| Display name | yes | yes | Free text chosen by the commenter; may be a real name |
| Email address | yes | no | Never shown publicly by WordPress |
| IP address | yes | no | |
| User agent | no (unless in commentmeta) | no | REST `edit` only |
| Website URL | yes | yes | Often a personal site |
| Avatar URL | no | yes | Gravatar URLs embed a SHA-256 hash of the normalised email |
| Comment text and date | yes | yes | Text can itself contain personal details |

A WXR file is therefore not safe to commit to a public repository as it stands: emails and IPs
would be published in git history even if no template prints them.

## Importing legacy comments into GitHub

No documented import path exists in utterances, giscus or GitHub for third-party comments.

- REST "Create an issue comment" accepts only `body`. The comment belongs to the authenticated
  user and the server sets the timestamps.
- GraphQL `createDiscussion` accepts `body`, `title`, `repositoryId`, `categoryId`;
  `addDiscussionComment` accepts `body`, `discussionId`, `replyToId`. Neither has an author or
  date field.

A scripted import is possible with those calls, with these results: every comment appears as
written by the importing account on the import date; the original name and date can only be
written into the comment body; original commenters do not own, and cannot edit or delete, the
copies; the copied names and text become public on github.com as well as on the site. Issues
have no reply structure. Discussions offer replies via `replyToId`; giscus queries replies one
level below each top-level comment.

## Rendering legacy comments statically

Hugo reads JSON, TOML, YAML and XML from the `data` directory and exposes the merged result to
templates, so a per-post list of comments can be rendered at build time with no script, frame
or CSP change. Facts that bear on the design:

- A reduced data file has to be produced from the export. Keeping only approved comments of the
  ordinary type, with an id, parent id, display name, date and text, leaves email, IP and
  user agent out of the repository entirely.
- Hugo escapes strings in HTML templates by default. WordPress comment text can contain HTML;
  rendering that markup requires `safeHTML`, whose documentation says to use it only with
  trusted content because Hugo does not check it. The alternatives are to sanitise during
  conversion or to render the text escaped.
- A static rendering publishes exactly what the template emits. The minimum is the display
  name. Website URLs and Gravatar images are optional; a Gravatar image adds a request to a
  third party and exposes an email hash.
- Reply threading (44 of about 130 comments) is reproducible from the parent id.
- Removal on request is a commit and a rebuild; the text remains in public git history unless
  history is rewritten.
- These names and comments are already public on the WordPress site. Republishing them on a
  new domain is a new publication by the site owner, and the commenters agreed to nothing
  beyond the original site. Whether to show full names, shorten them, or drop them is a policy
  choice this research does not make.

## No comments

Removing the partial (or setting `params.comments.enabled = false`) leaves no third-party
script, frame, CSP allowance, GitHub App or rename dependency. Legacy comments are not
published, which also means no commenter data is republished. The export can still be kept
privately.

## Not verified

- Behaviour in a browser: the utterances failure with the old repository name, and the exact
  CSP violations each widget produces, are read from source and headers, not observed.
- Whether the utterances GitHub App is installed on this repository.
- Whether GraphQL discussion search rejects a pre-rename repository name as REST issue search
  does.
- The CSP statements about inline `<style>` hashes and DOM style changes rest on the CSP
  specification's general rules; the relevant section was not quoted directly.
- The actual content of the WordPress export (how many comments are pending, trashed or
  pingbacks; whether display names are real names). The counts of 130 comments, 20 posts and
  44 replies come from the issue.
- Legal obligations around republishing commenter names were not researched.

## Sources

utterances
- https://github.com/utterance/utterances (commit list, pull requests, issues, releases)
- https://github.com/utterance/utterances/blob/master/src/client.ts
- https://github.com/utterance/utterances/blob/master/src/utterances.ts
- https://github.com/utterance/utterances/blob/master/src/github.ts
- https://github.com/utterance/utterances/blob/master/src/repo-config.ts
- https://github.com/utterance/utterances/blob/master/src/oauth.ts
- https://github.com/utterance/utterances/blob/master/src/utterances-api.ts
- https://github.com/utterance/utterances/blob/master/PRIVACY-POLICY.md
- Response headers of https://utteranc.es/client.js and https://utteranc.es/utterances.html

giscus
- https://github.com/giscus/giscus (commit list, issues)
- https://github.com/giscus/giscus/blob/main/client.ts
- https://github.com/giscus/giscus/blob/main/README.md
- https://github.com/giscus/giscus/blob/main/ADVANCED-USAGE.md
- https://github.com/giscus/giscus/blob/main/SELF-HOSTING.md
- https://github.com/giscus/giscus/blob/main/PRIVACY-POLICY.md
- https://github.com/giscus/giscus/blob/main/next.config.js
- https://github.com/giscus/giscus/blob/main/services/github/getDiscussion.ts
- https://github.com/giscus/giscus-component/blob/main/web/src/giscus.ts
- Response headers of https://giscus.app/client.js, /widget and /default.css

GitHub
- https://docs.github.com/en/repositories/creating-and-managing-repositories/renaming-a-repository
- https://docs.github.com/en/account-and-profile/concepts/username-changes
- https://docs.github.com/en/discussions/managing-discussions-for-your-community/moderating-discussions
- https://docs.github.com/en/graphql/guides/using-the-graphql-api-for-discussions
- https://docs.github.com/en/rest/issues/comments
- https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api
- GitHub REST API responses for this repository (repository lookup and issue search by old and
  new name)

WordPress
- https://github.com/WordPress/wordpress-develop/blob/trunk/src/wp-admin/includes/export.php
- https://developer.wordpress.org/rest-api/reference/comments/
- https://docs.gravatar.com/rest/hash/

Hugo and CSP
- https://gohugo.io/content-management/data-sources/
- https://gohugo.io/functions/safe/html/
- https://www.w3.org/TR/CSP3/
