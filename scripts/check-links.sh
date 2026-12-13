#!/usr/bin/env bash
#
# Checks every internal link in the built site (public/) with lychee, offline.
#
# Internal means: relative links, root-relative links, and absolute links to
# the site's own address, which are mapped back onto public/. Links to other
# sites are not checked. Run ./build.sh first. Needs lychee on PATH, or its
# path in LYCHEE.

set -euo pipefail

SITE_URL=https://commitconfirm.com

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [[ ! -f public/index.html ]]; then
  echo "check-links.sh: public/index.html not found; run ./build.sh first" >&2
  exit 1
fi

public_dir="${PWD}/public"

# file:// URLs need the path percent-encoded where it contains spaces.
public_url="file://${public_dir// /%20}"

# Escape the dots so the site address is matched literally.
site_pattern="^${SITE_URL//./\\.}(/.*)?\$"

"${LYCHEE:-lychee}" \
  --offline \
  --no-progress \
  --include-fragments \
  --root-dir "${public_dir}" \
  --index-files index.html \
  --remap "${site_pattern} ${public_url}\$1" \
  "${public_dir}"
