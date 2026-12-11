# Hugo 0.147.2 to 0.172.1: what breaks or warns in this site

Research for issue #6. Date of research: 2026-12-11.

- From: Hugo 0.147.2 (the `generator` meta tag on the live home page).
- To: Hugo v0.172.1, published 2026-12-11, the latest release ([releases API](https://api.github.com/repos/gohugoio/hugo/releases/latest)).
- Repo state examined: commit `09eae00`. Line numbers below refer to that commit.

**Nothing here was build-tested.** Hugo is not installed in the research environment. Every finding comes from reading the release notes for all 25 minor versions (v0.148.0 to v0.172.1), the Hugo source at tags `v0.147.2` and `v0.172.1`, the Hugo docs, and the two upstream theme repos. Items marked *inferred* are conclusions from source code that a real build should confirm.

## Summary

| # | Item | Where in this repo | Changed in | At v0.172.1 | Replacement |
|---|------|--------------------|-----------|-------------|-------------|
| 1 | `.Site.Author` | `themes/maverick-modified/layouts/partials/head.html:36` (evaluated on every regular page); `themes/maverick-modified/layouts/index.xml:14` (present but not evaluated) | Removed in v0.156.0 | **Error** (method no longer exists) | `.Site.Params.author` |
| 2 | LibSass / extended edition | `head.html:19-20` (`toCSS` with no `transpiler` option); pinned `hugo-admonitions` render hook line 20 | LibSass deprecated v0.153.0, removed v0.170.0 together with the extended edition | **Error unless Dart Sass is on `PATH`** | Install Dart Sass, or stop transpiling Sass |
| 3 | `.Site.LanguageCode` | `head.html:47` | Deprecated v0.158.0 | **Warning**; becomes an error at v0.173.0 | `.Site.Language.Locale` |
| 4 | `languageCode` config key | `hugo.toml:2` | Deprecated v0.158.0 | **Warning**; becomes an error at v0.173.0 | `locale` |
| 5 | `toCSS` function name | `head.html:19-20` | `resources.ToCSS` removed v0.156.0; the bare `toCSS` alias was kept | No error, no warning (alias of `css.Sass`) | `css.Sass` |
| 6 | `template "_internal/..."` | `head.html:8-10` | Concept removed in v0.146.0 (before this upgrade window) | No error, no warning (compatibility alias) | `partial "opengraph.html" .` etc. |
| 7 | `layouts/_default/`, `layouts/partials/`, `layouts/shortcodes/`, `layouts/index.*` | whole theme | Restructured in v0.146.0 (before this window) | No error, no warning (legacy mapping) | `layouts/` root, `_partials/`, `_shortcodes/`, `home.*` |
| 8 | Custom RSS and JSON output formats | `hugo.toml:74-84`, `layouts/index.xml`, `layouts/index.json` | No breaking change found | No error, no warning | n/a |
| 9 | `ignoreErrors` under the wrong table | `hugo.toml:86` | getJSON removed v0.156.0 | Silently ignored, as it already is on 0.147.2 | Delete the line |
| 10 | `hugo-admonitions` pinned at `51a7888` | `.gitmodules`, submodule | see item 2 | Needs Dart Sass at the pin; upstream `main` does not | Upstream v0.13.0 |

Items 1 and 2 stop the build. Items 3 and 4 warn now and stop the build one minor release from now. Everything else keeps working.

## How Hugo's deprecation levels work

Hugo logs a deprecation at INFO for 3 minor releases, at WARN for the next 12, and at ERROR (failing the build) from 15 minor releases after the deprecation. The code is removed six or more minor releases after that.

- Docs: <https://gohugo.io/troubleshooting/deprecation/>
- Code: `deprecationLogLevelFromVersion` in [`common/hugo/hugo.go` at v0.172.1](https://github.com/gohugoio/hugo/blob/v0.172.1/common/hugo/hugo.go) (`minorDiff >= 15` is ERROR, `>= 3` is WARN). The same thresholds are in v0.147.2.

## Findings in detail

### 1. `.Site.Author` was removed in v0.156.0 (build error)

v0.156.0 removed everything deprecated at or before v0.136.0. The release notes list, under "Removed", `.Site.Author (use .Site.Params.Author)`.

- Source: [v0.156.0 release notes](https://github.com/gohugoio/hugo/releases/tag/v0.156.0), commit [af5051e7](https://github.com/gohugoio/hugo/commit/af5051e759f5de8b7c0520b7f2f7dbbedb798551).
- Verified in source: `Author()` exists on the `Site` interface in [`resources/page/site.go` at v0.147.2](https://github.com/gohugoio/hugo/blob/v0.147.2/resources/page/site.go) and is absent from the [same file at v0.172.1](https://github.com/gohugoio/hugo/blob/v0.172.1/resources/page/site.go).

Why the site builds cleanly today: in v0.147.2, `Site.Author()` only logged its deprecation when the `author` config key was set ([`hugolib/site.go` at v0.147.2](https://github.com/gohugoio/hugo/blob/v0.147.2/hugolib/site.go), line 534). This site sets `params.author` (`hugo.toml:12`), not root `author`, so the method returned an empty map with no log output.

Where it hits:

- `themes/maverick-modified/layouts/partials/head.html:36`: `{{ $author := or (.Params.author) (.Site.Author.name) }}`. This line is inside `{{ else if .IsPage }}`. None of the three posts under `content/posts/` set `author` in front matter, so `or` goes on to evaluate `.Site.Author.name` on every regular page. *Inferred:* the build fails with a template execution error on each post.
- `themes/maverick-modified/layouts/index.xml:14`: `{{ $author := or (.Site.Params.author) (.Site.Author.name) }}`. Hugo's `or` "evaluates the arguments from left to right, and returns when the result is determined" ([docs](https://gohugo.io/functions/go-template/or/)). `params.author` is set, so `.Site.Author` is not evaluated here. *Inferred:* this line does not fail while `params.author` stays set.

Documented replacement: `.Site.Params.author`.

### 2. LibSass and the extended edition are gone (build error without Dart Sass)

Timeline:

- v0.147.2: `css.Sass` (alias `toCSS`) defaults to the LibSass transpiler, which only the extended edition contains.
- v0.153.0: LibSass deprecated in favor of Dart Sass ([release notes](https://github.com/gohugoio/hugo/releases/tag/v0.153.0), commit 9937a5dc).
- v0.170.0: "the extended edition of Hugo is gone". Dart Sass is "the default and the only transpiler, so you need to install it if you use Sass". Setting `transpiler` to `libsass` returns an error. `hugo_extended_*` archives are no longer published, apart from aliases of the standard build for the most-downloaded names ([release notes](https://github.com/gohugoio/hugo/releases/tag/v0.170.0), commits c2f9cb82 and 0b66ebd4).
- v0.171.0: `hugo.IsExtended` is deprecated and always returns `true` ([release notes](https://github.com/gohugoio/hugo/releases/tag/v0.171.0)).

Docs: <https://gohugo.io/functions/css/sass/> ("The only supported value is dartsass. Default is dartsass.") and the Dart Sass installation section on the same page. Dart Sass 1.63.0 or later is required ([`dartsass/client.go` at v0.172.1](https://github.com/gohugoio/hugo/blob/v0.172.1/resources/resource_transformers/tocss/dartsass/client.go)).

Where it hits:

- `themes/maverick-modified/layouts/partials/head.html:19`: `resources.Get "scss/styles.scss" | toCSS (dict "outputStyle" "compressed") | minify`
- `themes/maverick-modified/layouts/partials/head.html:20`: the same call for `scss/_extra.scss`
- The pinned `hugo-admonitions` render hook (see item 10).

None of these calls pass a `transpiler` option, so they move from LibSass to Dart Sass automatically. `outputStyle "compressed"` is valid for Dart Sass.

Without a Dart Sass binary on `PATH`, `css.Sass` routes to a "not found" transformer ([`client.go`](https://github.com/gohugoio/hugo/blob/v0.172.1/resources/resource_transformers/tocss/dartsass/client.go), `ToCSS`). The repo commits a `resources/_gen/` cache, but it was written by the LibSass transformer under the key name `tocss`; the Dart Sass transformer uses `tocss-dart`. *Inferred:* the committed cache does not satisfy the new lookups, so the build fails without Dart Sass.

Facts about the Sass in this repo:

- `themes/maverick-modified/assets/scss/styles.scss` (295 lines): a search found no `@import`, `@use`, `@extend`, `@mixin`, `@include`, `$variables`, `&` selectors, or color functions. It uses `//` line comments, which are Sass syntax and not valid CSS.
- `themes/maverick-modified/assets/scss/_extra.scss` is an empty file (0 bytes).

**Is Hugo extended still required?** No. There is no extended edition from v0.170.0 onward. What the SCSS needs instead is a Dart Sass binary on `PATH` in every environment that builds the site.

### 3. `.Site.LanguageCode` deprecated in v0.158.0 (warning now, error at v0.173.0)

- Source: [v0.158.0 release notes](https://github.com/gohugoio/hugo/releases/tag/v0.158.0): "`.Site.LanguageCode` → Use `.Site.Language.Locale` instead." Background: <https://discourse.gohugo.io/t/deprecations-in-v0-158-0/56869>.
- Code: [`hugolib/site.go` at v0.172.1](https://github.com/gohugoio/hugo/blob/v0.172.1/hugolib/site.go), line 677, deprecates with version `v0.158.0`.
- Level: 172 minus 158 is 14, so WARN at v0.172.x. At v0.173.0 the difference is 15 and it becomes an ERROR. The v0.172.1 changelog already contains "Adjust tests for v0.158.0 language deprecations now erroring" (commit 59e45183).

Where it hits: `themes/maverick-modified/layouts/partials/head.html:47`, `"inLanguage": {{ .Site.LanguageCode | default "en-us" }}`, evaluated on every regular page.

### 4. `languageCode` config key deprecated in v0.158.0 (warning now, error at v0.173.0)

- Source: same v0.158.0 notes: "`languageCode` → Use `locale` instead."
- Code: [`config/allconfig/allconfig.go` at v0.172.1](https://github.com/gohugoio/hugo/blob/v0.172.1/config/allconfig/allconfig.go), line 422. The old value is still copied into `locale`.
- Level: same as item 3.

Where it hits: `hugo.toml:2`, `languageCode = 'en-us'`.

### 5. `toCSS` still works as a name

v0.156.0 removed `resources.ToCSS` ("use css.Sass"). The bare `toCSS` used by this theme is a different registration: it is an alias of `css.Sass`, and that alias is still registered at v0.172.1 ([`tpl/css/css.go`](https://github.com/gohugoio/hugo/blob/v0.172.1/tpl/css/css.go), `ns.AddMethodMapping(ctx.Sass, []string{"toCSS"}, ...)`). No deprecation call is attached to it.

So `head.html:19-20` does not fail because of the function name. It fails or passes on item 2 alone. Documented current name: `css.Sass` (<https://gohugo.io/functions/css/sass/>).

### 6. `template "_internal/..."` still resolves

The new template system (v0.146.0, already in effect on 0.147.2) "removed the concept of `_internal` Hugo templates"; the documented replacement is `{{ partial "opengraph.html" . }}` ([New template system](https://github.com/gohugoio/hugo/blob/v0.172.1/docs/content/en/templates/new-templatesystem-overview.md), [Embedded partial templates](https://gohugo.io/templates/embedded/)).

At v0.172.1 the embedded partials are still registered under their old `_internal/` names "for a while" ([`tpl/tplimpl/templates.go`](https://github.com/gohugoio/hugo/blob/v0.172.1/tpl/tplimpl/templates.go), lines 92-103). No deprecation is logged, and no release note from v0.148 to v0.172.1 removes the alias.

Where it applies: `head.html:8` (`opengraph.html`), `head.html:9` (`schema.html`), `head.html:10` (`google_analytics.html`). All three embedded partials still exist at v0.172.1. Their only functional change since v0.147.2 is that `opengraph.html` now reads `site.Language.Locale` in place of `site.Language.LanguageCode`.

### 7. Legacy layout paths still map

The documented new structure moves `layouts/_default/*` to `layouts/`, renames `partials` to `_partials` and `shortcodes` to `_shortcodes`, and renames `index.html` to `home.html` ([New template system](https://github.com/gohugoio/hugo/blob/v0.172.1/docs/content/en/templates/new-templatesystem-overview.md)).

At v0.172.1 the legacy mapping is still in place and logs nothing ([`tpl/tplimpl/templatestore.go`](https://github.com/gohugoio/hugo/blob/v0.172.1/tpl/tplimpl/templatestore.go): `fromLegacyPath` strips `/_default` and prefixes `/shortcodes` and `/partials` with an underscore; a template named `index` is treated as kind `home`; [`legacy.go`](https://github.com/gohugoio/hugo/blob/v0.172.1/tpl/tplimpl/legacy.go) holds the taxonomy and section mappings). No release note in the window removes it.

Applies to: `layouts/_default/single.html`, `layouts/_default/list.html`, `layouts/_default/_markup/render-link.html`, `layouts/_default/_markup/render-image.html`, `layouts/partials/*`, `layouts/shortcodes/*`, `layouts/index.html`, `layouts/index.xml`, `layouts/index.json`.

Related change that does not affect this theme: v0.171.0 made the embedded link and image render hooks default to `fallback` for all projects. The theme ships its own `render-link.html` and `render-image.html`, which take precedence.

### 8. Custom RSS and JSON output formats

`hugo.toml:74-84` overrides the built-in `RSS` and `JSON` formats (`baseName = "atom"` and `"feed"`), and the home page renders them with `layouts/index.xml` and `layouts/index.json`.

- `mediatype = "application/rss"` is not a registered media type, but the lookup falls back to main type plus subtype and resolves to `application/rss+xml` ([`media/mediaType.go`](https://github.com/gohugoio/hugo/blob/v0.172.1/media/mediaType.go), `GetByType`). The decoder is unchanged between v0.147.2 and v0.172.1 apart from an import rename.
- v0.148.0 changed publication paths only when `uglyURLs` is true or an output format sets `path` ([details](https://discourse.gohugo.io/t/breaking-changes-in-v0-148-0/55257)). Neither applies here.
- v0.171.0: templates without an output format in the file name are now used for every output format sharing the suffix, and sitemap, sitemap index and `robots.txt` templates must be selected by output format ([release notes](https://github.com/gohugoio/hugo/releases/tag/v0.171.0), commit [4918c1cf](https://github.com/gohugoio/hugo/commit/4918c1cf7f584a1515c2f53efab99c13fdd32f8e)). `index.xml` is a home-kind template and RSS is the only XML format configured for home, so no change is expected. *Inferred, not build-tested.*
- v0.169.0: `plainify` and `emojify` return a plain `string` unless the input is `template.HTML`. `index.json:22` pipes `.Content` (which is `template.HTML`) through `plainify`, so the result type is unchanged.

No error or warning found for this area.

### 9. `ignoreErrors` at `hugo.toml:86`

The line `ignoreErrors = ["error-remote-getjson"]` comes after the `[outputFormats.JSON]` header, so TOML makes it a key of that output format, not a root setting. The output format decoder does not reject unknown keys, in v0.147.2 or v0.172.1, so the line is silently ignored today and stays that way.

Two further facts: at root level `ignoreErrors` is only a legacy alias for `ignoreLogs` ([`config/allconfig/load.go`](https://github.com/gohugoio/hugo/blob/v0.172.1/config/allconfig/load.go)), and the `error-remote-getjson` ID no longer exists because `getJSON` was removed in v0.156.0. Nothing in the theme calls `getJSON`.

### 10. `hugo-admonitions`

Pinned commit: `51a788804929cc75f687c969780c1bda24a14a44` (2025-12-09). Repo: <https://github.com/KKKZOZ/hugo-admonitions>.

At the pin:

- Minimum Hugo is 0.140.0, declared in `hugo.toml` (`[module.hugoVersion] min = '0.140.0'`, `extended = true`) and enforced in the render hook with `errorf`. v0.170.0 made `hugoVersion.extended` a deprecated no-op.
- [`layouts/_default/_markup/render-blockquote-alert.html`](https://github.com/KKKZOZ/hugo-admonitions/blob/51a788804929cc75f687c969780c1bda24a14a44/layouts/_default/_markup/render-blockquote-alert.html) line 20 runs `toCSS` on `sass/vendors/_admonitions.scss` with no `transpiler` option. On v0.170.0 and later that means Dart Sass (item 2).
- The pinned SCSS uses `@import "admonitions-user-settings"` and `map-get`. The Dart Sass project has deprecated both, and Hugo logs Dart Sass deprecations as warnings. Whether they warn or fail depends on the installed Dart Sass version. Not tested.

Since the pin (15 commits, latest release v0.13.0 on 2026-11-27, `main` at `6291c85`; [compare](https://github.com/KKKZOZ/hugo-admonitions/compare/51a788804929cc75f687c969780c1bda24a14a44...main)):

- `0a36b10` (2026-07-30) "pre-compiled CSS fallback + modernise Sass": Sass moved to `@use` module syntax; pre-compiled CSS added under `assets/css/vendors/`.
- `1c0bea6` (2026-08-08) "compatibility with standard hugo": the hook now loads the pre-compiled CSS by default. Sass is compiled only when `params.hugoAdmonitions.enableSass` is true, and then with `"transpiler" "dartsass"`. `hugo.toml` now says `extended = false`.
- `8789b1f` (2026-11-27): custom types, Obsidian aliases, and `params.hugoAdmonitions.darkMode` (`selector` or `auto`).
- `e60c046` headless mode; `bbae915` handles a blockquote before an admonition; three new translations.
- Minimum Hugo is still 0.140.0. Upstream CI builds against Hugo 0.140.0 and `latest`.

The site uses `> [!NOTE]` and `> [!WARNING]` alerts in two posts, so the render hook runs.

## Upstream `canhtran/maverick` since `2ea4b5c`

Submodule pin: `2ea4b5c76753644766748357813a993c3fa44123` (2025-12-08). Upstream `main`: `a8af38c` (2026-10-15). Five commits, two of them substantive ([compare](https://github.com/canhtran/maverick/compare/2ea4b5c76753644766748357813a993c3fa44123...main)).

- `c411768` (2026-09-20) "fix Site.Author.name": `head.html` now uses `or .Params.author .Site.Params.author`; `index.xml` uses `.Site.Params.author` and puts it in the copyright line. This is the fix for item 1.
- `3f73ab5` (2026-10-15) "update-theme-with-new-design": rewrites `assets/scss/styles.scss`, changes markup in `index.html`, `_default/list.html`, `_default/single.html`, `404.html`, `partials/header.html` and `partials/footer.html`. The footer now links to RSS through `.Site.Home.OutputFormats.Get "RSS"`.

Not fixed on upstream `main`:

- `{{ template "_internal/..." }}` at `head.html:8-10` (item 6)
- `toCSS` with no transpiler option at `head.html:19` (item 2 still applies)
- `.Site.LanguageCode` at `head.html:46` (item 3)
- the legacy `layouts/_default/`, `partials/`, `shortcodes/` and `index.*` layout (item 7)
- `exampleSite/config.toml` still has `languageCode` and the trailing `ignoreErrors` line

`themes/maverick-modified` is not identical to upstream at `2ea4b5c`. For example, upstream's `header.html` at that commit already has a hamburger menu that the local copy lacks, and the local `head.html` adds the `_extra.scss` call and a different favicon link.

## Other changes in the window, checked and found not to apply

| Version | Change | Why it does not apply |
|---------|--------|-----------------------|
| v0.149.1 | CSS minification targets CSS3 | May change minified bytes only |
| v0.152.0 | New YAML library; unquoted `yes`/`no`/`on`/`off` are strings | Front matter uses `true`/`false`; config is TOML |
| v0.155.0 | Alias paths with a leading slash are site-relative | Single-language site |
| v0.156.0 | `.Site.Data`, `.Site.Languages`, `.Site.AllPages`, `.Site.Sites` deprecated; `paginate`, `getJSON`, `.Site.Social`, `.Site.LastChange` removed | None are used |
| v0.161.0 | Stricter `security.http.urls`; Node permission flags | No remote resources or Node tools |
| v0.162.0 | `text/html` content files denied by default | Content is Markdown only |
| v0.163.0 | `.Page.IsNode` and global imaging settings deprecated | Not used |
| v0.164.0 | `resources.PostProcess` deprecated | Not used |
| v0.167.0 | Sass imports confined to allowed read paths; `eq` numeric comparison change; default `baseURL` | Imports stay inside `assets/`; `baseURL` is set |
| v0.169.0 | Reserved front matter lookups via `.Params` (`.Params.title`, `.Params.description`, ...) deprecated | Theme uses `.Params.author`, `.Params.lead`, `.Params.images`, `.Params.tags` only; none are on the reserved list |
| v0.170.0 | CLI flags override `HUGO_*` environment variables; `time.Time` keeps its zone | No behavior relied on |
| v0.172.0 | `disableDefaultLanguageRedirect` deprecated | Not set |

## Not verified

- No build was run on any Hugo version. Error and warning levels come from release notes and source code.
- The exact error text for item 1 and the cache-miss conclusion in item 2.
- That `toCSS` on the empty `_extra.scss` followed by `minify` behaves the same under Dart Sass as under LibSass.
- Whether the pinned admonitions SCSS compiles cleanly under a current Dart Sass release.
- Rendered output differences (minified CSS bytes, HTML escaping inside the JSON-LD block after the Go 1.25 to 1.27 template fixes).
- How the live site is built and deployed. The repo has no CI workflow, so which machine needs Dart Sass is unknown.

## Sources

- Hugo release notes, v0.148.0 to v0.172.1: <https://github.com/gohugoio/hugo/releases>
- Hugo source at tags [`v0.147.2`](https://github.com/gohugoio/hugo/tree/v0.147.2) and [`v0.172.1`](https://github.com/gohugoio/hugo/tree/v0.172.1)
- Deprecation policy: <https://gohugo.io/troubleshooting/deprecation/>
- New template system: <https://github.com/gohugoio/hugo/blob/v0.172.1/docs/content/en/templates/new-templatesystem-overview.md> (the gohugo.io URL for this page now redirects to <https://gohugo.io/templates/lookup-order/>)
- Embedded partials: <https://gohugo.io/templates/embedded/>
- `css.Sass`: <https://gohugo.io/functions/css/sass/>
- `hugo.IsExtended`: <https://gohugo.io/functions/hugo/isextended/>
- v0.148.0 breaking changes: <https://discourse.gohugo.io/t/breaking-changes-in-v0-148-0/55257>
- v0.156.0 deprecations: <https://discourse.gohugo.io/t/deprecations-in-v0-156-0/56732>
- v0.158.0 deprecations: <https://discourse.gohugo.io/t/deprecations-in-v0-158-0/56869>
- hugo-admonitions: <https://github.com/KKKZOZ/hugo-admonitions>
- maverick: <https://github.com/canhtran/maverick>
