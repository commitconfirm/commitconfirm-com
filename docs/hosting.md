# Hosting

How commitconfirm.com is built and served, and which settings live outside this repository.

> **Status: the move is not finished.** The repository half is in place. The site is still served by the old Cloudflare Pages project until the live steps in [Move from Pages](#move-from-pages) are done. Sections marked **TO FILL IN** are completed during those steps; nothing in them is known from the repository.

The decision behind this setup is in [ADR 0001](adr/0001-workers-static-assets.md).

## Summary

| What | Where |
|---|---|
| Site generator | Hugo, standard edition, version pinned in `build.sh` |
| Build | `./build.sh`, which writes the site to `public/` |
| Serving | A Cloudflare Worker with static assets only (no Worker code), configured in `wrangler.toml` |
| Deploys | Cloudflare Workers Builds, on every push to `main` |
| Previews | Workers Builds, for every other branch, on a `workers.dev` preview address |
| Checks | GitHub Actions (`.github/workflows/checks.yml`) on pull requests and on pushes to `main`. It never deploys. |

## Build

`build.sh` is the only definition of the build. Cloudflare, GitHub Actions and local builds all run it.

It does four things:

1. Downloads the pinned Hugo release into `.build-tools/` and verifies its SHA-256 checksum. The download is skipped when that version is already there.
2. Fetches the one git submodule, the `hugo-admonitions` module (`git submodule update --init --recursive`).
3. Deletes `public/`.
4. Runs `hugo`, passing on any arguments it was given.

It runs on Linux (x86-64 and arm64) and macOS, and needs `bash`, `curl`, `tar`, `git` and either `sha256sum` or `shasum`.

```sh
./build.sh                    # what Cloudflare runs
./build.sh --panicOnWarning   # what the checks run: Hugo warnings fail the build
```

### Changing the Hugo version

Edit `HUGO_VERSION` at the top of `build.sh` and replace the three checksums below it with the values from `hugo_<version>_checksums.txt` on the Hugo release page. No Hugo version is set anywhere else: not in the Cloudflare dashboard and not in the workflow.

The standard edition is enough: the site's stylesheet is plain CSS and `hugo-admonitions` ships compiled CSS, so nothing needs Sass. (Hugo dropped its built-in LibSass and the separate extended edition in v0.170.0.) Linux releases are `.tar.gz` archives; the macOS release is a `.pkg` installer, which `build.sh` unpacks with `pkgutil` and does not install.

### Templates, styles and the font

There is no theme. The templates are in `layouts/`; they came from the `maverick` theme, whose MIT licence is kept as `LICENSE-maverick`.

- **Styles:** `assets/css/styles.css` and `assets/css/syntax.css` are joined, minified and fingerprinted into one linked file. Pages carry no `<style>` blocks and no `style=` attributes.
- **Syntax highlighting:** by classes (`noClasses = false` in `hugo.toml`). `assets/css/syntax.css` is generated and must be regenerated if `markup.highlight.style` changes: `.build-tools/hugo-<version>/hugo gen chromastyles --style=monokailight`, keeping the comment at the top of the file.
- **Font:** Bricolage Grotesque is served from `static/fonts/bricolage-grotesque/`, which also holds its licence and a README recording where the file came from. Its `@font-face` rule sets `font-display: swap`, so text shows in the fallback font until the file arrives.
- **`img` shortcode:** `width` must be one of the percentages listed in `layouts/_shortcodes/img.html`, each of which has a class in `styles.css`; any other value fails the build.
- **Admonitions:** `themes/hugo-admonitions` is pinned at a release tag and links its own fingerprinted stylesheet from the page body.

## Serving

`wrangler.toml` defines the Worker. Wrangler itself is pinned in `package.json` and `package-lock.json`; Worker previews need 4.135.0 or later.

| Setting | Value | Effect |
|---|---|---|
| `name` | `commitconfirm-com` | Must match the Worker's name in the Cloudflare dashboard, or builds fail. |
| `compatibility_date` | set at the move | Required by Wrangler. Has no effect without Worker code. |
| `workers_dev` | `false` | The Worker has no production `workers.dev` address. |
| `preview_urls` | `true` | Branch previews get a `workers.dev` preview address. |
| `previews` | empty | Required for `wrangler preview`. Nothing differs between previews and production. |
| `assets.directory` | `./public` | The built site. |
| `assets.not_found_handling` | `404-page` | Unknown paths get `404.html` with status 404. |
| `assets.html_handling` | `auto-trailing-slash` | `/posts/foo` redirects to `/posts/foo/`. |

Differences from Cloudflare Pages that a reader of old notes should know:

- Trailing-slash redirects are 307 on Workers. Pages used 308.
- Path matching is case-sensitive, as it was on Pages.
- Workers does not add the three headers Pages added by default (`X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Access-Control-Allow-Origin: *`). Headers the site wants go in `static/_headers`; see [Response headers](#response-headers).
- Pages inserted the Cloudflare Web Analytics script into every HTML page through a project setting. Workers has no such setting. See [Web Analytics](#web-analytics).

### Response headers

`static/_headers` sets the headers of every static asset response. Hugo copies it to `public/_headers`, which Workers reads and does not serve.

| Header | Value | Why |
|---|---|---|
| `Content-Security-Policy` | see below | The page may load only what the site itself serves. |
| `X-Content-Type-Options` | `nosniff` | The browser trusts the declared content type. |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | Other sites learn the origin, not the page. |
| `X-Frame-Options` | `DENY` | No framing, for browsers that predate `frame-ancestors`. |
| `Permissions-Policy` | sensors, camera, microphone, geolocation, payment, USB and Topics all off | The site uses none of them. |
| `Cross-Origin-Opener-Policy` | `same-origin` | A window opened from another site cannot reach this one. |
| `X-Robots-Tag` | `noindex`, on `workers.dev` hostnames only | Previews are never indexed. |

Not sent, on purpose: `Access-Control-Allow-Origin` (Pages added a wildcard; nothing needs it), `Cross-Origin-Resource-Policy` and `Cross-Origin-Embedder-Policy` (they would break feed readers and old hotlinks), and `Strict-Transport-Security` (a zone setting; see [Zone settings](#zone-settings-for-commitconfirmcom)).

The content security policy, one directive at a time:

| Directive | Value | Effect |
|---|---|---|
| `default-src` | `'none'` | Anything not listed below is blocked: frames, media, plugins, workers. |
| `script-src` | `https://static.cloudflareinsights.com` | Only the Cloudflare Web Analytics script. No inline script, no script from this site. JSON-LD blocks are data and are not affected. |
| `style-src` | `'self'` | Linked stylesheets from this site. No `<style>` blocks, no `style=` attributes. |
| `img-src` | `'self'` | Images from this site. No hotlinks, no `data:` images. |
| `font-src` | `'self'` | The self-hosted font. |
| `connect-src` | `'self' https://cloudflareinsights.com` | Where the Web Analytics script reports: this site's `/cdn-cgi/rum` when Cloudflare inserts the script, `cloudflareinsights.com` when the script tag is in the templates. |
| `base-uri`, `form-action`, `frame-ancestors` | `'none'` | No `<base>`, no form submission, no framing. |
| `upgrade-insecure-requests` | | An `http:` subresource is fetched over https. |

Rules for changing it:

- A page that breaks the policy still builds; the browser drops the offending part without a visible error. `scripts/check-html-policy.py` turns that into a failed check. Change the policy and the script together.
- `script-src` names the host, not the script's path, because the script Cloudflare inserts is served from a versioned path below `beacon.min.js`.
- The `hugo-admonitions` stylesheet contains one `data:` image, the open/close marker of a collapsible admonition. `img-src 'self'` blocks it, so collapsible admonitions are not available and the check fails on one. Using them means adding `data:` to `img-src`.
- `_headers` allows 100 rules and 2,000 characters per line, and a header set twice by matching rules is joined with a comma.
- `_headers` does not reach responses that Cloudflare produces before the Worker: the `www` redirect, the http-to-https redirect and `/cdn-cgi/` paths.

Which responses carry the headers, as measured on a preview address on 2026-12-13:

| Response | Headers |
|---|---|
| 200: pages, images, stylesheets, the font | all |
| 307: trailing-slash redirects | all |
| 404 with the site's 404 page | all |
| 404 with the body `Not found` | none, apart from Cloudflare's own `X-Robots-Tag: noindex` on `workers.dev` |

The last row is what a preview address answers for an unknown path when the request is not a browser navigation (no `Sec-Fetch-Mode: navigate` header), which includes a plain `curl`. Browsers get the 404 page. To see the 404 page with `curl`, add `-H 'Sec-Fetch-Mode: navigate'`.

### Hostnames

| Hostname | Behaviour | Configured in |
|---|---|---|
| `commitconfirm.com` | Serves the site. The only indexable copy. | Worker custom domain (dashboard) |
| `www.commitconfirm.com` | 301 to `https://commitconfirm.com`, same path and query string | Zone redirect rule plus a proxied placeholder DNS record (dashboard) |
| Production `workers.dev` address | Off | `wrangler.toml` |
| Preview `workers.dev` addresses | One per non-`main` branch. Public to anyone with the address. Cloudflare adds `X-Robots-Tag: noindex`. | `wrangler.toml` and Workers Builds |
| `commitconfirm-com.pages.dev` | Redirects to the apex with a Bulk Redirect while the old Pages project exists | Dashboard |

`_redirects` cannot redirect a whole hostname on Workers, which is why the `www` redirect is a zone rule and not a file in this repository.

### Previews

Every push to a branch other than `main` builds a preview, including `research/*` branches. Workers Builds has one switch for this and no branch patterns. Previews are built with the production `baseURL`, so absolute links in a preview point at the live site. The free plan keeps 100 previews per Worker and deletes the oldest automatically.

## Checks

`.github/workflows/checks.yml` runs on every pull request and on pushes to `main`:

1. `./build.sh --panicOnWarning`.
2. `npx wrangler deploy --dry-run`, which validates `wrangler.toml` without credentials.
3. `scripts/check-html-policy.py`, first its self-test and then over `public/`. It fails on anything the content security policy would block: `style=` attributes, `<style>` elements, inline event handlers, any `<script>` that is not JSON-LD, frames, forms, plugins, media elements, `<base>`, collapsible admonitions, and any image, stylesheet, icon or CSS `url()` that is not on the site's own origin. Python standard library only.
4. `./scripts/check-links.sh`: lychee, offline, over `public/`. It checks relative links, root-relative links, fragments, and absolute links to `https://commitconfirm.com`, which it maps back onto `public/`. Links to other sites are not checked.

The workflow has read-only access to the repository, uses no secrets and holds no Cloudflare credential. Its actions are pinned to commit SHAs, and lychee is pinned by version and checksum in the workflow file.

To run the same checks locally, install [lychee](https://github.com/lycheeverse/lychee) and run:

```sh
./build.sh --panicOnWarning
python3 scripts/check-html-policy.py
./scripts/check-links.sh
npm ci && npx wrangler deploy --dry-run
```

## Settings that live only in the Cloudflare dashboard

These cannot be tracked in the repository. They are recorded here so the setup can be rebuilt.

### Workers Builds

| Setting | Value |
|---|---|
| Worker name | `commitconfirm-com` |
| Repository | `commitconfirm/commitconfirm-com` |
| Production branch | `main` |
| Root directory | repository root |
| Build command | `./build.sh` |
| Deploy command | `npx wrangler deploy` (the default) |
| Preview builds | enabled |
| Preview command | `npx wrangler preview` (the default) |
| Build variables | none. In particular no `HUGO_VERSION` and no `SKIP_DEPENDENCY_INSTALL`: Workers Builds must run `npm ci` so that `npx wrangler` is the pinned version. |

**TO FILL IN at the move:** confirm each row against the dashboard, and record the answers to the two questions the documentation leaves open:

- Does Workers Builds clone submodules by itself? (`build.sh` fetches them either way.)
- Does the build image run `./build.sh` without a `chmod`? (The file is committed with the executable bit.)

### Worker domains

**TO FILL IN at the move.**

| Setting | Value |
|---|---|
| Custom domain | _to fill in_ |
| Production `workers.dev` | _to fill in (expected: disabled)_ |
| Preview URLs | _to fill in (expected: enabled)_ |

The custom domain is added in the dashboard, not in `wrangler.toml`. After the first production deploy that follows, confirm that `wrangler deploy` left the custom domain attached.

### Zone settings for commitconfirm.com

**TO FILL IN at the move.** The target values are decided; the column of observed values is filled from the dashboard.

| Setting | Before the move | Target | Observed after the change |
|---|---|---|---|
| SSL/TLS encryption mode | _to fill in_ | Full (strict) | _to fill in_ |
| Minimum TLS version | _to fill in_ | 1.2 | _to fill in_ |
| Always Use HTTPS | off | on | _to fill in_ |
| HSTS | off | set at the zone edge, per the security header policy | _to fill in_ |
| Redirect rule: `www` to apex | none | 301, path and query string preserved | _to fill in_ |
| Bulk Redirect: `commitconfirm-com.pages.dev` to apex | none | present while the Pages project exists | _to fill in_ |
| Other rules (page, transform, cache, configuration, origin, firewall) | none | none | _to fill in_ |
| Email Address Obfuscation | on | _to fill in_ | _to fill in_ |
| Browser cache TTL | 4 hours | _to fill in_ | _to fill in_ |

### Web Analytics

**TO FILL IN at the move.** Today every HTML page served from Pages carries a Cloudflare Web Analytics script that the Pages project inserts at the edge; it is the only difference between this repository's build output and the live pages. It stops when the site leaves Pages. Record here whether the zone's automatic Web Analytics setup takes over on the Worker's custom domain, and if it does not, what was decided.

### DNS records for commitconfirm.com

**TO FILL IN at the move, from the dashboard, before any record is changed.** Record every record: type, name, content, proxy status and TTL. The table below holds only what was publicly observable before the move.

| Purpose | Before the move | After the move |
|---|---|---|
| Apex (web) | CNAME to the Pages hostname, proxied | _to fill in (created by the Worker custom domain)_ |
| `www` (web) | CNAME to the Pages hostname, proxied | _to fill in (proxied placeholder record for the redirect rule)_ |
| MX | Microsoft 365 | unchanged |
| SPF | `v=spf1 include:spf.protection.outlook.com ~all` | unchanged by the move |
| DKIM | none | _to fill in_ |
| DMARC | none | _to fill in_ |
| CAA | none | _to fill in_ |
| Microsoft 365 service records | `autodiscover` and two device-enrolment CNAMEs | unchanged |
| DNSSEC | on, validating | unchanged |

Full record table:

| Type | Name | Content | Proxy | TTL | Notes |
|---|---|---|---|---|---|
| _to fill in_ | | | | | |

### Zone settings and DNS records for consentfactory.com

**TO FILL IN** by the work that redirects that domain. Nothing about it is changed by this move.

## Move from Pages

The order follows Cloudflare's migration guide. Each step is a live change made outside this repository.

1. Create the Worker `commitconfirm-com`, connect this repository with Workers Builds using the settings above, and let it build. Verify the site on a preview address: pages, the 404 page, trailing-slash redirects and the `X-Robots-Tag: noindex` header.
2. Set the zone to minimum TLS 1.2, Always Use HTTPS on and SSL mode Full (strict).
3. Fill in the DNS and zone tables above from the dashboard. Record the Pages project's custom domain settings. Disable automatic deployments on the Pages project.
4. Optionally add a temporary Worker route on the apex to test real traffic.
5. At a quiet time: delete the Pages CNAME records, remove both custom domains from the Pages project, immediately add `commitconfirm.com` as a custom domain on the Worker, add the `www` placeholder record and redirect rule, remove any temporary route, and verify. A brief interruption between deleting the records and adding the custom domain is expected.
6. Add the Bulk Redirect from `commitconfirm-com.pages.dev` to the apex.
7. Two weeks later, delete the Pages project and its Bulk Redirect.

Rollback, while the Pages project exists: remove the Worker custom domain and the `www` placeholder record and rule, then restore the recorded Pages custom domains and DNS records.

### After the move, verify

- Every page matches the Pages output, apart from the Web Analytics script.
- `curl -I https://www.commitconfirm.com/posts/` returns 301 to `https://commitconfirm.com/posts/`.
- `curl -I http://commitconfirm.com/` returns 301 to `https://`.
- `curl --tls-max 1.1 https://commitconfirm.com/` fails.
- An unknown path returns 404 with the site's 404 page.
- `curl -sI` on `/`, a post, an image, an unknown path (with and without `-H 'Sec-Fetch-Mode: navigate'`) and a URL without its trailing slash shows the headers in [Response headers](#response-headers), and no `X-Robots-Tag`.
- The production `workers.dev` address does not serve the site.
