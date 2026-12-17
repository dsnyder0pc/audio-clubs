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

pages=(index.html members/index.html sc/index.html members/app.css sc/app.css members/js/*.js sc/js/*.js common/*.js common/*.css privacy.html switch.js members/manifest.webmanifest sc/manifest.webmanifest
       site.css calendar/index.html join/index.html upcoming-events/index.html past-events/index.html
       2026-event-reviews/index.html 2026-newsletters/index.html steering-committee/index.html)
never=(assets/home-cinema-placeholder.webp)

# Each app page links its own CSS and JS with a hash of the file (D30 needs the page to change).
python3 tools/stamp.py --check || exit 1
grep -q "switch.js?v=$(sha256sum switch.js | cut -c1-10)\"" index.html || { echo "Stale switch.js stamp on the public site. Run: python3 tools/mock_site.py" >&2; exit 1; }

list=$(mktemp); trap 'rm -f "$list"' EXIT
for p in "${pages[@]}"; do [[ -f $p ]] && echo "$p"; done >>"$list"
[[ -d vendor ]] && find vendor -type f >>"$list"
[[ -f robots.txt ]] && echo robots.txt >>"$list"
# Every stamped CSS and JS file an app page loads must be on the list (a missed common/*.css once left both apps unstyled).
for page in members/index.html sc/index.html; do
  for f in $(grep -oE '(src|href)="[^"]+\.(js|css)\?v=' "$page" | sed -E 's/^(src|href)="//; s/\?v=$//'); do
    if [[ $f == /* ]]; then f=${f#/}; else f=$(realpath -m --relative-to=. "$(dirname "$page")/$f"); fi
    grep -qxF "$f" "$list" || { echo "$page loads $f, which deploy.sh doesn't send. Add it to pages." >&2; exit 1; }
  done
done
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
