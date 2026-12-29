# Hosting

How commitconfirm.com is built and served, and which settings live outside this repository.

> **Status: the move is done.** Since 2026-12-13 the site is served by the Cloudflare Worker `commitconfirm-com`. The old Cloudflare Pages project was deleted on 2026-12-28; see [Move from Pages](#move-from-pages). The dashboard values below were observed on 2026-12-13 unless a later date is given. consentfactory.com has redirected to this site since 2026-12-13, and its cutover was finished on 2026-12-28; see [Zone settings and DNS records for consentfactory.com](#zone-settings-and-dns-records-for-consentfactorycom).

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
| `X-Robots-Tag` | `noindex`, on `workers.dev` hostnames only | Previews are never indexed. |

Not sent, on purpose: `Access-Control-Allow-Origin` (Pages added a wildcard; nothing needs it), `Cross-Origin-Resource-Policy` and `Cross-Origin-Embedder-Policy` (they would break feed readers and old hotlinks). `Strict-Transport-Security` is not set in this file. HSTS is set at the zone (12 months, includeSubDomains, no preload), so that it also covers the redirects this file cannot reach; see [Zone settings](#zone-settings-for-commitconfirmcom).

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
| `commitconfirm-com.pages.dev` | Not served since the Pages project was deleted on 2026-12-28 (HTTP 530). From 2026-12-13 until then a Bulk Redirect sent it to the apex. | Not configured |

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

#### Merging while the preview build is running

A pull request merged while the preview build of `commitconfirm-com` is still running gets that build cancelled about ten seconds after the merge. GitHub then shows the check "Workers Builds: commitconfirm-com" as failed. This happened on pull requests 46, 50 and 51, each merged about a minute after it was opened.

The failure is cosmetic: production builds on `main` are not affected. What triggers the cancellation, the deletion of the head branch or the closing of the pull request, is inferred and not confirmed.

The site build takes about 80 to 90 seconds, and its check can appear late, after "Build and check links" and "Workers Builds: consentfactory-redirects" have already passed. Before merging, wait until all three checks are listed and completed.

### Worker domains

Observed on 2026-12-13.

| Setting | Value |
|---|---|
| Custom domain | `commitconfirm.com` (Production). Cloudflare creates and manages its DNS record. |
| Production `workers.dev` | disabled; the address returns 404 |
| Preview URLs | enabled |

The custom domain is added in the dashboard, not in `wrangler.toml`. The next production deploy after it was added (Wrangler 4.171.0) left the custom domain attached. The temporary route `commitconfirm.com/*` used before the swap was removed once the custom domain was attached.

### Zone settings for commitconfirm.com

Observed on 2026-12-13, from the dashboard and with `curl`. The HSTS and Bulk Redirect rows were observed on 2026-12-28.

| Setting | Before the move | Target | Observed after the change |
|---|---|---|---|
| SSL/TLS encryption mode | Flexible | Full (strict) | Full (strict) |
| Minimum TLS version | 1.0 | 1.2 | 1.2 (`curl --tls-max 1.1` fails) |
| Always Use HTTPS | off | on | on (`http://commitconfirm.com/` returns 301 to https) |
| HSTS | off | 12 months, includeSubDomains, no preload, set at the zone edge | on at the zone: 12 months, includeSubDomains, no preload. Responses carry `strict-transport-security: max-age=31536000; includeSubDomains`. The one-week `max-age=300` ramp step sent from `static/_headers` from 2026-12-13 has been removed. Enabled on 2026-12-28. The apex 200, the `www` 301, a 307 and a 404 each carry the header exactly once; redirects answered over plain http carry none. The zone's No-Sniff Header option is off: `nosniff` comes from `static/_headers`. |
| Redirect rule: `www` to apex | none | 301, path and query string preserved | live: rule "Redirect www to apex", wildcard `http*://www.*` to `https://${2}`, 301, query string preserved. `https://www.commitconfirm.com/posts/?a=1` returns one 301 to `https://commitconfirm.com/posts/?a=1`; the `http://` form also returns one 301 to the https apex. |
| Bulk Redirect: `commitconfirm-com.pages.dev` to apex | none | present while the Pages project exists | removed: the rule "Redirect pages.dev to apex" and the account list `pages_dev_to_apex` were deleted on 2026-12-28, after the Pages project. From 2026-12-13 until then the rule returned 301 to `https://commitconfirm.com` with path and query string kept. |
| Other rules (page, transform, cache, configuration, origin, firewall) | none | none | none: no rewrite, configuration, origin, transform, cache or page rules |
| Email Address Obfuscation | on | off | off |
| Browser cache TTL | 4 hours | 4 hours (default, unchanged) | 4 hours |

### Web Analytics

Until the move, every HTML page served from Pages carried a Cloudflare Web Analytics script that the Pages project inserted at the edge. Since the move, the zone's automatic Web Analytics setup inserts the script (`static.cloudflareinsights.com/beacon.min.js`) on the Worker's custom domain. This was confirmed in a real browser after the swap on 2026-12-13. The script is inserted for browsers only and is not visible to `curl`. It is still the only difference between this repository's build output and the live pages.

When the Pages project was deleted on 2026-12-28, the delete dialog listed the Web Analytics entry for the `pages.dev` hostname as removed with it. That was not checked separately afterwards.

### DNS records for commitconfirm.com

Observed on 2026-12-13, with one record added to the table on 2026-12-28. The "before" column holds only what was publicly observable before the move. Verification tokens and report addresses are left out on purpose.

| Purpose | Before the move | After the move |
|---|---|---|
| Apex (web) | CNAME to the Pages hostname, proxied | Worker custom domain record, managed by Cloudflare, proxied |
| `www` (web) | CNAME to the Pages hostname, proxied | `A www 192.0.2.1`, proxied: a placeholder for the redirect rule |
| MX | Microsoft 365 | unchanged |
| SPF | `v=spf1 include:spf.protection.outlook.com ~all` | unchanged by the move. `-all` is planned around 2027-01-10. |
| DKIM | none | `selector1` and `selector2` CNAMEs to Microsoft 365 DKIM, 2048-bit, signing enabled |
| DMARC | none | `v=DMARC1; p=none` with `rua` to Cloudflare DMARC Management. `p=reject` is planned around 2027-01-10, after clean reports. In the 30 days to 2026-12-28 DMARC Management showed 1 reported email, which passed. |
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
| TXT | `commitconfirm.com` | Google Search Console domain verification (value omitted) | DNS only | | Added 2026-12-13. Must be kept. |
| TXT | `_dmarc` | `v=DMARC1; p=none`, with `rua` to Cloudflare DMARC Management (address omitted) | DNS only | | |
| CNAME | (name omitted) | Bing verification (value omitted) | | | Seen in the dashboard on 2026-12-28, which lists 17 records. Not in this table before that date; when it was added is not recorded. |
| CNAME | `selector1._domainkey` | Microsoft 365 DKIM hostname | DNS only | | 2048-bit, signing enabled |
| CNAME | `selector2._domainkey` | Microsoft 365 DKIM hostname | DNS only | | 2048-bit, signing enabled |
| CNAME | `autodiscover` | `autodiscover.outlook.com` | DNS only | 1 hr | |
| CNAME | `enterpriseenrollment` | `enterpriseenrollment-s.manage.microsoft.com` | DNS only | 1 hr | |
| CNAME | `enterpriseregistration` | `enterpriseregistration.windows.net` | DNS only | 1 hr | |

### Zone settings and DNS records for consentfactory.com

Since 2026-12-13 every URL on `consentfactory.com` and `www.consentfactory.com` returns one 301 to commitconfirm.com. The Worker `consentfactory-redirects` answers them; its code and redirect map are in `redirector/`, and Workers Builds deploys it from that directory. Since step 6 on 2026-12-28 no public DNS record points at the shared hosting where the old WordPress site still exists. The plan and its step numbers are in [issue 20](https://github.com/commitconfirm/commitconfirm-com/issues/20), [issue 32](https://github.com/commitconfirm/commitconfirm-com/issues/32) and [issue 33](https://github.com/commitconfirm/commitconfirm-com/issues/33).

Observed on 2026-12-13, from the dashboard and with `curl`. What step 6 changed was observed on 2026-12-28.

#### Worker routes

| Route | Worker | On failure |
|---|---|---|
| `consentfactory.com/*` | `consentfactory-redirects` | fail open |
| `www.consentfactory.com/*` | `consentfactory-redirects` | fail open |

The routes have no scheme, so they match http and https. Query strings are dropped.

#### Zone settings

| Setting | Before the cutover | After the cutover |
|---|---|---|
| SSL/TLS encryption mode | Full (strict), automatic mode enabled | unchanged |
| Minimum TLS version | 1.2 | unchanged |
| Always Use HTTPS | on | off, so that an http request reaches the Worker and redirects in one hop |
| HSTS | on: 6 months, includeSubDomains, preload | on: 6 months, includeSubDomains, no preload. Responses carry `strict-transport-security: max-age=15552000; includeSubDomains`. |
| Custom rule "CV CAPTCHA" | enabled: managed challenge on `/cv/` | disabled, not deleted |
| Custom rule "Block WP-Admin Logins" | enabled: block on the WordPress login and admin paths | disabled, not deleted |
| Other custom rules | one skip rule for a fixed address | left unchanged |
| Bot Fight Mode | on | off |
| Email Address Obfuscation | on | unchanged |
| DMARC Management | offered, not enabled | unchanged |
| Web Analytics | not recorded | set to Disable on 2026-12-28 (step 6) |

#### Registrar

Cloudflare Registrar. Expires 2027-03-23, auto-renew on, as recorded on 2026-12-13. On 2026-12-28 the Cloudflare dashboard showed the registration as renewing on 2027-02-21. The two dates differ and which one applies has not been checked. DNSSEC is signed. The domain, its proxied records and its certificates must be kept for as long as the redirects are wanted.

#### DNS records

Verification tokens, report addresses and server addresses are left out on purpose.

| Purpose | Before the cutover | After the cutover |
|---|---|---|
| Apex and `www` (web) | A records to the shared-hosting address, proxied | `A 192.0.2.0`, proxied, since step 6 on 2026-12-28: placeholders with no server behind them. The Worker routes answer in front of them. |
| `ftp`, `mysql`, `ssh` | A records to the shared-hosting address, proxied | removed at step 6 on 2026-12-28 |
| One CNAME for a personal host | DNS only | removed at step 6 on 2026-12-28 |
| MX | Microsoft 365 | unchanged |
| SPF | `v=spf1 include:spf.protection.outlook.com -all` | unchanged |
| DKIM | `selector1` and `selector2` CNAMEs to Microsoft 365 DKIM | unchanged by the cutover. `selector2` is 2048-bit since the key rotation on 2026-12-13. `selector1` is 2048-bit since the second rotation on 2026-12-28. After that rotation Microsoft 365 Defender showed "Rotating keys for this domain and signing DKIM signatures." To recheck on or after 2027-01-01: the status is back to plain signing, and a real outbound message shows `dkim=pass` and `dmarc=pass`. |
| DMARC | `v=DMARC1; p=reject` with a `rua` report address | unchanged |
| CAA | none | `issue` and `issuewild` for `pki.goog` and `letsencrypt.org`, added at step 6 on 2026-12-28 |
| Microsoft 365 service records | `autodiscover`, two device-enrolment CNAMEs, and five older sign-in and Skype for Business records | `msoid`, `lyncdiscover` and `sip` CNAMEs and the `_sip._tls` SRV were removed on 2026-12-13, before the cutover. The `_sipfederationtls._tcp` SRV is kept on purpose. |
| Search Console verification | none | TXT at the apex, added 2026-12-13. Must be kept. |
| DNSSEC | signed | unchanged |

Full record table, after step 6 on 2026-12-28:

| Type | Name | Content | Proxy | TTL | Notes |
|---|---|---|---|---|---|
| A | `consentfactory.com` | `192.0.2.0` | Proxied | Auto | Placeholder so the Worker route can answer. No server is behind it. |
| A | `www` | `192.0.2.0` | Proxied | Auto | Placeholder, as above. |
| CAA | `consentfactory.com` | `0 issue "pki.goog"` | DNS only | | Cloudflare also serves its own CA entries alongside these four. |
| CAA | `consentfactory.com` | `0 issue "letsencrypt.org"` | DNS only | | |
| CAA | `consentfactory.com` | `0 issuewild "pki.goog"` | DNS only | | |
| CAA | `consentfactory.com` | `0 issuewild "letsencrypt.org"` | DNS only | | |
| MX | `consentfactory.com` | `consentfactory-com.mail.protection.outlook.com`, priority 0 | DNS only | 4 hr | Microsoft 365 |
| TXT | `consentfactory.com` | `v=spf1 include:spf.protection.outlook.com -all` | DNS only | 4 hr | SPF |
| TXT | `consentfactory.com` | Microsoft 365 domain verification (value omitted) | DNS only | 4 hr | |
| TXT | `consentfactory.com` | Google Search Console domain verification (value omitted) | DNS only | | Added 2026-12-13. Must be kept. |
| TXT | `_dmarc` | `v=DMARC1; p=reject`, with a `rua` report address (address omitted) | DNS only | Auto | |
| CNAME | `selector1._domainkey` | Microsoft 365 DKIM | DNS only | Auto | 2048-bit since the second rotation on 2026-12-28 |
| CNAME | `selector2._domainkey` | Microsoft 365 DKIM | DNS only | Auto | 2048-bit |
| CNAME | `autodiscover` | `autodiscover.outlook.com` | DNS only | Auto | |
| CNAME | `enterpriseenrollment` | `enterpriseenrollment.manage.microsoft.com` | DNS only | Auto | |
| CNAME | `enterpriseregistration` | `enterpriseregistration.windows.net` | DNS only | Auto | |
| SRV | `_sipfederationtls._tcp` | `1 5061 sipfed.online.lync.com`, priority 100 | DNS only | 4 hr | Kept on purpose. |

Removed at step 6: the `ftp`, `mysql` and `ssh` A records, which were unused, and one DNS-only CNAME for a personal host.

#### Verification

The private inventory of 406 old URLs was replayed against the live site on 2026-12-13, on both hosts, over http and https. All 406 returned exactly one 301 to the expected commitconfirm.com URL. Of the targets, 381 return 200 and 25 return 404 by decision.

Search Console: a change of address from consentfactory.com to commitconfirm.com was filed on 2026-12-13, and the sitemap was submitted for commitconfirm.com.

The soak ran from 2026-12-13 and passed. Read on 2026-12-28:

- Worker `consentfactory-redirects`: 44.61k invocations since 2026-12-13, all answered 301, 0.0% errors, P99 CPU time 2.3 ms. The busiest day was roughly 5,000 to 6,000 requests, read off the dashboard chart, against the free limit of 100,000 a day.
- Search Console: the change of address is registered from 2026-12-13, and neither property shows server or redirect errors. commitconfirm.com has 94 pages indexed and its sitemap was last read on 2026-12-23 with 91 URLs. On consentfactory.com 97% of crawl responses are 301.
- Replay: 429 paths (the 406-URL inventory and 23 samples) on both hosts over http and https, 1,716 requests. Each returned exactly one 301 to the expected URL. Of the 406 targets, 381 return 200 and 25 return 404, the decided set.

The scheduled checks on 2026-12-20 and 2026-12-27 could not reach the sites from their sandbox, so the soak was judged on 2026-12-28.

After step 6 on 2026-12-28 the same 1,716-request replay passed again. The MX, SPF, DMARC, DKIM, Microsoft 365 CNAME and SRV answers were identical before and after the change. The removed names return no answer, DNSSEC validates and the certificate verifies. The mail test that issue 33 asks for, one message sent and one received, has not been run.

#### Rollback

Until step 6: turn Always Use HTTPS on, re-enable the two custom rules and Bot Fight Mode, and delete the two routes; WordPress then answers again with no DNS change. Since step 6 on 2026-12-28 the apex and `www` A records must also be put back to the shared-hosting address, which is kept privately with the other values from before step 6, and this works only while the hosting account exists. Browsers and crawlers that already received a 301 keep it.

#### Still to do

- The mail test of step 6: one message sent from and one received at consentfactory.com ([issue 33](https://github.com/commitconfirm/commitconfirm-com/issues/33)).
- The two disabled custom rules are still in the zone. Whether to delete them is undecided.
- The DKIM recheck on or after 2027-01-01, described in the DNS table above ([issue 26](https://github.com/commitconfirm/commitconfirm-com/issues/26)).
- The owner cancels the shared hosting no earlier than two weeks after step 6, so on or after 2027-01-11 ([issue 34](https://github.com/commitconfirm/commitconfirm-com/issues/34)).

## Move from Pages

The order follows Cloudflare's migration guide. Each step is a live change made outside this repository. Steps 1 to 6 were done on 2026-12-13. Step 7 was done on 2026-12-28.

1. Create the Worker `commitconfirm-com`, connect this repository with Workers Builds using the settings above, and let it build. Verify the site on a preview address: pages, the 404 page, trailing-slash redirects and the `X-Robots-Tag: noindex` header.
2. Set the zone to minimum TLS 1.2, Always Use HTTPS on and SSL mode Full (strict).
3. Fill in the DNS and zone tables above from the dashboard. Record the Pages project's custom domain settings. Disable automatic deployments on the Pages project.
4. Optionally add a temporary Worker route on the apex to test real traffic.
5. At a quiet time: delete the Pages CNAME records, remove both custom domains from the Pages project, immediately add `commitconfirm.com` as a custom domain on the Worker, add the `www` placeholder record and redirect rule, remove any temporary route, and verify. A brief interruption between deleting the records and adding the custom domain is expected.
6. Add the Bulk Redirect from `commitconfirm-com.pages.dev` to the apex.
7. Two weeks later, delete the Pages project together with its Bulk Redirect list `pages_dev_to_apex` and rule.

From 2026-12-13 the Pages project `commitconfirm-com` had automatic deployments disabled for production and preview and both custom domains removed. Removing them deleted both CNAME records to `commitconfirm-com.pages.dev`.

On 2026-12-28 the Pages project was deleted, and then the Bulk Redirect rule "Redirect pages.dev to apex" and its list `pages_dev_to_apex`. Afterwards `commitconfirm.com` returns 200 with the expected content, the Worker `commitconfirm-com` is unchanged, and `commitconfirm-com.pages.dev` no longer serves (HTTP 530).

There is no rollback to Pages any more. While the project existed it was: remove the Worker custom domain and the `www` A record, then add both custom domains to the Pages project again, which recreates the CNAME records.

### After the move, verify

- Every page matches the Pages output, apart from the Web Analytics script.
- `curl -I https://www.commitconfirm.com/posts/` returns 301 to `https://commitconfirm.com/posts/`.
- `curl -I http://commitconfirm.com/` returns 301 to `https://`.
- `curl --tls-max 1.1 https://commitconfirm.com/` fails.
- An unknown path returns 404 with the site's 404 page.
- `curl -sI` on `/`, a post, an image, an unknown path (with and without `-H 'Sec-Fetch-Mode: navigate'`) and a URL without its trailing slash shows the headers in [Response headers](#response-headers), and no `X-Robots-Tag`.
- The production `workers.dev` address does not serve the site.

Result on 2026-12-13: the redirect, TLS, header, 404 and `workers.dev` checks passed. `/` returns 200 with the `_headers` set and no `X-Robots-Tag`, and `/posts` returns 307 to `/posts/`.
