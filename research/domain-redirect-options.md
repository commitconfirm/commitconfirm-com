# Ways to redirect a whole domain path-for-path on Cloudflare

Research for issue #3. All sources are Cloudflare's own documentation (plus hstspreload.org for the preload list), read on 2026-12-11. Limits and syntax are quoted from those pages as they stood that day; nothing here was tested against a live zone. Lines marked **Inference** are reasoning from the cited facts, not statements found in the docs.

This note states facts and which option each fact favours. It does not pick an option.

## The question

Once WordPress is gone, every `consentfactory.com/<path>` and `www.consentfactory.com/<path>` must 301 to a mapped URL on `commitconfirm.com`. Four mechanisms are compared: Single Redirects (Redirect Rules), Bulk Redirects, a Pages or Workers static-assets project with a `_redirects` file, and a small Worker. Cloudflare Snippets are covered briefly because the docs point to them, though they are not on the Free plan.

## Comparison

| | Single Redirects | Bulk Redirects | `_redirects` (Pages / Workers static assets) | Worker script |
|---|---|---|---|---|
| Scope | Per zone | Per account, lists reusable across zones | Per project; path-only rules | Per route or Custom Domain |
| Free-plan count limit | 10 rules per zone | 15 rules, 5 lists, 10,000 URL redirects across lists | 2,000 static + 100 dynamic rules (2,100 total), 1,000 characters per rule | 100,000 requests/day, 10 ms CPU per request; no documented limit on mappings beyond script size |
| Wildcards | Yes (`*`, with `${1}` replacement) | No; "subpath matching" and "include subdomains" flags instead | Yes: one `*` splat per rule, `:placeholder` segments | Anything JavaScript can express |
| Regex | No on Free and Pro (Business and Enterprise only) | No | No | Yes |
| Can match on query string | Yes (the matched URL includes the query; `http.request.uri.query` field) | No (source URL cannot contain a query string) | No ("Query parameters: not supported") | Yes |
| Can match on hostname | Yes | Yes | No ("Domain-level redirects: not supported") | Yes |
| Default status | 301 | 301 | 302 (301 must be written on each line) | Whatever the code returns |
| Needs an origin server | No; proxied placeholder DNS record | No; proxied placeholder DNS record | No; the project is the origin | No; Custom Domain, or route plus proxied placeholder record |
| Where the map lives | Zone config (dashboard, API, Terraform) | Account config (dashboard, CSV import, API) | A file in a repo, deployed by a build | Code in a repo, deployed by Wrangler |
| TLS for apex + `www` | Universal SSL on the proxied records | Universal SSL on the proxied records | Certificate issued when each hostname is added as a custom domain | Certificate issued per Custom Domain, or Universal SSL with a route |

Sources for the table are given per option below.

## What every option shares

