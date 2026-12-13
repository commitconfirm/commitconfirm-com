# Cloudflare Pages versus Workers static assets for a Hugo site

Research for issue #2. All sources were read on 2026-12-11. Cloudflare documentation pages are cited by URL; where a page exposes a modified date it is given. This note states facts and which option each fact favours. It does not make the hosting decision.

Source key (used as `[n]` below):

| # | Source |
|---|--------|
| 1 | https://developers.cloudflare.com/pages/ (Pages overview) |
| 2 | https://blog.cloudflare.com/full-stack-development-on-cloudflare-workers/ (Cloudflare blog, 2025-04-08) |
| 3 | https://developers.cloudflare.com/workers/static-assets/migration-guides/migrate-from-pages/ (migration guide, modified 2026-11-30) |
| 4 | https://developers.cloudflare.com/changelog/product/pages/ (Pages changelog) |
| 5 | https://developers.cloudflare.com/pages/configuration/build-image/ (Pages build image) |
| 6 | https://developers.cloudflare.com/workers/ci-cd/builds/build-image/ (Workers Builds build image) |
| 7 | https://developers.cloudflare.com/workers/static-assets/redirects/ |
| 8 | https://developers.cloudflare.com/workers/static-assets/headers/ |
| 9 | https://developers.cloudflare.com/pages/configuration/serving-pages/ |
| 10 | https://developers.cloudflare.com/workers/static-assets/routing/static-site-generation/ (modified 2026-08-25) |
| 11 | https://developers.cloudflare.com/workers/static-assets/routing/advanced/html-handling/ |
| 12 | https://developers.cloudflare.com/workers/ci-cd/builds/ and https://developers.cloudflare.com/workers/ci-cd/builds/configuration/ |
| 13 | https://developers.cloudflare.com/workers/ci-cd/builds/build-branches/ (modified 2026-11-08) |
| 14 | https://developers.cloudflare.com/workers/previews/ and https://developers.cloudflare.com/workers/previews/custom-domains/ |
| 15 | https://developers.cloudflare.com/workers/ci-cd/builds/git-integration/github-integration/ |
| 16 | https://developers.cloudflare.com/pages/configuration/preview-deployments/ |
| 17 | https://developers.cloudflare.com/pages/configuration/branch-build-controls/ |
| 18 | https://developers.cloudflare.com/pages/platform/limits/ |
| 19 | https://developers.cloudflare.com/workers/platform/limits/ |
| 20 | https://developers.cloudflare.com/workers/ci-cd/builds/limits-and-pricing/ |
| 21 | https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/ |
| 22 | https://developers.cloudflare.com/workers/configuration/routing/workers-dev/ |
| 23 | https://developers.cloudflare.com/pages/how-to/redirect-to-custom-domain/ |
| 24 | https://developers.cloudflare.com/pages/how-to/www-redirect/ |
| 25 | https://developers.cloudflare.com/workers/configuration/routing/custom-domains/ |
| 26 | https://developers.cloudflare.com/pages/configuration/custom-domains/ |
| 27 | https://developers.cloudflare.com/rules/url-forwarding/ (redirect quotas) |
| 28 | https://developers.cloudflare.com/pages/platform/known-issues/ |
| 29 | https://developers.cloudflare.com/pages/framework-guides/deploy-a-hugo-site/ (modified 2026-10-16) |
| 30 | https://gohugo.io/host-and-deploy/host-on-cloudflare/ (Hugo docs) |
| 31 | https://gohugo.io/functions/css/sass/ (Hugo docs) |
| 32 | https://developers.cloudflare.com/pages/configuration/debugging-pages/ |
| 33 | https://developers.cloudflare.com/workers/ci-cd/builds/troubleshoot/ |
| 34 | Cloudflare's own Pages-to-Workers migration instructions for coding agents (served by Cloudflare's documentation MCP server; no public URL) |
| 35 | This repository at the branch point, and `curl -I` against the live site on 2026-12-11 |

## 1. Cloudflare's stated direction for Pages

