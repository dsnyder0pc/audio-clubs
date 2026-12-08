#!/usr/bin/env bash
# Back up one AZAVClub site: its database, settings file, uploaded files and,
# for a move, its TLS certificate. Writes a .tar.gz bundle to stdout, or with
# --encrypt to an encrypted file in --out-dir. Installed as azavclub-backup.
#
#   sudo azavclub-backup --site poc > bundle.tar.gz          (standard layout)
#   sudo azavclub-backup --site poc --certs > bundle.tar.gz  (for a move: includes the certificate)
#   sudo azavclub-backup --site poc --encrypt --out-dir /var/backups/azavclub --keep 14
#   sudo ./backup.sh --env /etc/x.env --app /srv/x/app --venv /srv/x/venv   (any other layout)
#
# The bundle holds secrets (the settings file). Stream it over SSH or encrypt it;
# never leave it lying around unencrypted.
# --encrypt uses the public key in /etc/azavclub/backup-recipient.asc. Its private
# key stays off the server, so a stolen server can't read its own backups.
set -euo pipefail

SITE='' ENVF='' APP='' VENV='' MEDIA='' CERTS='' ENCRYPT='' OUTDIR='' KEEP=''
while (($#)); do
  case $1 in
    --site) SITE=$2; shift 2 ;;
    --env) ENVF=$2; shift 2 ;;
    --app) APP=$2; shift 2 ;;
    --venv) VENV=$2; shift 2 ;;
    --media) MEDIA=$2; shift 2 ;;
    --certs) CERTS=1; shift ;;
    --encrypt) ENCRYPT=1; shift ;;
    --out-dir) OUTDIR=$2; shift 2 ;;
    --keep) KEEP=$2; shift 2 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done
[[ $EUID -eq 0 ]] || { echo "Run with sudo." >&2; exit 1; }
if [[ $SITE ]]; then
  ENVF=${ENVF:-/etc/azavclub/$SITE.env}
  APP=${APP:-/srv/azavclub/$SITE/app}
  VENV=${VENV:-/srv/azavclub/$SITE/venv}
  MEDIA=${MEDIA:-/srv/azavclub/$SITE/media}
fi
[[ -f $ENVF && -d $APP/server && -x $VENV/bin/python ]] || { echo "Give --site, or --env, --app and --venv." >&2; exit 2; }
[[ $ENCRYPT && -z $OUTDIR ]] && { echo "--encrypt needs --out-dir" >&2; exit 2; }
[[ ! $ENCRYPT && -t 1 ]] && { echo "Refusing to write a bundle to the terminal. Redirect it to a file or a pipe." >&2; exit 2; }

getenv() { sed -n "s/^$1=//p" "$ENVF" | tail -1 | sed 's/^"\(.*\)"$/\1/'; }
DB=$(getenv DB_NAME)
SITE_URL=$(getenv SITE_URL)
DOMAIN=${SITE_URL#https://}; DOMAIN=${DOMAIN%%/*}
[[ $DB ]] || { echo "No DB_NAME in $ENVF" >&2; exit 1; }

work=$(mktemp -d); chmod 700 "$work"
trap 'rm -rf "$work"' EXIT

mysqldump --single-transaction --quick --hex-blob --skip-routines --no-tablespaces \
  --default-character-set=utf8mb4 "$DB" >"$work/db.sql"
install -m 600 "$ENVF" "$work/site.env"
runuser -u azavclub -- bash -c "set -a; . '$ENVF'; set +a; cd '$APP/server' && '$VENV/bin/python' manage.py data_check" \
  >"$work/data_check.json" || { echo "The audit log's hash chain is broken. Backing up anyway; look into it." >&2; }
if [[ $MEDIA && -d $MEDIA ]]; then cp -a "$MEDIA" "$work/media"; fi
if [[ $CERTS ]]; then
  if [[ -d /etc/letsencrypt/live/$DOMAIN ]]; then
    tar -C /etc/letsencrypt -cf "$work/letsencrypt.tar" "live/$DOMAIN" "archive/$DOMAIN" "renewal/$DOMAIN.conf"
  else
    echo "No certificate for $DOMAIN here; the bundle won't include one." >&2
  fi
fi
cat >"$work/manifest" <<EOF
format=1
site=${SITE:-custom}
domain=$DOMAIN
database=$DB
from_host=$(hostname)
created=$(date -u +%Y-%m-%dT%H:%M:%SZ)
mariadb=$(mysql -N -e 'select version()')
python=$("$VENV/bin/python" -V 2>&1)
EOF

if [[ $ENCRYPT ]]; then
  key=/etc/azavclub/backup-recipient.asc
  [[ -f $key ]] || { echo "No $key: can't encrypt." >&2; exit 1; }
  install -d -m 700 "$OUTDIR"
  out=$OUTDIR/azavclub-${SITE:-custom}-$(date -u +%Y%m%dT%H%M%SZ).tar.gz.gpg
  tar -C "$work" -czf - . | gpg --batch --yes --quiet --trust-model always --recipient-file "$key" --encrypt -o "$out"
  chmod 600 "$out"
  echo "Wrote $out ($(du -h "$out" | cut -f1))"
  if [[ $KEEP ]]; then
    find "$OUTDIR" -maxdepth 1 -name "azavclub-${SITE:-custom}-*.tar.gz.gpg" -printf '%T@ %p\n' \
      | sort -rn | tail -n +"$((KEEP + 1))" | cut -d' ' -f2- | xargs -r rm -f
  fi
else
  tar -C "$work" -czf - .
fi