- **No origin server is needed.** Cloudflare documents an "originless" setup: a proxied DNS record pointing at a reserved placeholder address lets Redirect Rules, Page Rules or Workers handle the request, and the request never reaches that address. The DNS docs give `192.0.2.0` (A) and `100::` (AAAA); the "redirect one domain to another" guide gives `192.0.2.1` and `100::`. Both IPv4 addresses are in the RFC 5737 documentation range. [Create DNS records, "Originless setups"](https://developers.cloudflare.com/dns/manage-dns-records/how-to/create-dns-records/#originless-setups); [Redirect one domain to another](https://developers.cloudflare.com/fundamentals/manage-domains/redirect-domain/) (read 2026-12-11).
- **The zone must stay on Cloudflare with proxied records.** Single Redirects and Bulk Redirects "require that you proxy the DNS records of your domain (or subdomain) through Cloudflare". [Redirects overview](https://developers.cloudflare.com/rules/url-forwarding/) (read 2026-12-11). Worker routes need a proxied DNS record too. [Workers routes](https://developers.cloudflare.com/workers/configuration/routing/routes/) (read 2026-12-11).
- **Both hostnames need covering explicitly.** Apex and `www` are separate hostnames for DNS records, Worker Custom Domains (exact match, no wildcards) and Pages custom domains. [Workers Custom Domains](https://developers.cloudflare.com/workers/configuration/routing/custom-domains/) (read 2026-12-11).

## TLS and HSTS

The legacy site sends `Strict-Transport-Security: max-age=15552000; includeSubDomains; preload`.

- **Browsers that have seen that header will only use HTTPS for the apex and every subdomain for up to 180 days after their last visit** (15,552,000 seconds). Cloudflare's HSTS page warns that if HTTPS is removed before HSTS is disabled or the max-age has run out, "your website becomes inaccessible to visitors" for that period. It lists what not to do while HSTS is in force: switch records from Proxied to DNS only, pause Cloudflare, move nameservers away, redirect HTTPS to HTTP, or let the certificate lapse or mismatch. [HSTS](https://developers.cloudflare.com/ssl/edge-certificates/additional-options/http-strict-transport-security/) (read 2026-12-11).
- **So every option must serve a valid certificate for `consentfactory.com` and `www.consentfactory.com` for as long as the redirect exists.** A redirect that only answers on port 80 would not be reached by returning browsers. **Inference** from the HSTS behaviour above.
- **Universal SSL covers this at no cost for the rule-based options.** On a full-setup zone it covers the apex and first-level subdomains, on all plans including Free; deeper subdomains need Advanced Certificate Manager or Total TLS. Cloudflare can only serve the certificate for records that are Proxied. [Universal SSL](https://developers.cloudflare.com/ssl/edge-certificates/universal-ssl/); [Create a subdomain, "SSL/TLS for subdomains"](https://developers.cloudflare.com/dns/manage-dns-records/how-to/create-subdomain/) (read 2026-12-11).
- **`includeSubDomains` reaches subdomains other than `www`.** Any other subdomain of the legacy domain that still resolves must also answer over HTTPS, or returning browsers cannot open it. [HSTS](https://developers.cloudflare.com/ssl/edge-certificates/additional-options/http-strict-transport-security/) (read 2026-12-11).
- **Worker Custom Domains and Pages custom domains issue their own certificates.** A Custom Domain creates the DNS record and certificate for that exact hostname. Pages custom domains can be blocked by CAA records that do not permit Cloudflare's issuers. [Workers Custom Domains](https://developers.cloudflare.com/workers/configuration/routing/custom-domains/); [Pages custom domains](https://developers.cloudflare.com/pages/configuration/custom-domains/) (read 2026-12-11).
- **Preload-list membership has its own rules.** hstspreload.org requires a max-age of at least 31,536,000 seconds for submissions since 11 October 2017, HTTP-to-HTTPS redirection on the same host, HTTPS on all subdomains, and, where the HTTPS site redirects, the HSTS header on the redirect response itself. Removal reaches users only through browser updates and "takes months". The site's current max-age (15,552,000) is below today's submission minimum. [hstspreload.org](https://hstspreload.org/) (read 2026-12-11). Whether the domain is actually on the preload list was not checked.
- **Cloudflare's HSTS setting adds the header to "all HTTPS requests"; plain HTTP responses do not carry it.** The page does not say whether edge-generated redirects from Redirect Rules or Bulk Redirects carry it. [HSTS](https://developers.cloudflare.com/ssl/edge-certificates/additional-options/http-strict-transport-security/) (read 2026-12-11). In a Worker the response headers are under the code's control.
- **Redirects can interfere with certificate validation paths.** Cloudflare suggests excluding `/.well-known/*` from redirect rules so HTTP domain-control validation and Pages domain validation keep working. [Rules troubleshooting](https://developers.cloudflare.com/rules/reference/troubleshooting/) (read 2026-12-11). This bears on any catch-all rule.

## Option 1: Single Redirects (Redirect Rules)

- **Free plan: 10 rules per zone, wildcards yes, regex no.** Pro 25, Business 50, Enterprise 300; regex needs Business or Enterprise. Quotas are per zone. [Redirects overview, "Availability"](https://developers.cloudflare.com/rules/url-forwarding/#availability) (read 2026-12-11).
- **Wildcard rules match the whole request URL and substitute captures.** Example from the docs: Request URL `https://example.com/old-path/*`, Target URL `https://example.com/new-path/${1}`, with a "Preserve query string" toggle. `http*://` matches both schemes and shifts the capture numbers. [Page Rules migration guide](https://developers.cloudflare.com/rules/reference/page-rules-migration/); [Create a redirect rule in the dashboard](https://developers.cloudflare.com/rules/url-forwarding/single-redirects/create-dashboard/) (read 2026-12-11).
- **Wildcard semantics.** `wildcard` is case-insensitive, `strict wildcard` case-sensitive; the entire field value must match; only `*` is special (`?` and `/` are literal). `wildcard_replace()` can be used once per expression and cannot be nested with `regex_replace()`. [Operators, "Wildcard matching"](https://developers.cloudflare.com/ruleset-engine/rules-language/operators/#wildcard-matching); [Functions](https://developers.cloudflare.com/ruleset-engine/rules-language/functions/) (read 2026-12-11).
- **Query strings are matchable.** `http.request.full_uri` includes the query string (example value `https://www.example.org/articles/index?section=539061&expand=comments`), and `http.request.uri.query` holds the query without the `?`. [http.request.full_uri](https://developers.cloudflare.com/ruleset-engine/rules-language/fields/reference/http.request.full_uri/); [Fields reference](https://developers.cloudflare.com/ruleset-engine/rules-language/fields/reference/) (read 2026-12-11).
- **Custom expressions are capped at 4,096 characters.** [Expressions, "Maximum rule expression length"](https://developers.cloudflare.com/ruleset-engine/rules-language/expressions/#maximum-rule-expression-length) (read 2026-12-11).
- **Order.** Single Redirects run before Bulk Redirects; a redirect is a terminating action, so the first matching redirect rule wins. [Redirects overview, "Execution order"](https://developers.cloudflare.com/rules/url-forwarding/#execution-order) (read 2026-12-11).
- **Origin.** None; proxied placeholder record. [Redirect one domain to another](https://developers.cloudflare.com/fundamentals/manage-domains/redirect-domain/) (read 2026-12-11).

Mappings:

| Mapping | Expressible? |
|---|---|
| `/<slug>/` to same path | Yes, one wildcard rule (`https://*consentfactory.com/*` to `https://commitconfirm.com/${2}`), or `concat("https://commitconfirm.com", http.request.uri.path)`. |
| `/tag/x/` to `/tags/x/` | Yes, one wildcard rule with a capture. |
| `/feed/` to `/atom.xml` | Yes, one static rule. |
| `/?p=123` | Yes, but each distinct ID-to-URL pair is its own rule (there is no lookup table), drawn from the 10. One wildcard rule can send all `/?p=*` to a single target. **Inference** from the rule model. |
| Catch-all to home | Yes, as the last rule (first match wins). |
| About 200 distinct URLs | Only if they collapse into at most 10 patterns. Arbitrary one-to-one pairs do not fit. A same-path allow-list (`http.request.uri.path in {...}`) is bounded by the 4,096-character expression limit, which 200 paths are likely to exceed. **Inference.** |

A same-path wildcard and a catch-all to the home page cannot both be the fallback: sending known slugs to the same path and everything else to home requires the known slugs to be enumerated. **Inference**; it applies to every option, and is the point at which the 10-rule limit bites.

## Option 2: Bulk Redirects

- **Free plan: 15 Bulk Redirect Rules, 5 lists, 10,000 URL redirects across lists, per account.** [Redirects overview, "Availability"](https://developers.cloudflare.com/rules/url-forwarding/#availability) (read 2026-12-11).
- **Entries are static.** "They do not support string replacement operations or regular expressions", and wildcards are not supported in source URLs. [Bulk Redirects](https://developers.cloudflare.com/rules/url-forwarding/bulk-redirects/); [Concepts](https://developers.cloudflare.com/rules/url-forwarding/bulk-redirects/concepts/) (read 2026-12-11).
- **Four per-entry flags stand in for wildcards.** Subpath matching (source `/foo/` also matches `/foo/bar`; at most 16 slashes in the source path), Preserve path suffix (carries `bar` to the target), Include subdomains (apex entry also matches `www`), Preserve query string. A source with no scheme matches both `http` and `https`. [How Bulk Redirects work](https://developers.cloudflare.com/rules/url-forwarding/bulk-redirects/how-it-works/); [Parameters](https://developers.cloudflare.com/rules/url-forwarding/bulk-redirects/reference/parameters/) (read 2026-12-11).
- **A source URL cannot contain a query string** (nor a port or fragment). [Supported URL components](https://developers.cloudflare.com/rules/url-forwarding/bulk-redirects/reference/url-components/); [Error 10053](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-10xxx-errors/error-10053/) (read 2026-12-11).
- **Precedence among overlapping entries.** Between two subpath-matching entries the more specific path wins; exact hostname beats Include subdomains; a specific scheme beats schemeless. [How Bulk Redirects work, "Determining the URL redirect to apply"](https://developers.cloudflare.com/rules/url-forwarding/bulk-redirects/how-it-works/) (read 2026-12-11).
- **Import.** CSV with columns source, target, status, preserve query string, include subdomains, subpath matching, preserve path suffix; no header row; status defaults to 301. [CSV file format](https://developers.cloudflare.com/rules/url-forwarding/bulk-redirects/reference/csv-file-format/) (read 2026-12-11).
- **Origin.** None; Cloudflare's own `www`-to-apex guide pairs a Bulk Redirect with a proxied `A 192.0.2.1` record. [Redirect www to domain apex](https://developers.cloudflare.com/pages/how-to/www-redirect/) (read 2026-12-11).

Mappings:

| Mapping | Expressible? |
|---|---|
| `/<slug>/` to same path | Yes: one entry per slug, or a single root entry with Subpath matching and Preserve path suffix. |
| `/tag/x/` to `/tags/x/` | Yes: source `consentfactory.com/tag/`, target `https://commitconfirm.com/tags/`, Subpath matching and Preserve path suffix on. |
| `/feed/` to `/atom.xml` | Yes, one exact entry. |
| `/?p=123` | No. The query string cannot be part of the source, so `/?p=123` matches as `/` and goes wherever `/` goes. Different IDs cannot go to different targets. |
| Catch-all to home | Yes: root entry with Subpath matching on and Preserve path suffix off. |
| About 200 distinct URLs | Yes; 200 of 10,000 entries. |

Not confirmed in the docs: whether an exact (non-subpath) entry is guaranteed to beat a subpath-matching root entry (the precedence rules quoted cover two subpath entries), and whether `/slug` and `/slug/` are treated as the same source.

## Option 3: `_redirects` in a Pages or Workers static-assets project

- **Limits are the same on Pages and Workers, Free and Paid:** 2,000 static and 100 dynamic redirects (2,100 total), 1,000 characters per rule. [Pages limits](https://developers.cloudflare.com/pages/platform/limits/); [Workers limits, "Static Assets"](https://developers.cloudflare.com/workers/platform/limits/) (read 2026-12-11).
- **Syntax.** `[source] [destination] [code?]`, one per line; default code 302; source is a path that may contain one `*` splat (reused as `:splat`) and `:placeholders`; destination may be an absolute external URL. The topmost matching rule wins; static rules should come before dynamic ones; "redirects are always followed, regardless of whether or not an asset matches". [Pages redirects](https://developers.cloudflare.com/pages/configuration/redirects/); [Workers static-assets redirects](https://developers.cloudflare.com/workers/static-assets/redirects/) (read 2026-12-11).
- **Not supported: query parameters and domain-level redirects.** Both appear as "No" in the support table on both pages (same sources, read 2026-12-11).
- **Rules do not apply to requests handled by code.** `_redirects` is skipped for requests served by Pages Functions or by Worker code. (Same sources.)
- **Cost.** Requests that do not invoke Functions or the Worker script are "free and unlimited". [Pages Functions pricing](https://developers.cloudflare.com/pages/functions/pricing/); [Static assets billing](https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/) (read 2026-12-11). The billing pages do not say in so many words that a `_redirects` hit counts as a static request.
- **Hostnames.** A Pages apex custom domain requires the zone to be on Cloudflare in the same account; each hostname is added in the project, and Free allows 100 custom domains per project. [Pages custom domains](https://developers.cloudflare.com/pages/configuration/custom-domains/); [Pages limits](https://developers.cloudflare.com/pages/platform/limits/) (read 2026-12-11).
- **Because rules are path-only, they apply on every hostname the project serves.** Putting legacy rules such as `/tag/*` or a `/*` catch-all in the main site's `_redirects` would also fire on `commitconfirm.com`. A separate project that serves only the legacy hostnames avoids that. **Inference** from "domain-level redirects: not supported".

Mappings:

| Mapping | Expressible? |
|---|---|
| `/<slug>/` to same path | Yes: one static line per slug, or `/* https://commitconfirm.com/:splat 301`. |
| `/tag/x/` to `/tags/x/` | Yes: `/tag/* https://commitconfirm.com/tags/:splat 301`. |
| `/feed/` to `/atom.xml` | Yes, one static line. |
| `/?p=123` | No. Query parameters cannot be matched, so these fall to whatever rule matches `/`. |
| Catch-all to home | Yes: `/* https://commitconfirm.com/ 301` as the last line. |
| About 200 distinct URLs | Yes; 200 of 2,000 static rules. |

## Option 4: A Worker script

- **Free plan: 100,000 requests per day (shared with Pages Functions), 10 ms CPU per request, 100 Workers per account.** Over the daily limit the route fails open (request passes to whatever is behind it) or closed (error 1027), as configured; the count resets at midnight UTC. [Workers limits](https://developers.cloudflare.com/workers/platform/limits/); [Pages Functions pricing](https://developers.cloudflare.com/pages/functions/pricing/) (read 2026-12-11).
- **Attaching it.** A Custom Domain makes the Worker the origin for one exact hostname, creating DNS record and certificate; it cannot coexist with an existing CNAME on that hostname and does not support wildcards. A route needs a proxied DNS record; route patterns cannot contain query parameters but match URLs that have them when the pattern ends in `*`. 1,000 routes and 100 custom domains per zone. [Workers Custom Domains](https://developers.cloudflare.com/workers/configuration/routing/custom-domains/); [Workers routes](https://developers.cloudflare.com/workers/configuration/routing/routes/); [Workers limits](https://developers.cloudflare.com/workers/platform/limits/) (read 2026-12-11).
- **Expressiveness.** Cloudflare's own example keeps a `Map` of path to target and returns `Response.redirect(location, 301)`. The script sees the full URL, so host, path and query string can all drive the mapping. [Workers example: Bulk redirects](https://developers.cloudflare.com/workers/examples/bulk-redirects/) (read 2026-12-11).
- **Combining with `_redirects`.** A Worker with static assets can carry a `_redirects` file for path rules and code for the rest, but `_redirects` is not applied to requests the Worker code serves. [Workers static-assets redirects](https://developers.cloudflare.com/workers/static-assets/redirects/) (read 2026-12-11).

Mappings: all six are expressible, including distinct targets per `?p=` ID. The constraints are the daily request quota on Free and having code to maintain and deploy.

## Snippets (not available on Free)

Cloudflare's redirect docs point to Snippets for "more complex and customized redirect logic". They are not available on the Free plan (Pro 25 snippets, Business 50, Enterprise 300), with 5 ms execution time, 2 MB memory and 32 KB package size. [Snippets](https://developers.cloudflare.com/rules/snippets/) (read 2026-12-11).

## Combining options

- **Single and Bulk Redirects can be layered.** Single Redirects are evaluated first and a redirect ends evaluation, so a few Single Redirect rules (for example ones keyed on the query string) can sit in front of a Bulk Redirect list. [Redirects overview, "Execution order"](https://developers.cloudflare.com/rules/url-forwarding/#execution-order) (read 2026-12-11).
- **Bulk Redirects run in front of a Pages project or Worker**, so they can be combined with `_redirects`. [Pages redirects, "Surpass `_redirects` limits"](https://developers.cloudflare.com/pages/configuration/redirects/#surpass-_redirects-limits) (read 2026-12-11).
- The documented execution order lists Rules products only; it does not place Workers in it.

## Facts that separate the options

- **Query-string URLs (`/?p=123`) with distinct targets:** only Single Redirects and a Worker can do it. Single Redirects spend one of 10 Free rules per distinct ID. Bulk Redirects and `_redirects` cannot see the query string at all.
- **About 200 one-to-one mappings:** fit Bulk Redirects (10,000), `_redirects` (2,000 static) and a Worker. They do not fit Single Redirects on Free unless they reduce to 10 or fewer patterns.
- **Pattern rewrites (`/tag/x/` to `/tags/x/`):** all four can do it; Bulk Redirects through subpath matching rather than wildcards.
- **Hostname awareness:** Single Redirects, Bulk Redirects and Workers can match the host. `_redirects` cannot, which favours a dedicated project for the legacy hostnames if that route is taken.
- **Map kept in the repo and reviewed like code:** `_redirects` and a Worker by default. Single and Bulk Redirects are account configuration, reachable through the API or Terraform.
- **No build or deploy, no request quota:** Single and Bulk Redirects. A Worker on Free has the 100,000 requests/day quota; `_redirects` hits are documented as free where no code runs.
- **TLS:** no option avoids it. HSTS with `includeSubDomains` means apex, `www` and any other live subdomain must keep valid HTTPS for at least the remaining max-age; Universal SSL or the per-hostname certificates of Pages and Worker Custom Domains cover apex and `www` on Free.

## Not verified

- Nothing was tested on a live zone; all behaviour is as documented.
- Whether edge-generated redirects (Single or Bulk) carry the zone's HSTS header.
- Whether the legacy domain is actually on the browser preload list.
- Bulk Redirects: exact-entry versus subpath-entry precedence, and trailing-slash equivalence of source paths.
- Whether a `_redirects` match is billed as a static request in every case (the pricing pages define static as "does not invoke Functions" without naming `_redirects`).
- Whether the roughly 200 legacy URLs reduce to few enough patterns for Single Redirects; that depends on the URL map in issue #1.
