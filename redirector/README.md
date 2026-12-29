# consentfactory-redirects

A small Cloudflare Worker that answers every URL of the old WordPress site,
consentfactory.com, with one `301` to its new home on
`https://commitconfirm.com`.

It implements two decisions:

- the contract, [Define the redirect contract for every legacy URL class](https://github.com/commitconfirm/commitconfirm-com/issues/10)
- the mechanism, [Choose the redirect mechanism and cutover sequence](https://github.com/commitconfirm/commitconfirm-com/issues/20)

Since 2026-12-13 the Worker is attached to two routes on the consentfactory.com
zone and answers all of its traffic. The cutover, described
[below](#cutover), is complete through step 6. The live settings are recorded in
[docs/hosting.md](../docs/hosting.md#zone-settings-and-dns-records-for-consentfactorycom).

## How it works

| File | What it is |
|---|---|
| `src/redirect.ts` | The contract as a pure function, `redirect(url, map)` returning `{ status, location, rule }`. No I/O. |
| `src/index.ts` | The Worker: calls the function and returns the `301`. |
| `redirect-map.json` | The one data file: post slugs, fixed targets, parentless attachment pages, the term table and the named targets. Generated; do not edit by hand. |
| `src/bulk.ts` | The same table as rows of a Cloudflare Bulk Redirect List (the fallback). |
| `scripts/` | Generators for the map and the fallback, and the inventory replay. |
| `wrangler.jsonc` | Worker configuration. No routes (they are attached in the dashboard), no bindings, no secrets. |

The function reads only the path. Scheme, host and query string play no part,
so `http`/`https`, apex/`www` and the `workers.dev` preview host all give the
same answer, and the query string is always dropped.

One exception, a loop guard: on `commitconfirm.com` and `www.commitconfirm.com`
the function never redirects and the Worker answers `404` with no `Location`.
The Worker is not meant to be routed there; if it ever is, it cannot loop.

### The rules

Matching ignores case, a trailing slash and empty path segments. The first rule
that matches wins.

| Legacy path | Redirects to |
|---|---|
| `/` (including `/?s=...` and `/?p=<id>`) | `/` |
| `/feed/`, `/feed/atom/`, `/feed/rdf/`, `/feed/rss/`, `/feed/rss2/` | `/atom.xml` |
| `/robots.txt` | `/robots.txt` |
| `sitemap.xml`, `sitemap_index.xml`, `wp-sitemap*.xml`, `<name>-sitemap<N>.xml` | `/sitemap.xml` |
| `/category/<slug>/`, `/tag/<slug>/`, each with or without `/page/N/` | `/tags/<tag>/` if the term table maps the term, otherwise `/posts/` |
| `/YYYY/`, `/YYYY/MM/`, `/YYYY/MM/DD/`, each with or without `/page/N/` | `/posts/` |
| `/page/N/` | `/posts/` |
| `/author/...`, except author feeds | `/posts/` |
| `/move-to-commitconfirm-com/` and anything below it | `/` |
| `/<post-slug>/` and anything below it (attachment pages, `/feed/`, `/embed/`) | `/<post-slug>/` |
| `/<attachment-slug>/` of an attachment page with no parent post, if its file migrated | The file, `/wp-content/uploads/...` |
| **Default**: everything else | The same path, exactly as requested |

The default covers `/wp-admin`, `/wp-login.php`, `/wp-json`, `/cv/`,
`/knowledge-base/`, term feeds, author feeds, `/comments/feed/` and uploads.
Uploads that migrated live at the same path on the new site, so the default
finds them; everything else gets the new site's 404 page.

### Attachment pages with no parent post

17 attachment pages on the old site are single-segment URLs for media that was
never attached to a post, so "go to the parent post" cannot apply. Each
redirects to its media file at the same `/wp-content/uploads/...` path when
that file is among the migrated media, and takes the default otherwise.

`attachments` in the map lists all 17 with their file and a `migrated` flag.
**All 17 are `migrated: false` today**, so all 17 take the default and end on a
404. The migrated media are the uploads that migrating posts reference, and no
post references any of these files. If one of them is later migrated,
regenerate the map and its page starts redirecting to the file.

The Worker also sends `Cache-Control: public, max-age=86400`, so a cached
redirect is re-checked after a day. The term table will change, and a `301`
with no lifetime can be cached for good.

## Set up

Needs Node.js 24 or later.

```sh
cd redirector
npm ci
```

## Test

```sh
npm test            # Vitest
npm run typecheck   # tsc
npm run dry-run     # wrangler deploy --dry-run: bundles, uploads nothing
```

The tests generate their cases from `redirect-map.json`: every URL class, for
each of the four scheme and host variants, with and without a trailing slash,
with and without a query string. Each case asserts status `301`, the exact
`Location`, and that it is one hop (an `https://commitconfirm.com` URL with no
query string that the rules would leave unchanged). The whole set runs twice:
once on the committed map and once on a copy with some terms mapped to tags.

CI (`.github/workflows/redirector.yml`) runs the same commands on pull requests
and on pushes to `main` that touch this folder. It has no credentials and
deploys nothing.

### Replay the private URL inventory

The inventory of the old site's URLs is private and is not in this repository.
To run it through the function locally:

```sh
npm run replay -- --inventory /path/to/url-inventory.tsv
npm run replay -- --inventory /path/to/url-inventory.tsv --list   # also print flagged URLs
```

The file is a TSV with a header row and `url` and `class` columns. The script
prints a count per class and per rule, how many parentless attachment pages
reach their file, and exits non-zero if any URL does not
get one clean `301` or if its variants disagree. Nothing leaves the machine.
Do not paste `--list` output into an issue or pull request.

Before the cutover the same inventory was replayed against the deployed preview
URL, and during and after it against the live hosts; see [Cutover](#cutover).

## Regenerate the map

`redirect-map.json` is written by `scripts/generate-map.mjs` from the public
inventory of the old site (`posts.tsv`, `api/categories.json`,
`api/tags.json`, `api/media.json`, `content-upload-refs.tsv`). Only post slugs,
term slugs, and the slug and upload path of the parentless attachment pages are
read.

```sh
npm run generate:map -- --inventory /path/to/public-inventory
```

An attachment's file counts as migrated when `content-upload-refs.tsv` lists
it. To leave out an upload that is listed there but does not migrate, name it;
its size variants are left out with it:

```sh
npm run generate:map -- --not-migrated wp-content/uploads/YYYY/MM/name.jpg
```

### The term table

`terms` in the map sends each old category or tag to a tag on the new site.
`null` means the term has no tag and redirects to `/posts/`. The map carries
the table produced by the content conversion: 24 of 31 categories and 31 of
122 tags map to a tag. The table is `docs/migration/term-table.tsv`, and
`docs/migration/tag-mapping.md` is the same mapping as a page to review.

When that table changes, apply it without needing the inventory:

```sh
npm run generate:map -- --terms-only --term-table ../docs/migration/term-table.tsv
```

The table is a TSV with this header; an empty `tag` means the term is dropped:

```
taxonomy	slug	tag
category	juniper	juniper
tag	junos	juniper
tag	filler	
```

Commit the regenerated `redirect-map.json` and run `npm test`. The tests pick
the new mappings up on their own.

## Deploy

Deployment is by Cloudflare Workers Builds, connected to this repository with
the root directory set to `redirector/` and build watch paths limited to
`redirector/*`. No credential is stored in GitHub. Connecting Workers Builds is
a Cloudflare setting and is not part of this folder.

- `workers_dev` is `false`: the Worker has no production `workers.dev` URL.
- `preview_urls` is `true` and the `previews` block is present, so builds of
  other branches get a `workers.dev` preview URL to test against.
- There is no `routes` key. The two routes that send consentfactory.com traffic
  to the Worker are attached in the dashboard; see [Cutover](#cutover).

Do not run `wrangler deploy` by hand except with `--dry-run`.

## Cutover

The full sequence, with checks and rollbacks, is in the
[mechanism decision](https://github.com/commitconfirm/commitconfirm-com/issues/20).
Steps 0 to 4 were done on 2026-12-13, the soak of step 5 ran from that day and
was judged passed on 2026-12-28, and step 6 was done on 2026-12-28. The steps,
as they concern this Worker:

0. **Before any route.** CI is green. Replay the inventory against the preview
   URL: one `301` per URL and the expected `Location`. Check that every
   non-default target returns `200` on commitconfirm.com. Read the zone's daily
   request count: it must be well under the Workers Free limit of 100,000
   requests a day, otherwise use the [fallback](#bulk-redirects-fallback).
   Anything that needs wp-admin must be done before step 2.
1. **Canary.** In the Cloudflare dashboard, on the consentfactory.com zone, add
   a Worker route for one post on both hosts, pointing at
   `consentfactory-redirects`:
   - `consentfactory.com/<one-post-slug>*`
   - `www.consentfactory.com/<one-post-slug>*`

   Check for one `301` to the right URL on the apex and on `www`.
   Rollback: delete the routes.
2. **All traffic.** Replace the canary with two routes, set to fail open:
   - `consentfactory.com/*`
   - `www.consentfactory.com/*`

   Route patterns carry no scheme, so each matches both `http` and `https`.
   Spot-check every URL class over https. Rollback: delete the routes, and
   WordPress answers again with no DNS change.
3. Disable the zone's firewall rules and Bot Fight Mode, then replay the full
   inventory over https on both hosts.
4. Turn off Always Use HTTPS and drop `preload` from the HSTS setting, then
   replay over http on both hosts: one hop straight to
   `https://commitconfirm.com/...`.
5. Soak for two weeks, watching the Worker's request count against the quota.
6. Swap the A records for placeholders.

The routes `consentfactory.com/*` and `www.consentfactory.com/*` are live and
set to fail open. During the soak the Worker handled 44.61k requests, all
answered `301` with no errors, and its busiest day was roughly 5,000 to 6,000
requests against the limit of 100,000. Since step 6 the apex and `www` records
are placeholders, so deleting the routes no longer puts WordPress back by
itself; see Rollback in [docs/hosting.md](../docs/hosting.md#rollback).

Routes are attached by hand in the dashboard and are deliberately not in
`wrangler.jsonc`. This is the setup Cloudflare documents for managing routes
from the dashboard only: no `route` or `routes` key, and `workers_dev = false`.
If a `routes` key is ever added to the file, Wrangler replaces the dashboard's
routes with the file's on the next deploy, so add both routes or none.

From step 2 on, browsers and search engines cache the redirects.

## Bulk Redirects fallback

If the daily request count is too close to the Workers Free quota, the same
table can be loaded as a Bulk Redirect List instead:

```sh
npm run --silent generate:bulk > bulk-redirects.csv
# or
npm run generate:bulk -- --out bulk-redirects.csv
```

The output is the CSV that the dashboard's Bulk Redirect List import accepts:
no header row, one redirect per line, in the column order
`source URL, target URL, status code, preserve query string, include subdomains, subpath matching, preserve path suffix`.
The file is not committed.

Every row has no scheme (so it matches `http` and `https`), includes subdomains
(so the apex row covers `www`), drops the query string and uses subpath
matching. One row for `consentfactory.com/` that keeps the rest of the path is
the default rule; more specific rows override it.

### What the fallback cannot express

Bulk Redirects has no patterns, so these differ from the Worker:

| Contract class | Worker | Fallback |
|---|---|---|
| Date archives | Any `/YYYY/...` | Only the years 2014 to 2025, listed one by one. `/2019/anything` goes to `/posts/`. |
| Sitemaps | Any name matching the sitemap pattern | Only the eight names the old site served. Numbered or `wp-sitemap-*` children take the default. |
| Author feeds | Default | `/posts/`, with the rest of `/author/...` |
| `/category/` or `/tag/` with no term; feeds of unknown terms | Default | `/posts/` |
| `/page/<not a number>/`, `/feed/<anything else>/` | Default | `/posts/` and `/atom.xml` |
| Anything below a parentless attachment page whose file migrated | Default | The file |
| The new site's own hosts | `404`, never a redirect | Not applicable: rows only match consentfactory.com and its subdomains |
| Upper-case or mixed-case paths | Matched ignoring case | Not documented; assume they take the default |

All of the differences are on URLs that end in a 404 either way, or that the
old site never served.

Not verified, because a Bulk Redirect List cannot be tested before it is live:
how a trailing slash on the request is matched, and how the kept path suffix is
joined to the target. `test/bulk.test.ts` checks the rows against the Worker
using the matching rules as Cloudflare documents them.
