#!/usr/bin/env bash
#
# Builds the site into public/ with a pinned Hugo.
#
# This is the only definition of the build. Cloudflare Workers Builds, the
# GitHub Actions checks and local builds all run it. See docs/hosting.md.
#
# Extra arguments are passed to Hugo, for example: ./build.sh --panicOnWarning

set -euo pipefail

# The pinned Hugo version. Changing it means changing the three checksums
# below, taken from hugo_<version>_checksums.txt on the Hugo release page.
HUGO_VERSION=0.147.2

# The theme compiles SCSS with LibSass (toCSS), which only the extended
# edition includes. Dart Sass is not needed at this version.
HUGO_EDITION=extended

HUGO_SHA256_LINUX_AMD64=7421af4652884079cde6ddf3c4b9484f24799780789a84d41a673b477cfb8c8a
HUGO_SHA256_LINUX_ARM64=1f788c5dd4260bb3ecebd3da5d3e6a0680bb5e888fe558ce4a4f5e137e6977a0
HUGO_SHA256_DARWIN_UNIVERSAL=3e57ab44b6cf090f14758521244ee0f7c60ae96a617072267b1a3fc12b2def91

# Dates are rendered in the build time zone; fix it so every build agrees.
export TZ=UTC

cd "$(dirname "${BASH_SOURCE[0]}")"

tools_dir="${PWD}/.build-tools"
hugo_dir="${tools_dir}/hugo-${HUGO_EDITION}-${HUGO_VERSION}"
hugo_bin="${hugo_dir}/hugo"

sha256_of() {
  if command -v sha256sum > /dev/null 2>&1; then
    sha256sum "$1" | cut -d ' ' -f 1
  else
    shasum -a 256 "$1" | cut -d ' ' -f 1
  fi
}

install_hugo() {
  local platform expected
  case "$(uname -s)-$(uname -m)" in
    Linux-x86_64)
      platform=linux-amd64
      expected="${HUGO_SHA256_LINUX_AMD64}"
      ;;
    Linux-aarch64 | Linux-arm64)
      platform=linux-arm64
      expected="${HUGO_SHA256_LINUX_ARM64}"
      ;;
    Darwin-*)
      platform=darwin-universal
      expected="${HUGO_SHA256_DARWIN_UNIVERSAL}"
      ;;
    *)
      echo "build.sh: unsupported platform $(uname -s)-$(uname -m)" >&2
      exit 1
      ;;
  esac

  local archive="hugo_${HUGO_EDITION}_${HUGO_VERSION}_${platform}.tar.gz"
  local url="https://github.com/gohugoio/hugo/releases/download/v${HUGO_VERSION}/${archive}"
  local download_dir
  download_dir="$(mktemp -d)"

  echo "Installing Hugo ${HUGO_EDITION} ${HUGO_VERSION} (${platform})..."
  curl -sSfL --retry 3 -o "${download_dir}/${archive}" "${url}"

  local actual
  actual="$(sha256_of "${download_dir}/${archive}")"
  if [[ "${actual}" != "${expected}" ]]; then
    echo "build.sh: checksum mismatch for ${archive}" >&2
    echo "  expected ${expected}" >&2
    echo "  actual   ${actual}" >&2
    rm -rf "${download_dir}"
    exit 1
  fi

  mkdir -p "${hugo_dir}"
  tar -C "${hugo_dir}" -xzf "${download_dir}/${archive}" hugo
  rm -rf "${download_dir}"
}

if [[ ! -x "${hugo_bin}" ]]; then
  install_hugo
fi

echo "Hugo: $("${hugo_bin}" version)"

# The themes are git submodules. Skipped when building from a source archive.
if [[ -f .gitmodules ]] && git rev-parse --git-dir > /dev/null 2>&1; then
  echo "Fetching git submodules..."
  git submodule update --init --recursive
fi

# Start from an empty public/ so files from an earlier build are never served.
echo "Building into public/..."
rm -rf public
"${hugo_bin}" "$@"
