#!/usr/bin/env bash
# Copy the static pages (the public-site mock-up at /, the Members app at /members/,
# the SC app at /sc/) to a web server. The mock-up's pages come from tools/mock_site.py.
#
#   DEPLOY_TARGET=myhost:/path/to/webroot ./deploy.sh          # copy
#   DEPLOY_TARGET=myhost:/path/to/webroot ./deploy.sh --dry-run # show what would change
#
# The target lives outside this public repo (see CLAUDE.md, Repository rules).
# Only the assets the pages actually reference are sent, and the film-frame
# placeholder is never sent, even if a page references it by mistake.
set -euo pipefail
: "${DEPLOY_TARGET:?Set DEPLOY_TARGET=host:/path/to/webroot}"
cd "$(dirname "$0")"

pages=(index.html members/index.html sc/index.html privacy.html switch.js members/manifest.webmanifest sc/manifest.webmanifest
       site.css calendar/index.html join/index.html upcoming-events/index.html past-events/index.html
       2026-event-reviews/index.html 2026-newsletters/index.html steering-committee/index.html)
never=(assets/home-cinema-placeholder.webp)

list=$(mktemp); trap 'rm -f "$list"' EXIT
for p in "${pages[@]}"; do [[ -f $p ]] && echo "$p"; done >>"$list"
[[ -d vendor ]] && find vendor -type f >>"$list"
[[ -f robots.txt ]] && echo robots.txt >>"$list"
grep -ohE "assets/[^\"' )]+" "${pages[@]}" 2>/dev/null | sort -u >>"$list" || true

for n in "${never[@]}"; do
  if grep -qxF "$n" "$list"; then
    echo "Refusing: a page references $n, which must never be published." >&2
    exit 1
  fi
done
while read -r f; do
  [[ -f $f ]] || { echo "Missing file: $f" >&2; exit 1; }
done <"$list"

rsync -av --checksum --files-from="$list" "$@" ./ "$DEPLOY_TARGET/"
