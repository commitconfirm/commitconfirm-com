# Hosting

How commitconfirm.com is built and served, and which settings live outside this repository.

> **Status: the move is done.** Since 2026-12-13 the site is served by the Cloudflare Worker `commitconfirm-com`. The old Cloudflare Pages project still exists, with its deployments disabled and no custom domains, until it is deleted on or after 2026-12-27; see [Move from Pages](#move-from-pages). The dashboard values below were observed on 2026-12-13. The one section still marked **TO FILL IN** is the one for consentfactory.com.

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
| `compatibility_date` | `2026-12-13`, the date of the move | Required by Wrangler. Has no effect without Worker code. |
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
- Pages inserted the Cloudflare Web Analytics script into every HTML page through a project setting. Workers has no such setting; the zone's automatic Web Analytics setup inserts the script instead. See [Web Analytics](#web-analytics).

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
| `Strict-Transport-Security` | `max-age=300` | The first step of the HSTS ramp, started 2026-12-13. Removed when HSTS is enabled at the zone. |
| `X-Robots-Tag` | `noindex`, on `workers.dev` hostnames only | Previews are never indexed. |

Not sent, on purpose: `Access-Control-Allow-Origin` (Pages added a wildcard; nothing needs it), `Cross-Origin-Resource-Policy` and `Cross-Origin-Embedder-Policy` (they would break feed readers and old hotlinks). The long-lived `Strict-Transport-Security` value will be a zone setting, so that it also covers the redirects this file cannot reach; see [Zone settings](#zone-settings-for-commitconfirmcom).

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

The last row is what a preview address answers for an unknown path when the request is not a browser navigation (no `Sec-Fetch-Mode: navigate` header), which includes a plain `curl`. Browsers get the 404 page. To see the 404 page with `curl`, add `-H 'Sec-Fetch-Mode: navigate'`. On `commitconfirm.com` an unknown path gets the 404 page with all headers, with or without that header.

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

Confirmed against the dashboard on 2026-12-13: the build command, the deploy command and preview builds. The answers to the two questions the documentation leaves open:

- Does Workers Builds clone submodules by itself? Not determined. `build.sh` fetches them either way, so a successful build does not show it.
- Does the build image run `./build.sh` without a `chmod`? Yes. The file is committed with the executable bit (mode `100755`), the build command is `./build.sh` alone, and the production builds succeed.

### Worker domains

Observed on 2026-12-13.

| Setting | Value |
|---|---|
| Custom domain | `commitconfirm.com` (Production). Cloudflare creates and manages its DNS record. |
| Production `workers.dev` | disabled; the address returns 404 |
| Preview URLs | enabled |

The custom domain is added in the dashboard, not in `wrangler.toml`. The next production deploy after it was added (Wrangler 4.171.0) left the custom domain attached. The temporary route `commitconfirm.com/*` used before the swap was removed once the custom domain was attached.

### Zone settings for commitconfirm.com

Observed on 2026-12-13, from the dashboard and with `curl`.

| Setting | Before the move | Target | Observed after the change |
|---|---|---|---|
| SSL/TLS encryption mode | Flexible | Full (strict) | Full (strict) |
| Minimum TLS version | 1.0 | 1.2 | 1.2 (`curl --tls-max 1.1` fails) |
| Always Use HTTPS | off | on | on (`http://commitconfirm.com/` returns 301 to https) |
| HSTS | off | set at the zone edge, per the security header policy | not enabled at the zone yet. `static/_headers` sends `max-age=300` as the first ramp step. Zone HSTS (12 months, includeSubDomains, no preload) is planned on or after 2026-12-20. |
| Redirect rule: `www` to apex | none | 301, path and query string preserved | live: rule "Redirect www to apex", wildcard `http*://www.*` to `https://${2}`, 301, query string preserved. `https://www.commitconfirm.com/posts/?a=1` returns one 301 to `https://commitconfirm.com/posts/?a=1`; the `http://` form also returns one 301 to the https apex. |
| Bulk Redirect: `commitconfirm-com.pages.dev` to apex | none | present while the Pages project exists | live: account list `pages_dev_to_apex` with rule "Redirect pages.dev to apex", to `https://commitconfirm.com`, 301, with preserve query string, include subdomains, subpath matching and preserve path suffix. Returns 301 with path and query string kept. |
| Other rules (page, transform, cache, configuration, origin, firewall) | none | none | none: no rewrite, configuration, origin, transform, cache or page rules |
| Email Address Obfuscation | on | off | off |
| Browser cache TTL | 4 hours | 4 hours (default, unchanged) | 4 hours |

### Web Analytics

Until the move, every HTML page served from Pages carried a Cloudflare Web Analytics script that the Pages project inserted at the edge. Since the move, the zone's automatic Web Analytics setup inserts the script (`static.cloudflareinsights.com/beacon.min.js`) on the Worker's custom domain. This was confirmed in a real browser after the swap on 2026-12-13. The script is inserted for browsers only and is not visible to `curl`. It is still the only difference between this repository's build output and the live pages.

### DNS records for commitconfirm.com

Observed on 2026-12-13. The "before" column holds only what was publicly observable before the move. Verification tokens and report addresses are left out on purpose.

| Purpose | Before the move | After the move |
|---|---|---|
| Apex (web) | CNAME to the Pages hostname, proxied | Worker custom domain record, managed by Cloudflare, proxied |
| `www` (web) | CNAME to the Pages hostname, proxied | `A www 192.0.2.1`, proxied: a placeholder for the redirect rule |
| MX | Microsoft 365 | unchanged |
| SPF | `v=spf1 include:spf.protection.outlook.com ~all` | unchanged by the move. `-all` is planned around 2027-01-10. |
| DKIM | none | `selector1` and `selector2` CNAMEs to Microsoft 365 DKIM, 2048-bit, signing enabled |
| DMARC | none | `v=DMARC1; p=none` with `rua` to Cloudflare DMARC Management. `p=reject` is planned around 2027-01-10, after clean reports. |
| CAA | none | `issue` and `issuewild` for `pki.goog` and `letsencrypt.org` |
| Microsoft 365 service records | `autodiscover` and two device-enrolment CNAMEs | unchanged |
| DNSSEC | on, validating | unchanged |

Full record table:

| Type | Name | Content | Proxy | TTL | Notes |
|---|---|---|---|---|---|
| Worker | `commitconfirm.com` | `commitconfirm-com` | Proxied | Auto | Created by the Worker custom domain. Read-only in the DNS dashboard. |
| A | `www` | `192.0.2.1` | Proxied | Auto | Placeholder so the redirect rule can answer. No server is behind it. |
| CAA | `commitconfirm.com` | `0 issue "pki.goog"` | DNS only | | Cloudflare also serves its own CA entries alongside these four. |
| CAA | `commitconfirm.com` | `0 issue "letsencrypt.org"` | DNS only | | |
| CAA | `commitconfirm.com` | `0 issuewild "pki.goog"` | DNS only | | |
| CAA | `commitconfirm.com` | `0 issuewild "letsencrypt.org"` | DNS only | | |
| MX | `commitconfirm.com` | `commitconfirm-com.mail.protection.outlook.com`, priority 0 | DNS only | 1 hr | Microsoft 365 |
| TXT | `commitconfirm.com` | `v=spf1 include:spf.protection.outlook.com ~all` | DNS only | | SPF |
| TXT | `commitconfirm.com` | Microsoft 365 domain verification (value omitted) | DNS only | | |
| TXT | `_dmarc` | `v=DMARC1; p=none`, with `rua` to Cloudflare DMARC Management (address omitted) | DNS only | | |
| CNAME | `selector1._domainkey` | Microsoft 365 DKIM hostname | DNS only | | 2048-bit, signing enabled |
| CNAME | `selector2._domainkey` | Microsoft 365 DKIM hostname | DNS only | | 2048-bit, signing enabled |
| CNAME | `autodiscover` | `autodiscover.outlook.com` | DNS only | 1 hr | |
| CNAME | `enterpriseenrollment` | `enterpriseenrollment-s.manage.microsoft.com` | DNS only | 1 hr | |
| CNAME | `enterpriseregistration` | `enterpriseregistration.windows.net` | DNS only | 1 hr | |

### Zone settings and DNS records for consentfactory.com

**TO FILL IN** by the work that redirects that domain. Nothing about it is changed by this move.

## Move from Pages

The order follows Cloudflare's migration guide. Each step is a live change made outside this repository. Steps 1 to 6 were done on 2026-12-13. Step 7 is due on or after 2026-12-27.

1. Create the Worker `commitconfirm-com`, connect this repository with Workers Builds using the settings above, and let it build. Verify the site on a preview address: pages, the 404 page, trailing-slash redirects and the `X-Robots-Tag: noindex` header.
2. Set the zone to minimum TLS 1.2, Always Use HTTPS on and SSL mode Full (strict).
3. Fill in the DNS and zone tables above from the dashboard. Record the Pages project's custom domain settings. Disable automatic deployments on the Pages project.
4. Optionally add a temporary Worker route on the apex to test real traffic.
5. At a quiet time: delete the Pages CNAME records, remove both custom domains from the Pages project, immediately add `commitconfirm.com` as a custom domain on the Worker, add the `www` placeholder record and redirect rule, remove any temporary route, and verify. A brief interruption between deleting the records and adding the custom domain is expected.
6. Add the Bulk Redirect from `commitconfirm-com.pages.dev` to the apex.
7. Two weeks later, delete the Pages project together with its Bulk Redirect list `pages_dev_to_apex` and rule.

State of the Pages project `commitconfirm-com` since 2026-12-13: automatic deployments are disabled for production and preview, and both custom domains are removed. Removing them deleted both CNAME records to `commitconfirm-com.pages.dev`.

Rollback, while the Pages project exists: remove the Worker custom domain and the `www` A record, then add both custom domains to the Pages project again, which recreates the CNAME records.

### After the move, verify

- Every page matches the Pages output, apart from the Web Analytics script.
- `curl -I https://www.commitconfirm.com/posts/` returns 301 to `https://commitconfirm.com/posts/`.
- `curl -I http://commitconfirm.com/` returns 301 to `https://`.
- `curl --tls-max 1.1 https://commitconfirm.com/` fails.
- An unknown path returns 404 with the site's 404 page.
- `curl -sI` on `/`, a post, an image, an unknown path (with and without `-H 'Sec-Fetch-Mode: navigate'`) and a URL without its trailing slash shows the headers in [Response headers](#response-headers), and no `X-Robots-Tag`.
- The production `workers.dev` address does not serve the site.

Result on 2026-12-13: the redirect, TLS, header, 404 and `workers.dev` checks passed. `/` returns 200 with the `_headers` set and no `X-Robots-Tag`, and `/posts` returns 307 to `/posts/`.
