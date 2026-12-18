#!/usr/bin/env bash
# Prepare an Ubuntu 22.04 or 24.04 server for one AZAVClub site, or bring an
# existing one back in line with the templates. Safe to run again: it never
# replaces an existing env file, database password or certificate.
#
#   sudo ./provision.sh --site poc --domain app.example.org [--email admin@example.org] [--index]
#   sudo ./provision.sh --site poc --domain app.example.org --configs-only
#
#   --site      short name: poc, staging or prod. One server can hold several.
#   --domain    the site's host name. DNS can point elsewhere until cutover.
#   --email     for Let's Encrypt expiry notices. Needed only to request a certificate.
#   --index     let search engines index the site (production only). Default: noindex.
#   --configs-only  re-render Nginx, uWSGI and systemd files and reload; nothing else.
#
# Layout for a site named SITE:
#   /etc/azavclub/SITE.env            settings and secrets (root:azavclub 640)
#   /etc/azavclub/SITE.uwsgi.ini      uWSGI
#   /var/lib/azavclub/SITE.maintenance if present, the API answers "moving, try again soon"
#   /srv/azavclub/SITE/{app,venv,www,media}
#   database azavclub_SITE, user azavclub_SITE@localhost
#   systemd: azavclub-SITE.service, azavclub-backup-SITE.timer, azavclub-health-SITE.timer (the nightly check)
#   /srv/azavclub-map                 drive-time map, shared by every site (ops/build-map.sh);
#                                     azavclub-osrm.service runs once it's there. MAP_DIR overrides.
set -euo pipefail

SITE='' DOMAIN='' EMAIL='' NOINDEX=1 CONFIGS_ONLY=''
while (($#)); do
  case $1 in
    --site) SITE=$2; shift 2 ;;
    --domain) DOMAIN=$2; shift 2 ;;
    --email) EMAIL=$2; shift 2 ;;
    --index) NOINDEX=; shift ;;
    --configs-only) CONFIGS_ONLY=1; shift ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done
[[ $SITE =~ ^[a-z][a-z0-9]{1,11}$ ]] || { echo "--site must be a short lowercase name, like poc or prod" >&2; exit 2; }
[[ $DOMAIN =~ ^[a-z0-9.-]+\.[a-z]{2,}$ ]] || { echo "--domain must be a host name" >&2; exit 2; }
[[ $EUID -eq 0 ]] || { echo "Run with sudo." >&2; exit 1; }

HERE=$(cd "$(dirname "$0")" && pwd)
BASE=/srv/azavclub/$SITE
APP=$BASE/app VENV=$BASE/venv WWW=$BASE/www MEDIA=$BASE/media
SOCK=/run/azavclub-$SITE/uwsgi.sock
ENVF=/etc/azavclub/$SITE.env
DB=azavclub_$SITE
DEPLOY_USER=${DEPLOY_USER:-${SUDO_USER:-}}
say() { printf '\n== %s\n' "$*"; }
dns_here() {  # does the domain's DNS already point at one of this server's addresses?
  local ip; ip=$(getent ahostsv4 "$DOMAIN" | awk 'NR==1{print $1}')
  [[ $ip ]] && grep -qxF "$ip" < <(ip -4 -o addr show | awk '{print $4}' | cut -d/ -f1)
}