- No deprecation, end-of-life or maintenance-mode notice for Pages exists in the Pages overview, the Pages changelog or the migration guide. [1][3][4]
- The 2025-04-08 blog post is the clearest statement: "Cloudflare Pages will continue to be supported", but "all of our investment, optimizations, and feature work will be dedicated to improving Workers", and "you should start with Workers". [2]
- The Pages overview now opens with: "For new static sites and full-stack applications, start with Cloudflare Workers", and points existing projects at the migration guide. [1] The Pages Hugo guide carries a similar note pointing at Workers static assets. [29]
- Pages is still being changed. 2026 changelog entries include a paid-plan file limit increase (2026-01-23), skipping superseded queued builds (2026-08-11), build image certificate updates (2026-10-23) and a 30-day retention rule for old deployments (2026-11-19). [4]
- Pages build images are being consolidated: v1 projects were moved to v3 on 2026-09-15 and v2 projects "will be automatically moved to v3 on 2027-02-23". Cloudflare says it gives six months' notice of such dates. [5] Staying on Pages therefore still involves occasional forced platform changes.

Favours Workers: the direction of investment. Favours Pages: no forced migration and no announced end date.

## 2. Feature parity for this site

| Feature | Pages | Workers static assets |
|---|---|---|
| `_headers` | Supported. 100 rules, 2,000 characters per line. [18] | Supported natively, same file in the asset directory, same limits. [3][8][19] |
| `_redirects` | Supported. 2,000 static + 100 dynamic rules. [18] | Supported natively, same limits. No domain-level, country, cookie or query-string matching. [7][19] |
| Custom 404 | Automatic: nearest `404.html` is served; with no `404.html` Pages falls back to the root `index.html` (SPA behaviour). [9] | Not automatic. Must set `assets.not_found_handling = "404-page"`; then the nearest `404.html` is served with status 404. [3][10] |
| Trailing slash / `.html` handling | Redirects `/x.html` to `/x` and `/x/index.html` to `/x/`. [9] Live site returns `308` for these. [35] | Default `html_handling = "auto-trailing-slash"` gives the same URL shapes, but the documented redirect status is `307`. [10][11][34] |
| Default response headers | Adds `Access-Control-Allow-Origin: *`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Content-Type-Options: nosniff`. [9] | Documented defaults are only `Content-Type`, `Cache-Control: public, max-age=0, must-revalidate`, `ETag`, `CF-Cache-Status`. [8] Cloudflare's migration instructions say to compare headers and restore the Pages defaults with `_headers` if they are wanted. [34] |
| Git-triggered builds | Built in (GitHub, GitLab). [28] | Workers Builds (GitHub, GitLab and others). Build command, deploy command (default `npx wrangler deploy`) and Preview command (default `npx wrangler preview`). Needs a Wrangler config file in the repo whose `name` matches the Worker. [12][33] |
| Preview deployments | Every non-production branch and every same-repo pull request; hash URL and branch alias on `pages.dev`; public by default; `X-Robots-Tag: noindex` added. [16] | Worker Previews: one Preview per branch, requires Wrangler 4.135.0 or later and a `previews` block; pull request comments on GitHub; public by default; `noindex` added automatically on `workers.dev` Preview URLs but not on custom-domain ones. [13][14][15] |
| Preview branch controls | All, none, or include/exclude patterns with wildcards. [17] | A single on/off checkbox for all non-production branches. The migration guide rates this as partial: "does not have the same level of configurability as Pages". [3][13] |
| Pin Hugo version | `HUGO_VERSION` environment variable; default in the v3 image is 0.147.7. Must be set separately for the Preview environment. [5][29] | `HUGO_VERSION` build variable; default is `extended_0.147.7`. [6] |
| Git submodules | The Pages clone step reads `.gitmodules` (the debugging guide treats a malformed `.gitmodules` as a clone failure). [32] The live site builds today with a submodule theme. [35] | Not documented by Cloudflare. [6][12][33] Hugo's official Cloudflare guide runs `git submodule update --init --recursive` itself in a build script. [30] |
| Custom domains on zones outside Cloudflare | Supported for subdomains. [26] | Not supported: the zone's nameservers must be on Cloudflare. [3][25] |

Facts specific to this repository [35]:

- There is no `_headers` or `_redirects` file and no Pages Functions, so the Workers target would be an assets-only Worker (no script, no `main`). [34]
- The theme provides a `404.html` layout, so on Workers `not_found_handling = "404-page"` is required to keep the current behaviour (live site returns 404 for unknown paths).
- `.gitmodules` lists two theme submodules, one of which is in the active theme list, so a build without submodules will fail or render wrongly.
- The theme compiles SCSS with Hugo's `toCSS`. Hugo's docs state that from v0.170.0 "Hugo no longer includes the LibSass transpiler" and Dart Sass is the only transpiler. [31] On either platform, pinning Hugo at or above 0.170.0 therefore means installing Dart Sass in the build, which is what Hugo's official build script does (it downloads Dart Sass, Hugo and optionally Go and Node at pinned versions rather than relying on the image). [30] Both platforms' default (0.147.7) predates that change. [5][6] The repository also commits `resources/_gen`, which can mask a missing transpiler.
- Hugo's own hosting guide for Cloudflare now targets Workers, not Pages: a `wrangler.jsonc` with `assets.directory = "./public"` and `not_found_handling = "404-page"`, a `build.sh`, deploy command `npx wrangler deploy`. [30]

## 3. Free plan limits

| Limit | Pages (Free) | Workers (Free) |
|---|---|---|
| Builds | 500 builds per month. [18] | 3,000 build minutes per month. [20] |
| Concurrent builds | 1. [18] | 1. [20] |
| Build timeout | 20 minutes. [18] | 20 minutes. [20] |
| Files per site | 20,000. [18] | 20,000 per Worker version. [19] |
| Max file size | 25 MiB. [18] | 25 MiB. [19] |
| Static asset requests | Free. | "Requests to static assets are free and unlimited." Only requests that invoke Worker code count against the 100,000 per day free limit; an assets-only Worker has none. [19][21] |
| Projects / Workers | 100 projects per account. [18] | 100 Workers per account. [19] |
| Custom domains | 100 per project. [18] | 100 per zone. [19] |
| Previews | Deployments older than 30 days are deleted except the 100 most recent and current production. [4][16] | 100 Previews per Worker; versions kept 30 days except the 100 most recent. [4][14] |
| Redirect rules (zone/account, both options) | Single Redirects: 10 rules per zone. Bulk Redirects: 15 rules, 5 lists, 10,000 URL redirects per account. [27] | Same. |

Neither option is constrained by free-plan limits for a small blog.

## 4. Platform hostnames and `www`

`*.pages.dev`:

- It cannot be switched off. Cloudflare's documented options are a Bulk Redirect from `<project>.pages.dev` to the custom domain (301, with subpath matching, preserve path suffix, preserve query string and include subdomains) and Cloudflare Access on preview deployments. [23][26]
- The built-in Access toggle protects preview deployments only, not the production `pages.dev` hostname or the custom domain. [16]
- The subdomain name cannot be changed without deleting and recreating the project. [28]

`*.workers.dev`:

- It can be switched off: `workers_dev = false` in the Wrangler config, or Disable under Settings > Domains & Routes. If only the dashboard is changed, the next Wrangler deploy turns it back on. [22]
- Disabling it "does not disable Version URLs, Preview URLs, or Deployment URLs". Those are controlled by `preview_urls` and protected with Cloudflare Access. [14][22]
- The docs do not describe redirecting `workers.dev` to a custom domain. [22]

`www` to apex (identical on both):

- Custom domains match exactly; the apex and `www` are separate hostnames. [25]
- Documented method: a redirect rule (Bulk Redirect or Single Redirect) plus a proxied placeholder DNS record for `www` (`A 192.0.2.1`, or `AAAA 100::`). [24][25]
- Observed on 2026-12-11: `www` on the live site returns `200` and serves the site; it does not redirect to the apex. [35] So `www` is currently attached as a serving hostname and a redirect is new work under either option.
- Pages cannot attach a custom domain to a hostname that already has a Worker routed on it. [28]

Favours Workers: the platform hostname can be removed outright. On Pages it can only be redirected.

## 5. Migration steps

From the migration guide and Hugo's guide [3][30][34]:

1. Add a Wrangler config to the repo: `name`, `compatibility_date`, `assets.directory = "./public"`, `assets.not_found_handling = "404-page"`. No `main`.
2. Decide the build: either rely on the image's Hugo via `HUGO_VERSION`, or use a build script that installs pinned Hugo (and Dart Sass if needed) and initialises submodules.
3. Create the Worker with Workers Builds connected to the repo; set build, deploy and Preview commands; set build variables (Pages build variables are not carried over).
4. Add a `previews` block and enable preview builds if previews are wanted.
5. Verify on `workers.dev` or a Preview URL: a page, a deep link, a missing URL (must be 404 with the custom page), `/posts` without a trailing slash, response headers.
6. Record current DNS records and Pages domain settings for rollback.
7. Cut over each hostname: delete the Pages CNAME and remove the domain from the Pages project, then add the Worker Custom Domain.
8. Disable automatic deployments on the Pages project; keep the project until the cutover is verified; delete it afterwards.
9. Set `workers_dev = false` (and `preview_urls` as wanted) once the custom domain works.

## 6. Migration risks and complications

- **Cutover gap.** "The dashboard cannot add a Workers Custom Domain on a hostname that already has a CNAME record", so the Pages record must be removed first: "Plan for a possible interruption between deleting the record and adding the Worker Custom Domain." Wrangler can replace an existing record during Custom Domain setup, which shortens the gap but changes DNS without a separate step. A temporary Worker Route can be used to test production traffic before cutover. [3]
- **Rollback** is manual: remove the Worker Custom Domain and restore the Pages custom domain. [3]
- **`pages.dev` does not transfer.** Any external links to the `pages.dev` hostname stop working once the Pages project is deleted. [34]
- **404 handling is opt-in** on Workers. Forgetting `not_found_handling` changes behaviour for missing URLs. [3][10]
- **Redirect status changes** from `308` to `307` for trailing-slash and `.html` canonicalisation. [11][34][35]
- **Default security and CORS headers disappear** unless re-added through `_headers`. [8][9][34]
- **Submodules** are an undocumented area for Workers Builds; plan to initialise them explicitly. [30]
- **Preview model differs.** Previews need a recent Wrangler and a `previews` block; branch filtering is all-or-nothing; pull requests from forks do not get Pages previews either. [3][13][28]
- **Deleting the old Pages project** can fail when it has more than 100 deployments; Cloudflare documents a script-based workaround. [28]
- **Range requests.** Workers static assets return `200` with the full file instead of `206`. Pages is documented as also returning `200` for range requests, so this is not a regression. [9][21]
- **Staying on Pages** has its own risks: no new features, periodic forced build-image moves, and Browser Integrity Check that cannot be turned off for a Pages project. [2][5][28]

## 7. Which facts favour which option

Favour staying on Pages:

- It works today with zero configuration in the repo, and Cloudflare says it will continue to be supported. [2]
- Custom 404, default security headers and submodule cloning are automatic. [9][32]
- Finer control over which branches get previews. [17]
- No DNS cutover and no risk of an interruption.

Favour moving to Workers static assets:

- All Cloudflare investment goes there, and both Cloudflare's and Hugo's current guides for a new Hugo site target Workers. [1][2][30]
- The `workers.dev` hostname can be disabled; `pages.dev` cannot. [22][26]
- Build and serving configuration lives in the repo (Wrangler config and optional build script) rather than only in the dashboard. [12][30]
- Larger build allowance and the same free static serving. [20][21]

Neutral (same on both): `_headers` and `_redirects` support and limits, file limits, Hugo version pinning by `HUGO_VERSION`, the `www` to apex redirect method, and the Dart Sass requirement for newer Hugo versions.

## 8. Not verified

- Whether Workers Builds clones git submodules automatically. Cloudflare's docs are silent; only Hugo's guide shows an explicit step. [30]
- Whether the Hugo binary in the Pages build image is the extended edition. The Pages docs give only a version number; the Workers image docs say `extended_0.147.7`. [5][6]
- Which Pages build image version and which `HUGO_VERSION` this project currently uses, and whether a Bulk Redirect or Access policy already exists for its `pages.dev` hostname. These are dashboard-only settings and were not inspected.
- Whether the theme's `toCSS` call still works unchanged on Hugo 0.170.0 or later with Dart Sass installed. No build was run.
- The `307` versus `308` difference and the missing default headers on Workers are taken from documentation, not from a test deployment.
- The dashboard limits of the free plan were read from docs, not from the account.
