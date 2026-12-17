#!/usr/bin/env bash
# Copy the static pages (the Members app at /members/, the SC app at /sc/, and the public site's
# site.css, switch.js and pictures) to a web server. The public site's pages themselves are built on
# the server from the club's records (server/club/website.py, DESIGN.md D39): run server/deploy.sh
# after this when site.css or switch.js change, so the pages link to the new copies.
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

pages=(members/index.html sc/index.html members/app.css sc/app.css members/js/*.js sc/js/*.js common/*.js common/*.css privacy.html switch.js members/manifest.webmanifest sc/manifest.webmanifest
       site.css)
# The server builds the public pages from this file, so the pictures it names are sent too.
builder=server/club/website.py
never=(assets/home-cinema-placeholder.webp)

# Each app page links its own CSS and JS with a hash of the file (D30 needs the page to change).
python3 tools/stamp.py --check || exit 1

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
grep -ohE "assets/[^\"' )]+" "${pages[@]}" "$builder" 2>/dev/null | sort -u >>"$list" || true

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