render() {  # render SOURCE DEST MODE OWNER:GROUP; prints "changed" when DEST changed
  local src=$1 tmp; [[ $src == /* ]] || src=$HERE/templates/$src
  tmp=$(mktemp)
  sed -e "s|@SITE@|$SITE|g" -e "s|@DOMAIN@|$DOMAIN|g" -e "s|@WWW@|$WWW|g" -e "s|@APP@|$APP|g" \
      -e "s|@VENV@|$VENV|g" -e "s|@SOCK@|$SOCK|g" -e "s|@MEDIA@|$MEDIA|g" \
      -e "s|^@NOINDEX@|$([[ $NOINDEX ]] && echo '' || echo '#')|" "$src" >"$tmp"
  if [[ -f $2 ]] && cmp -s "$tmp" "$2"; then rm -f "$tmp"; return 0; fi
  install -m "$3" -o "${4%%:*}" -g "${4##*:}" "$tmp" "$2"; rm -f "$tmp"
  echo changed
}

configs() {
  say "Nginx, uWSGI and systemd files for $SITE"
  local changed=
  [[ $(render ratelimit.conf /etc/nginx/conf.d/azavclub-ratelimit.conf 644 root:root) ]] && changed=1
  local site=/etc/nginx/sites-available/azavclub-$SITE tmp
  tmp=$(mktemp)
  if [[ -f /etc/letsencrypt/live/$DOMAIN/fullchain.pem ]]; then
    cat "$HERE/templates/nginx-http.conf" "$HERE/templates/nginx-https.conf" >"$tmp"
  else
    echo "No certificate for $DOMAIN yet: serving plain HTTP for the certificate check only."
    cp "$HERE/templates/nginx-http.conf" "$tmp"
  fi
  [[ $(render "$tmp" "$site" 644 root:root) ]] && changed=1
  rm -f "$tmp"
  [[ $(render uwsgi.ini /etc/azavclub/$SITE.uwsgi.ini 640 root:azavclub) ]] && changed=1
  local svc; svc=$(render app.service /etc/systemd/system/azavclub-$SITE.service 644 root:root)
  render backup.service /etc/systemd/system/azavclub-backup-$SITE.service 644 root:root >/dev/null
  render backup.timer /etc/systemd/system/azavclub-backup-$SITE.timer 644 root:root >/dev/null
  render pending.service /etc/systemd/system/azavclub-pending-$SITE.service 644 root:root >/dev/null
  render pending.timer /etc/systemd/system/azavclub-pending-$SITE.timer 644 root:root >/dev/null
  render newsletter.service /etc/systemd/system/azavclub-newsletter-$SITE.service 644 root:root >/dev/null
  render newsletter.timer /etc/systemd/system/azavclub-newsletter-$SITE.timer 644 root:root >/dev/null
  render reminders.service /etc/systemd/system/azavclub-reminders-$SITE.service 644 root:root >/dev/null
  render reminders.timer /etc/systemd/system/azavclub-reminders-$SITE.timer 644 root:root >/dev/null
  render handoffs.service /etc/systemd/system/azavclub-handoffs-$SITE.service 644 root:root >/dev/null
  render handoffs.timer /etc/systemd/system/azavclub-handoffs-$SITE.timer 644 root:root >/dev/null
  render site.service /etc/systemd/system/azavclub-site-$SITE.service 644 root:root >/dev/null
  render site.timer /etc/systemd/system/azavclub-site-$SITE.timer 644 root:root >/dev/null
  render health.service /etc/systemd/system/azavclub-health-$SITE.service 644 root:root >/dev/null
  render health.timer /etc/systemd/system/azavclub-health-$SITE.timer 644 root:root >/dev/null
  ln -sfn "$site" /etc/nginx/sites-enabled/azavclub-$SITE
  install -m 755 "$HERE/backup.sh" /usr/local/sbin/azavclub-backup
  install -m 755 "$HERE/restore.sh" /usr/local/sbin/azavclub-restore
  systemctl daemon-reload
  systemctl enable --now -q azavclub-pending-$SITE.timer
  systemctl enable --now -q azavclub-newsletter-$SITE.timer
  systemctl enable --now -q azavclub-reminders-$SITE.timer
  systemctl enable --now -q azavclub-handoffs-$SITE.timer
  systemctl enable --now -q azavclub-site-$SITE.timer
  systemctl enable --now -q azavclub-health-$SITE.timer
  # Drive times: one routing engine per server, once the map has been copied in (DESIGN.md D13).
  local map=${MAP_DIR:-/srv/azavclub-map}
  local image=ghcr.io/project-osrm/osrm-backend@sha256:6081dfad011a4fa3be237374cc3db30af95199177983a8bb30c0e9da554f1a9e  # as ops/build-map.sh
  if [[ -f $map/arizona.osrm.fileIndex ]]; then
    local tmp_o; tmp_o=$(mktemp)
    sed -e "s|@MAP_DIR@|$map|g" -e "s|@OSRM_IMAGE@|$image|g" "$HERE/templates/osrm.service" >"$tmp_o"
    if [[ $(render "$tmp_o" /etc/systemd/system/azavclub-osrm.service 644 root:root) ]]; then
      systemctl daemon-reload; systemctl enable -q azavclub-osrm; systemctl restart azavclub-osrm
    fi
    rm -f "$tmp_o"
  else
    echo "No drive-time map in $map yet: build it with ops/build-map.sh. Until then, drive times are estimates."
  fi
  if [[ -f /etc/azavclub/backup-recipient.asc ]]; then
    systemctl enable --now -q azavclub-backup-$SITE.timer
  else
    echo "Nightly backups are off until /etc/azavclub/backup-recipient.asc holds the public key to encrypt them to."
  fi
  nginx -t 2>&1 | tail -1
  systemctl reload nginx
  if [[ $svc ]] && systemctl is-active -q azavclub-$SITE; then systemctl restart azavclub-$SITE; fi
  [[ $changed ]] && echo "Configuration updated." || true
}

[[ -d /etc/azavclub ]] || install -d -m 750 -o root -g root /etc/azavclub
if [[ $CONFIGS_ONLY ]]; then configs; exit 0; fi

say "Packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
# No system Python or system uWSGI: the app runs on its own Python, built with pyenv (below), and
# uWSGI comes from the app's own environment (server/deploy.sh). The -dev packages are for that build.
apt-get install -y -q nginx mariadb-server \
  libmariadb-dev pkg-config build-essential certbot ufw unattended-upgrades rsync gnupg curl podman \
  poppler-utils git libssl-dev zlib1g-dev libbz2-dev libreadline-dev libsqlite3-dev libffi-dev \
  liblzma-dev libncurses-dev uuid-dev libgdbm-dev

say "Automatic security updates"
cat >/etc/apt/apt.conf.d/20auto-upgrades <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
EOF
# Ubuntu Pro's security channels too: fixes past standard support for the base system (esm-infra)
# and for "universe" packages such as podman, which otherwise get none (esm-apps). Apt lists add
# up across files, so this only adds to Ubuntu's own 50unattended-upgrades.
cat >/etc/apt/apt.conf.d/52azavclub-esm <<'EOF'
Unattended-Upgrade::Allowed-Origins {
	"${distro_id}ESMApps:${distro_codename}-apps-security";
	"${distro_id}ESM:${distro_codename}-infra-security";
};
EOF

say "Ubuntu Pro: extended security fixes and Livepatch"
# The token is a secret: it never goes in the repo. Put the club's token (from ubuntu.com/pro,
# signed in as the club) in /etc/azavclub/ubuntu-pro.token, root only, and run this again.
PRO_TOKEN=/etc/azavclub/ubuntu-pro.token
if ! command -v pro >/dev/null; then
  echo "The pro command isn't here (it comes with Ubuntu). Skipping."
elif pro status --format json 2>/dev/null | grep -q '"attached": *true'; then
  pro enable --assume-yes esm-infra esm-apps livepatch >/dev/null 2>&1 || true
  pro status | grep -E '^(esm-infra|esm-apps|livepatch) '
elif [[ -s $PRO_TOKEN ]]; then
  chmod 600 "$PRO_TOKEN"
  pro attach "$(tr -d '[:space:]' <"$PRO_TOKEN")" >/dev/null
  pro enable --assume-yes esm-infra esm-apps livepatch >/dev/null 2>&1 || true
  pro status | grep -E '^(esm-infra|esm-apps|livepatch) '
else
  echo "NOT ATTACHED: put the club's Ubuntu Pro token in $PRO_TOKEN (chmod 600) and run this again."
fi

say "Swap"
if [[ -z $(swapon --show=NAME --noheadings) ]]; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap -q /swapfile && swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >>/etc/fstab
  echo "Added a 2 GB swap file."
else
  echo "Swap already on."
fi

say "Python $(cat "$HERE/python-version") for the app (pyenv in /opt/pyenv)"
# Outside /home, which the service can't see (ProtectHome). On a 1 GB server the build takes a
# while; with one core pyenv already builds one step at a time, and the swap file above helps.
PYVER=$(cat "$HERE/python-version")
[[ -d /opt/pyenv ]] || git clone -q https://github.com/pyenv/pyenv.git /opt/pyenv
git -C /opt/pyenv pull -q --ff-only || true  # newer Python releases need a newer list
PYENV_ROOT=/opt/pyenv /opt/pyenv/bin/pyenv install -s "$PYVER"
/opt/pyenv/versions/$PYVER/bin/python3 -c "import ssl, sqlite3, lzma, bz2, ctypes, uuid" \
  || { echo "Python $PYVER built without a module the app needs" >&2; exit 1; }

say "Firewall"
ufw allow OpenSSH >/dev/null
ufw allow 'Nginx Full' >/dev/null
ufw --force enable >/dev/null
ufw status | head -8

say "MariaDB"
if [[ $(render mariadb.cnf /etc/mysql/mariadb.conf.d/60-azavclub.cnf 644 root:root) ]]; then systemctl restart mariadb; fi
id azavclub &>/dev/null || useradd --system --home-dir /srv/azavclub --shell /usr/sbin/nologin azavclub
chgrp azavclub /etc/azavclub && chmod 750 /etc/azavclub

if [[ ! -f $ENVF ]]; then
  say "New settings file $ENVF"
  dbpass=$(head -c 30 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 32)
  secret=$(head -c 60 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 60)
  umask 027
  cat >"$ENVF" <<EOF
DJANGO_SECRET_KEY=$secret
DB_NAME=$DB
DB_USER=$DB
DB_PASSWORD=$dbpass
SITE_URL=https://$DOMAIN
MEDIA_ROOT=$MEDIA
# The public site (DESIGN.md D39): where deploy.sh puts site.css and switch.js. SITE_LIVE=1 only once
# this site is azavclub.com itself (no test-site banner, and search engines may list it).
WWW_ROOT=$WWW
# SITE_LIVE=1
RP_ID=$DOMAIN
MAIL_BACKEND=outbox
MAIL_FROM="AZAVClub <noreply@$DOMAIN>"
PAYPAL_MODE=pretend
# PAYPAL_PLAN_ID=   (from manage.py paypal_plan, once PAYPAL_MODE is sandbox or live)
DUES=35.00
# Where members write with questions (Renew links to it). Defaults to MAIL_FROM unless that's no-reply.
# CLUB_EMAIL=
# One sentence about the next meeting for the Join page. Empty shows nothing.
# NEXT_MEETING="Our next meeting is the general meeting on Wednesday, January 27."
# The first month the newsletter editor and officers are reminded about a missing issue. Production
# only: leave it unset on staging, so the real editor isn't nagged from two sites.
# NEWSLETTER_START=2027-01
EOF
  # Production emails no renewal reminders until the dues records are loaded (ops/README.md step 6).
  [[ $SITE == prod ]] && echo "RENEWAL_REMINDERS=off" >>"$ENVF"
  [[ $SITE == prod ]] || echo "POC=1" >>"$ENVF"
  chown root:azavclub "$ENVF"; chmod 640 "$ENVF"
  echo "Review it before members use the site: RP_ID is permanent once anyone sets up fingerprint or face."
fi
dbpass=$(sed -n 's/^DB_PASSWORD=//p' "$ENVF")
mysql <<EOF
CREATE DATABASE IF NOT EXISTS \`$DB\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS '$DB'@'localhost' IDENTIFIED BY '$dbpass';
ALTER USER '$DB'@'localhost' IDENTIFIED BY '$dbpass';
GRANT ALL PRIVILEGES ON \`$DB\`.* TO '$DB'@'localhost';
FLUSH PRIVILEGES;
EOF
echo "Database $DB ready."

say "Folders"
install -d -m 755 -o root -g azavclub /srv/azavclub "$BASE" "$APP"
install -d -m 755 -o "${DEPLOY_USER:-root}" -g "${DEPLOY_USER:-root}" "$WWW"
# Nginx (www-data) passes through media/ and reads only what's public, by its group: the newsletter
# PDFs, the public site's built pages (site/) and its uploaded files (files/, DESIGN.md D39), and the
# website's take-out ZIP (takeout/, D40), which only the app can send someone to.
install -d -m 751 -o azavclub -g azavclub "$MEDIA"
install -d -m 2750 -o azavclub -g www-data "$MEDIA/newsletters" "$MEDIA/site" "$MEDIA/files" "$MEDIA/takeout"
install -d -m 755 /var/www/letsencrypt /var/lib/azavclub
install -d -m 700 -o root -g root /var/backups/azavclub

configs

say "Certificate"
if [[ -f /etc/letsencrypt/live/$DOMAIN/fullchain.pem ]]; then
  echo "Certificate for $DOMAIN is in place."
elif [[ $EMAIL ]] && dns_here; then
  certbot certonly --webroot -w /var/www/letsencrypt -d "$DOMAIN" -m "$EMAIL" --agree-tos -n \
    --deploy-hook 'systemctl reload nginx'
  configs
else
  echo "No certificate yet. Either restore one from the old server (ops/migrate.sh does this),"
  echo "or point DNS here and run:  sudo ./provision.sh --site $SITE --domain $DOMAIN --email you@example.org"
fi

say "Done"
echo "Next: deploy the code and pages (see ops/README.md), then check with ops/verify.sh."
