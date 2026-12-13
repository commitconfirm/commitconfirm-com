# 1. Serve the site from Workers static assets, not Pages

Date: 2026-12-11

## Status

Accepted.

## Context

commitconfirm.com was served by a Cloudflare Pages project whose build command and Hugo version existed only in the dashboard. Cloudflare still supports Pages but puts its feature work into Workers, and both the Pages documentation and Hugo's hosting guide now send new sites to Workers. The plan the move belongs to already rewrites the build and the response headers.

## Decision

The site is served by a Cloudflare Worker with static assets only.

- Cloudflare Workers Builds builds and deploys on push to `main`, and builds a preview for every other branch.
- A tracked `build.sh` pins Hugo and is the only definition of the build.
- GitHub Actions runs checks and never deploys, so no Cloudflare credential is stored in GitHub.
- `www` redirects to the apex. The Worker's production `workers.dev` address is off.

## Consequences

- Build and serving configuration is in the repository and reviewed like any other change.
- The platform hostname can be switched off, which Pages does not allow.
- The 404 page, trailing-slash handling and response headers have to be configured explicitly; Pages supplied them by default.
- Previews cannot be limited to pull requests or to branch patterns. Every non-`main` branch gets a public, `noindex` preview.
- The move needs a DNS cutover with a possible brief interruption, and rollback is manual.

Details of the resulting setup are in [`docs/hosting.md`](../hosting.md).
