#!/usr/bin/env bash
# Repository-local standalone CLI. An optional file allows offline installation.
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
version="$(cat "$root/tools/openspec/version")"
asset=openspec-linux-x64
if [[ "$(uname -s)" != Linux || "$(uname -m)" != x86_64 ]]; then
  echo 'Only Linux x64 (glibc), including WSL2, is supported by this pin.' >&2
  exit 1
fi
destination="$root/.tools/openspec/$version"
verify() {
  local actual expected
  actual="$(sha256sum "$1")"
  expected="$(cut -d ' ' -f 1 "$root/tools/openspec/SHA256SUMS")"
  [[ "${actual%% *}" == "$expected" ]] || {
    echo 'OpenSpec SHA-256 mismatch; refusing to execute.' >&2
    return 1
  }
}
mkdir -p "$destination"
if [[ $# -eq 0 && -f "$destination/openspec" ]]; then
  verify "$destination/openspec"
else
  temporary="$(mktemp "$destination/download.XXXXXX")"
  trap 'rm -f -- "$temporary"' EXIT
  if [[ $# -eq 1 ]]; then
    cp -- "$1" "$temporary"
  elif [[ $# -eq 0 ]]; then
    curl --fail --location --silent --show-error --proto '=https' --proto-redir '=https' \
      --connect-timeout 15 --max-time 180 \
      "https://github.com/Fission-AI/OpenSpec/releases/download/v$version/$asset" \
      --output "$temporary"
  else
    echo 'Usage: bash scripts/install-openspec.sh [local-binary]' >&2
    exit 1
  fi
  verify "$temporary"
  chmod 755 "$temporary"
  mv -- "$temporary" "$destination/openspec"
fi
actual_version="$(OPENSPEC_TELEMETRY=0 "$destination/openspec" --version </dev/null)"
[[ "$actual_version" == "$version" ]] || { echo 'OpenSpec version mismatch.' >&2; exit 1; }
echo "OpenSpec $version verified: $destination/openspec"
