#!/usr/bin/env bash
# Restore a bundle made by backup.sh. Reads the bundle (.tar.gz) on stdin.
# Installed as azavclub-restore.
#
# Restore test: loads the bundle into a temporary database, checks every table's
# row count and the audit log's hash chain against the bundle, then drops it.
# Changes nothing else. Works with the site running.
#   gpg -d nightly.tar.gz.gpg | ssh server sudo azavclub-restore --test --site poc
#
# Real restore, onto a site that ops/provision.sh set up and whose code is deployed:
#   ... | ssh server sudo azavclub-restore --site poc [--force] [--domain-change]
#   --force          replace a database that already holds members
#   --domain-change  the bundle came from a different domain. Everyone's fingerprint
#                    or face sign-in stops working (it's tied to the old domain);
#                    they sign in by email once and set it up again.
#   --no-start       leave the app stopped and in maintenance afterward
set -euo pipefail

SITE='' TEST='' FORCE='' DOMAIN_CHANGE='' NOSTART='' ENVF='' APP='' VENV=''
while (($#)); do
  case $1 in
    --site) SITE=$2; shift 2 ;;
    --test) TEST=1; shift ;;
    --force) FORCE=1; shift ;;
    --domain-change) DOMAIN_CHANGE=1; shift ;;
    --no-start) NOSTART=1; shift ;;
    --env) ENVF=$2; shift 2 ;;
    --app) APP=$2; shift 2 ;;
    --venv) VENV=$2; shift 2 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done
[[ $EUID -eq 0 ]] || { echo "Run with sudo." >&2; exit 1; }
[[ -t 0 ]] && { echo "Send the bundle on stdin." >&2; exit 2; }
if [[ $SITE ]]; then
  ENVF=${ENVF:-/etc/azavclub/$SITE.env}
  APP=${APP:-/srv/azavclub/$SITE/app}
  VENV=${VENV:-/srv/azavclub/$SITE/venv}
fi
[[ -f $ENVF && -d $APP/server && -x $VENV/bin/python ]] || { echo "Give --site (or --env, --app and --venv) for a site whose code is deployed." >&2; exit 2; }

work=$(mktemp -d); chmod 700 "$work"
TMPDB=''
cleanup() {
  if [[ $TMPDB ]]; then mysql -e "DROP DATABASE IF EXISTS \`$TMPDB\`; DROP USER IF EXISTS '$TMPDB'@'localhost'"; fi
  rm -rf "$work"
}
trap cleanup EXIT
tar -C "$work" -xzf -
grep -qx 'format=1' "$work/manifest" || { echo "This isn't a bundle this script understands." >&2; exit 1; }
echo "Bundle: $(tr '\n' ' ' <"$work/manifest")"

getenv() { sed -n "s/^$2=//p" "$1" | tail -1 | sed 's/^"\(.*\)"$/\1/'; }

manage() {  # manage ENVFILE AS_USER ARGS... ; extra environment from MANAGE_ENV
  local f=$1 u=$2; shift 2
  runuser -u "$u" -- bash -c "set -a; . '$f'; ${MANAGE_ENV:-}; set +a; cd '$APP/server' && '$VENV/bin/python' manage.py $*"
}

compare() {  # compare the bundle's data_check.json with this one
  python3 - "$work/data_check.json" "$1" <<'EOF'
import json, sys
try:
    a, b = (json.load(open(p)) for p in sys.argv[1:])
except ValueError:
    print("FAILED: couldn't read the data check (see the error above)."); sys.exit(1)
bad = [f"{t}: {v} before, {b['tables'].get(t)} after" for t, v in a["tables"].items() if b["tables"].get(t) != v]
if a["audit"] != b["audit"]:
    bad.append(f"audit log: {a['audit']} before, {b['audit']} after")
if not b["audit"]["chain_ok"]:
    bad.append("the audit log's hash chain is broken")
if bad:
    print("MISMATCH\n  " + "\n  ".join(bad)); sys.exit(1)
rows = sum(v["rows"] for v in a["tables"].values())
print(f"Match: {len(a['tables'])} tables, {rows} rows, {a['audit']['entries']} audit entries, chain intact.")
EOF
}

