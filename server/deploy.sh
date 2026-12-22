#!/usr/bin/env bash
# Deploy the backend to a server that's already set up (see the server notes,
# kept outside this public repo). Copies the code, installs requirements,
# migrates the database and restarts the service.
#
#   DEPLOY_HOST=myhost SERVICE=azavclub-poc ENV_FILE=/etc/azavclub/poc.env ./server/deploy.sh
set -euo pipefail
: "${DEPLOY_HOST:?Set DEPLOY_HOST}"
SERVICE=${SERVICE:-azavclub-poc}
ENV_FILE=${ENV_FILE:-/etc/azavclub/poc.env}
APP=${APP:-/srv/azavclub/app}
VENV=${VENV:-/srv/azavclub/venv}
cd "$(dirname "$0")"
# The app's own Python, built by ops/provision.sh with pyenv; never the system's.
PYVER=$(cat ../ops/python-version)

stage=$(ssh "$DEPLOY_HOST" mktemp -d)
# media/ here is only what local runs and tests wrote; a server keeps its own under MEDIA_ROOT.
rsync -a --delete --exclude '__pycache__' --exclude '*.sqlite3' --exclude 'deploy.sh' --exclude '/media/' ./ "$DEPLOY_HOST:$stage/server/"
ssh "$DEPLOY_HOST" bash -s -- "$stage" "$APP" "$VENV" "$SERVICE" "$ENV_FILE" "$PYVER" <<'REMOTE'
set -euo pipefail
stage=$1 app=$2 venv=$3 service=$4 env_file=$5 pyver=$6
python=/opt/pyenv/versions/$pyver/bin/python3
[[ -x $python ]] || { echo "Python $pyver isn't on this server yet. Run ops/provision.sh first." >&2; exit 1; }
sudo install -d -o root -g azavclub -m 755 "$app"
sudo rsync -a --delete --chown=root:azavclub --chmod=D755,F644 "$stage/server/" "$app/server/"
rm -rf "$stage"
# A new Python version gets a fresh environment; the old one stays beside it, to roll back by hand.
if [[ -x $venv/bin/python ]] && [[ $("$venv/bin/python" -c 'import platform; print(platform.python_version())') != "$pyver" ]]; then
  sudo mv "$venv" "$venv.old-$(date +%Y%m%d%H%M%S)"
fi
[[ -x $venv/bin/python ]] || sudo "$python" -m venv "$venv"
sudo "$venv/bin/pip" install -q --upgrade pip
# Exactly the versions in requirements.txt, checked against their checksums: what was tested is
# what runs. Pinned versions are upgraded or downgraded to match; nothing newer slips in.
sudo "$venv/bin/pip" install -q --require-hashes -r "$app/server/requirements.txt"
sudo "$venv/bin/pip" check >/dev/null
run() { sudo -u azavclub bash -c "umask 027; set -a; . '$env_file'; set +a; cd '$app/server' && '$venv/bin/python' manage.py $*"; }
run check --deploy --fail-level ERROR >/dev/null
run migrate --noinput
sudo systemctl restart "$service"
sleep 2
systemctl is-active "$service"
# The public site's pages (DESIGN.md D39): rebuilt, so they follow new code and new site.css or switch.js.
run build_site
REMOTE
