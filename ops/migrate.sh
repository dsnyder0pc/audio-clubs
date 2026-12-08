#!/usr/bin/env bash
# Move an AZAVClub site from one server to another. Run on your own computer,
# which needs SSH (with sudo) to both servers. See ops/README.md for the runbook.
#
#   ops/migrate.sh CONFIG provision   set up the new server (safe to repeat)
#   ops/migrate.sh CONFIG rehearse    copy everything to the new server while the old one keeps running
#   ops/migrate.sh CONFIG cutover     pause the old server, copy, check, then you switch DNS
#   ops/migrate.sh CONFIG finish      after DNS: confirm it points at the new server and check the site
#   ops/migrate.sh CONFIG rollback    before DNS changes: bring the old server back
#
# CONFIG is a small file kept out of the repo (see migrate.local.example).
set -euo pipefail
CONFIG=${1:?Usage: migrate.sh CONFIG provision|rehearse|cutover|finish|rollback}
STEP=${2:?Usage: migrate.sh CONFIG provision|rehearse|cutover|finish|rollback}
# shellcheck source=/dev/null
. "$CONFIG"
: "${SRC_HOST:?} ${SRC_ENV:?} ${SRC_APP:?} ${SRC_VENV:?} ${SRC_SERVICE:?} ${SRC_MAINT:?}"
: "${DST_HOST:?} ${DST_SITE:?} ${DOMAIN:?}"
DST_IP=${DST_IP:-$(ssh -G "$DST_HOST" | awk '/^hostname /{print $2}')}
[[ $DST_IP =~ ^[0-9.]+$ ]] || DST_IP=$(getent ahostsv4 "$DST_IP" | awk 'NR==1{print $1}')
REPO=$(cd "$(dirname "$0")/.." && pwd)
say() { printf '\n== %s\n' "$*"; }
ask() { local a; read -r -p "$1 [y/N] " a; [[ $a == [yY]* ]]; }

ops_to() {  # copy ops/ to a fresh folder on HOST and print its path
  local d; d=$(ssh "$1" mktemp -d)
  rsync -a "$REPO/ops/" "$1:$d/"
  echo "$d"
}
src_args="--env $SRC_ENV --app $SRC_APP --venv $SRC_VENV"

deploy_dst() {
  say "Deploying the code and pages to $DST_HOST"
  DEPLOY_HOST=$DST_HOST SERVICE=azavclub-$DST_SITE ENV_FILE=/etc/azavclub/$DST_SITE.env \
    APP=/srv/azavclub/$DST_SITE/app VENV=/srv/azavclub/$DST_SITE/venv "$REPO/server/deploy.sh"
  DEPLOY_TARGET=$DST_HOST:/srv/azavclub/$DST_SITE/www "$REPO/deploy.sh" >/dev/null
}

copy_data() {  # stream a bundle from the old server straight into the new one
  local s d
  s=$(ops_to "$SRC_HOST"); d=$(ops_to "$DST_HOST")
  say "Copying the data: $SRC_HOST to $DST_HOST"
  # shellcheck disable=SC2086
  ssh "$SRC_HOST" "sudo $s/backup.sh $src_args --certs" \
    | ssh "$DST_HOST" "sudo $d/restore.sh --site $DST_SITE --force ${DOMAIN_CHANGE:+--domain-change}"
  ssh "$DST_HOST" "sudo $d/provision.sh --site $DST_SITE --domain $DOMAIN ${INDEX:+--index} --configs-only"
  ssh "$SRC_HOST" "rm -rf $s"; ssh "$DST_HOST" "rm -rf $d"
}

check_dst() {
  say "Checking the new server at $DST_IP"
  "$REPO/ops/verify.sh" "$DOMAIN" --ip "$DST_IP"
}

case $STEP in
  provision)
    d=$(ops_to "$DST_HOST")
    ssh -t "$DST_HOST" "sudo $d/provision.sh --site $DST_SITE --domain $DOMAIN ${CERT_EMAIL:+--email $CERT_EMAIL} ${INDEX:+--index}; rm -rf $d"
    ;;

  rehearse)
    echo "Rehearsal: the old server keeps running. The new one gets a copy you can try"
    echo "without changing DNS (see 'Trying the new server before DNS' in ops/README.md)."
    deploy_dst
    copy_data
    check_dst || true
    echo
    echo "Rehearsal done. Anything changed on the new server will be replaced at cutover."
    ;;

  cutover)
    ask "Pause $SRC_HOST now? Members see 'moving to a new server' until DNS switches." || exit 1
    deploy_dst
    say "Pausing $SRC_HOST"
    ssh "$SRC_HOST" "sudo install -d -m 755 $(dirname "$SRC_MAINT") && sudo touch $SRC_MAINT && sudo systemctl stop $SRC_SERVICE"
    copy_data
    if check_dst; then
      cat <<EOF

The new server has everything and passed its checks. $SRC_HOST stays paused.

Now change DNS: point $DOMAIN (A record) at $DST_IP, and remove or update any
AAAA record. Then wait for the TTL and run:
    ops/migrate.sh $CONFIG finish

Changed your mind before touching DNS?
    ops/migrate.sh $CONFIG rollback
EOF
    else
      echo
      echo "The new server failed a check. Fix it and run cutover again, or roll back:"
      echo "    ops/migrate.sh $CONFIG rollback"
      exit 1
    fi
    ;;

  finish)
    say "DNS"
    now=$(getent ahostsv4 "$DOMAIN" | awk 'NR==1{print $1}')
    if [[ $now != "$DST_IP" ]]; then
      echo "$DOMAIN still resolves to ${now:-nothing} here, not $DST_IP. Wait for the TTL and try again."
      exit 1
    fi
    echo "$DOMAIN resolves to $DST_IP."
    say "Certificate renewal on the new server"
    ssh "$DST_HOST" "sudo certbot renew --cert-name $DOMAIN --dry-run" | tail -2
    "$REPO/ops/verify.sh" "$DOMAIN"
    cat <<EOF

Moved. Follow-ups (ops/README.md, "After the move"):
  - Sign in on a phone with fingerprint or face, and by email, to be sure.
  - Update PayPal's return and webhook addresses if the domain changed.
  - Leave $SRC_HOST paused for two weeks, then retire it.
EOF
    ;;

  rollback)
    ask "Bring $SRC_HOST back? Only safe if DNS still points at it." || exit 1
    ssh "$SRC_HOST" "sudo systemctl start $SRC_SERVICE && sudo rm -f $SRC_MAINT"
    echo "$SRC_HOST is back. Anything done on the new server since the copy is not on it."
    ;;

  *) echo "Unknown step: $STEP" >&2; exit 2 ;;
esac