if [[ $TEST ]]; then
  TMPDB=azavclub_rt_$(head -c 4 /dev/urandom | od -An -tx1 | tr -d ' \n')
  pw=$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')
  mysql -e "CREATE DATABASE \`$TMPDB\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
            CREATE USER '$TMPDB'@'localhost' IDENTIFIED BY '$pw';
            GRANT SELECT ON \`$TMPDB\`.* TO '$TMPDB'@'localhost'"
  mysql "$TMPDB" <"$work/db.sql"
  # A temporary, read-only login for the temporary copy; both are dropped on exit.
  MANAGE_ENV="DB_NAME=$TMPDB DB_USER=$TMPDB DB_PASSWORD=$pw" manage "$ENVF" azavclub data_check >"$work/after.json" || true
  compare "$work/after.json"
  exit
fi

[[ $SITE ]] || { echo "A real restore needs --site." >&2; exit 2; }
DB=$(getenv "$ENVF" DB_NAME)
OLD_URL=$(getenv "$work/site.env" SITE_URL) NEW_URL=$(getenv "$ENVF" SITE_URL)
if [[ $OLD_URL != "$NEW_URL" && ! $DOMAIN_CHANGE ]]; then
  echo "The bundle is from $OLD_URL but this site is $NEW_URL." >&2
  echo "Moving domains ends everyone's fingerprint or face sign-in. If that's intended, add --domain-change." >&2
  exit 1
fi
members=$(mysql -N -e "SELECT COUNT(*) FROM \`$DB\`.club_person" 2>/dev/null || echo 0)
if [[ $members -gt 0 && ! $FORCE ]]; then
  echo "$DB already holds $members people. Add --force to replace them." >&2
  exit 1
fi

maint=/var/lib/azavclub/$SITE.maintenance
touch "$maint"
systemctl stop "azavclub-$SITE" || true

echo "Loading the database into $DB"
mysql -e "DROP DATABASE IF EXISTS \`$DB\`; CREATE DATABASE \`$DB\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
mysql "$DB" <"$work/db.sql"

echo "Merging settings: secrets and choices from the bundle; database login and address from this server"
cp -p "$ENVF" "$ENVF.bak-$(date +%Y%m%d%H%M%S)"
python3 - "$work/site.env" "$ENVF" <<'EOF'
import sys
src, dst = sys.argv[1:]
def parse(p):
    return [(l.split("=", 1)[0], l) for l in open(p).read().splitlines() if "=" in l and not l.startswith("#")]
here = dict(parse(dst))
keep_here = {"DB_NAME", "DB_USER", "DB_PASSWORD", "DB_HOST", "SITE_URL", "RP_ID"}
out = [here[k] if k in keep_here and k in here else line for k, line in parse(src)]
out += [line for k, line in here.items() if k in keep_here and k not in dict(parse(src))]
open(dst, "w").write("\n".join(out) + "\n")
EOF
chown root:azavclub "$ENVF"; chmod 640 "$ENVF"

DOMAIN=${NEW_URL#https://}; DOMAIN=${DOMAIN%%/*}
if [[ -f $work/letsencrypt.tar && ! -e /etc/letsencrypt/live/$DOMAIN ]]; then
  if grep -qx "live/$DOMAIN/" < <(tar -tf "$work/letsencrypt.tar"); then
    install -d -m 755 /etc/letsencrypt
    tar -C /etc/letsencrypt -xpf "$work/letsencrypt.tar"
    # Renew through the web root from now on, so certbot never edits the Nginx files.
    sed -i -e 's/^authenticator = .*/authenticator = webroot/' -e '/^installer = /d' "/etc/letsencrypt/renewal/$DOMAIN.conf"
    grep -q '^webroot_path' "/etc/letsencrypt/renewal/$DOMAIN.conf" || \
      printf 'webroot_path = /var/www/letsencrypt,\n[[webroot_map]]\n%s = /var/www/letsencrypt\n' "$DOMAIN" >>"/etc/letsencrypt/renewal/$DOMAIN.conf"
    echo "Installed the certificate for $DOMAIN. Run provision.sh --configs-only to turn on HTTPS."
  fi
fi

if [[ -d $work/media ]]; then
  rsync -a --delete "$work/media/" "/srv/azavclub/$SITE/media/"
  chown -R azavclub:azavclub "/srv/azavclub/$SITE/media"
  if [[ -d /srv/azavclub/$SITE/media/newsletters ]]; then  # Nginx reads these by their group
    chgrp -R www-data "/srv/azavclub/$SITE/media/newsletters"; chmod 2750 "/srv/azavclub/$SITE/media/newsletters"
  fi
fi

manage "$ENVF" azavclub migrate --noinput >/dev/null
manage "$ENVF" azavclub data_check >"$work/after.json" || true
compare "$work/after.json"

if [[ $NOSTART ]]; then
  echo "Left stopped, in maintenance. Start with: systemctl start azavclub-$SITE && rm $maint"
else
  systemctl start "azavclub-$SITE"
  rm -f "$maint"
  echo "Site $SITE is running."
fi
