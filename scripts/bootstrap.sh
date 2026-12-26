#!/usr/bin/env bash
# engineering-standards bootstrap v1.2.0
# Copied verbatim: do not edit.
#
# Prepare the development environment on Linux x64, including WSL2, with the pinned tools.
#
# Uses the uv in PATH if it is the version pinned in tools/uv/version. Otherwise it installs
# that version in .tools/uv, after checking its SHA-256. It never uses sudo nor changes PATH or
# any other global setting. Then it installs the pinned Python and the locked dependencies in
# .venv, and runs the lint, format and type checks.
#
# Usage: bash scripts/bootstrap.sh [--skip-checks]
set -euo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"

fail() {
  echo "bootstrap: $*" >&2
  exit 1
}

# Runs outside the repository: another version refuses to start in it.
has_pinned_version() {
  [[ "$(cd / && "$1" --version 2>/dev/null)" == "uv $version"* ]]
}

install_uv() {
  local asset=uv-x86_64-unknown-linux-gnu.tar.gz folder="$root/.tools/uv" expected actual
  expected="$(awk -v asset="$asset" '$2 == asset { print $1 }' "$root/tools/uv/SHA256SUMS")"
  [[ -n "$expected" ]] || fail "tools/uv/SHA256SUMS has no entry for $asset"
  echo "Installing uv $version in .tools/uv"
  mkdir -p "$folder"
  temporary="$(mktemp -d "$folder/download.XXXXXX")"
  trap 'rm -rf -- "$temporary"' EXIT
  curl --fail --location --silent --show-error --proto '=https' --proto-redir '=https' \
    --connect-timeout 15 --max-time 180 --output "$temporary/$asset" \
    "https://github.com/astral-sh/uv/releases/download/$version/$asset"
  actual="$(sha256sum "$temporary/$asset")"
  [[ "${actual%% *}" == "$expected" ]] || fail 'the SHA-256 of uv does not match tools/uv/SHA256SUMS'
  tar -xzf "$temporary/$asset" -C "$temporary" --strip-components=1
  mv -f -- "$temporary/uv" "$temporary/uvx" "$folder/"
  has_pinned_version "$local_uv" || fail 'unexpected uv version in .tools/uv'
}

checks=true
case "$#:${1-}" in
  0:) ;;
  1:--skip-checks) checks=false ;;
  *) fail 'usage: bash scripts/bootstrap.sh [--skip-checks]' ;;
esac
[[ "$(uname -s)/$(uname -m)" == Linux/x86_64 ]] || fail 'only Linux x64, including WSL2, is supported'
# A clone shared by Windows and WSL would replace the environment of the other system.
[[ ! -d "$root/.venv/Scripts" ]] || fail '.venv belongs to Windows; use a separate clone for Linux'

version="$(tr -d '[:space:]' <"$root/tools/uv/version")"
local_uv="$root/.tools/uv/uv"
if command -v uv >/dev/null && has_pinned_version "$(command -v uv)"; then
  uv="$(command -v uv)"
else
  if [[ ! -x "$local_uv" ]] || ! has_pinned_version "$local_uv"; then
    install_uv
  fi
  uv="$local_uv"
fi

cd "$root"
"$uv" python install --no-bin
"$uv" sync --locked
if [[ "$checks" == true ]]; then
  "$uv" run --locked ruff check .
  "$uv" run --locked ruff format --check .
  "$uv" run --locked mypy
fi

echo "Environment ready: uv $version, Python $(<.python-version)"
if [[ -f tools/system-commands.txt ]]; then
  while read -r name; do
    [[ -z "$name" ]] || command -v "$name" >/dev/null || echo "WARNING: $name is not in PATH" >&2
  done <tools/system-commands.txt
fi
if [[ "$uv" == "$local_uv" ]]; then
  echo 'VS Code terminals find this uv. In other terminals, run first:'
  # shellcheck disable=SC2016  # The user copies this line literally.
  echo '  export PATH="$PWD/.tools/uv:$PATH"'
fi
