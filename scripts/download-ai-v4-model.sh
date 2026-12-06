#!/usr/bin/env bash
set -euo pipefail

if [[ ${1:-} == --help || ${1:-} == -h || $# -gt 1 ]]; then
  printf 'Usage: %s [destination-directory]\n' "$0"
  if (( $# > 1 )); then exit 2; fi
  exit 0
fi

repo=vuong-quoc-trung/idps-web-aws
release=v1.0.2
stem=websentinel-ai-v4-hgb-uri100-utf8
model=$stem.onnx
manifest=$stem.manifest.json
checksums=$stem.sha256
assets=("$model" "$manifest" "$checksums")
model_sha=2e06675a2faf11094cd7fce370ef19d40b46781fd5394be9b602d93a826ebd17
manifest_sha=039f9b074b7278e86d2e7ed29c19a1c6cc11d227e19c700a2301e7d40857a511

destination=${1:-${XDG_DATA_HOME:-"$HOME/.local/share"}/websentinel/models/v4-hgb-uri100-utf8}
mkdir -p -- "$destination"
destination=$(cd -- "$destination" && pwd -P)
stage=$(mktemp -d -- "$destination/.ai-v4-download.XXXXXXXX")
trap 'rm -r -- "$stage"' EXIT

if command -v gh >/dev/null && gh release download "$release" --repo "$repo" --dir "$stage" \
    --pattern "$model" --pattern "$manifest" --pattern "$checksums"; then
  printf 'Downloaded from %s with gh.\n' "$release"
else
  base="https://github.com/$repo/releases/download/$release"
  for asset in "${assets[@]}"; do
    curl -fL --retry 2 --silent --show-error --output "$stage/$asset" "$base/$asset"
  done
  printf 'Downloaded from %s with curl.\n' "$release"
fi

# Require exactly the two pinned filenames and digests before invoking sha256sum.
if ! printf '%s  %s\n' "$model_sha" "$model" "$manifest_sha" "$manifest" | cmp -s -- - "$stage/$checksums"; then
  printf 'Release checksums differ from the pinned v1.0.2 checksums. Existing files were kept.\n' >&2
  exit 1
fi
(cd -- "$stage" && sha256sum -c --strict -- "$checksums")

for asset in "${assets[@]}"; do
  mv -fT -- "$stage/$asset" "$destination/$asset"
done
printf 'Verified AI V4 model: %s/%s\n' "$destination" "$model"
