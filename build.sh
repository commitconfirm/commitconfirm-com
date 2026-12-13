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
HUGO_VERSION=0.172.1

# The standard edition: the site has no Sass, so nothing else is installed.
# Linux releases are .tar.gz archives; the macOS release is a .pkg installer,
# which is unpacked here and never installed.
HUGO_SHA256_LINUX_AMD64=13d36715c8ec7a9996fa7a7e37cc16e21d7199f044aabb4a8a3cc139d860f37f
HUGO_SHA256_LINUX_ARM64=ac7b3ee7428ac10ad8361d1b4799885808c407e0090fb315fd01023bfe20ad29
HUGO_SHA256_DARWIN_UNIVERSAL=58ff71b740d8ae13c20c20e7626268c3d8c5bcd90fa6bd77efbdef7df2e31e1c

# Dates are rendered in the build time zone; fix it so every build agrees.
export TZ=UTC

cd "$(dirname "${BASH_SOURCE[0]}")"

tools_dir="${PWD}/.build-tools"
hugo_dir="${tools_dir}/hugo-${HUGO_VERSION}"
hugo_bin="${hugo_dir}/hugo"

sha256_of() {
  if command -v sha256sum > /dev/null 2>&1; then
    sha256sum "$1" | cut -d ' ' -f 1
  else
    shasum -a 256 "$1" | cut -d ' ' -f 1
  fi
}

install_hugo() {
  local platform extension expected
  case "$(uname -s)-$(uname -m)" in
    Linux-x86_64)
      platform=linux-amd64
      extension=tar.gz
      expected="${HUGO_SHA256_LINUX_AMD64}"
      ;;
    Linux-aarch64 | Linux-arm64)
      platform=linux-arm64
      extension=tar.gz
      expected="${HUGO_SHA256_LINUX_ARM64}"
      ;;
    Darwin-*)
      platform=darwin-universal
      extension=pkg
      expected="${HUGO_SHA256_DARWIN_UNIVERSAL}"
      ;;
    *)
      echo "build.sh: unsupported platform $(uname -s)-$(uname -m)" >&2
      exit 1
      ;;
  esac

  local archive="hugo_${HUGO_VERSION}_${platform}.${extension}"
  local url="https://github.com/gohugoio/hugo/releases/download/v${HUGO_VERSION}/${archive}"
  local download_dir
  download_dir="$(mktemp -d)"

  echo "Installing Hugo ${HUGO_VERSION} (${platform})..."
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
  if [[ "${extension}" == pkg ]]; then
    # Unpack the installer's payload without installing anything.
    pkgutil --expand-full "${download_dir}/${archive}" "${download_dir}/pkg"
    cp "${download_dir}/pkg/Payload/hugo" "${hugo_bin}"
    chmod +x "${hugo_bin}"
  else
    tar -C "${hugo_dir}" -xzf "${download_dir}/${archive}" hugo
  fi
  rm -rf "${download_dir}"
}

if [[ ! -x "${hugo_bin}" ]]; then
  install_hugo
fi

echo "Hugo: $("${hugo_bin}" version)"

# The admonitions module is a git submodule. Skipped when building from a source archive.
if [[ -f .gitmodules ]] && git rev-parse --git-dir > /dev/null 2>&1; then
  echo "Fetching git submodules..."
  git submodule update --init --recursive
fi

# Start from an empty public/ so files from an earlier build are never served.
echo "Building into public/..."
rm -rf public
"${hugo_bin}" "$@"
