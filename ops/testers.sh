#!/usr/bin/env bash
# Add testers to a test site by name: each one's club email goes into MAIL_ONLY_TO,
# so the site emails them (it emails only testers). Run it on your own computer.
#
#   ops/testers.sh "Pat Example" "Lee" # add: a full name, or any part of one that's unique
#   ops/testers.sh --email someone@example.com   # add someone with no club record yet,
#                                       # such as a friend trying the Join page
#   ops/testers.sh --list               # who gets email now (names only)
#
# A name must match exactly one member; if it matches several, the script lists them
# and adds none of them, so give the first and last name. Email addresses are never
# printed, except the ones you type with --email. The settings file is backed up
# before each change and the service restarted.
#
# Settings, as in server/deploy.sh, from the environment or the git-ignored ops/testers.local:
#   DEPLOY_HOST (required), SERVICE, ENV_FILE, APP, VENV
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
[[ -f $here/testers.local ]] && . "$here/testers.local"
: "${DEPLOY_HOST:?Set DEPLOY_HOST, here or in ops/testers.local}"
SERVICE=${SERVICE:-azavclub-poc}
ENV_FILE=${ENV_FILE:-/etc/azavclub/poc.env}
APP=${APP:-/srv/azavclub/app}
VENV=${VENV:-/srv/azavclub/venv}

if [[ ${1:-} == --list ]]; then mode=list; shift
elif [[ ${1:-} == --email && $# -gt 1 ]]; then mode=email; shift
elif [[ $# -gt 0 && ${1:-} != -* ]]; then mode=add
else sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'; exit 2
fi
# Names travel base64-encoded, so quotes and spaces in them can't break the remote shell.
names=$(python3 -c 'import base64, json, sys; print(base64.b64encode(json.dumps(sys.argv[1:]).encode()).decode())' "$@")

ssh "$DEPLOY_HOST" bash -s -- "$mode" "$names" "$SERVICE" "$ENV_FILE" "$APP" "$VENV" <<'REMOTE'
set -euo pipefail
mode=$1 names=$2 service=$3 env_file=$4 app=$5 venv=$6

current=$(sudo grep -E '^MAIL_ONLY_TO=' "$env_file" | tail -1 | cut -d= -f2- | tr -d '"' || true)
if [[ -z $current ]]; then
  # An empty MAIL_ONLY_TO means the site may email everyone: never touch a site like that.
  echo "No MAIL_ONLY_TO list in $env_file. This site may email every member; leaving it alone." >&2
  exit 1
fi

# The lookup runs as the app's user, with the site's settings. Its only output lines are
# "ADD<TAB>name<TAB>email", "HAVE<TAB>name" (list mode) and "SAY<TAB>message".
lookup=$(sudo -u azavclub env NAMES="$names" MODE="$mode" CURRENT="$current" bash -c \
  "set -a; . '$env_file'; set +a; cd '$app/server' && '$venv/bin/python' manage.py shell 2>/dev/null" <<'PY'
import base64, json, os
from django.db.models import Q
from club.models import Person

have = {a.strip().lower() for a in os.environ["CURRENT"].split(",") if a.strip()}
if os.environ["MODE"] == "list":
    known = {p.email: p.name for p in Person.objects.filter(email__in=have)}
    for name in sorted(known.values()):
        print(f"HAVE\t{name}")
    if len(have) > len(known):
        print(f"SAY\tand {len(have) - len(known)} address(es) with no club record, such as a tester trying to join")
elif os.environ["MODE"] == "email":
    from django.core.exceptions import ValidationError
    from django.core.validators import validate_email
    for given in json.loads(base64.b64decode(os.environ["NAMES"])):
        addr = given.strip().lower()
        try:
            validate_email(addr)
        except ValidationError:
            print(f"SAY\t{given}: that doesn't look like an email address.")
            continue
        member = Person.objects.filter(email=addr).first()
        if addr in have:
            print(f"SAY\t{given} is already a tester.")
        else:
            have.add(addr)
            print(f"ADD\t{given} ({member.name if member else 'no club record yet'})\t{addr}")
else:
    for wanted in json.loads(base64.b64decode(os.environ["NAMES"])):
        words = wanted.split()
        exact = Person.objects.filter(name__iexact=wanted.strip())
        found = exact if exact.count() == 1 else Person.objects.filter(
            *[Q(name__icontains=w) | Q(nickname__iexact=w) for w in words])
        n = found.count()
        if n == 0:
            print(f"SAY\t{wanted}: no member by that name. Check the spelling in the SC app.")
        elif n > 1:
            print(f"SAY\t{wanted}: {n} members match ({', '.join(sorted(p.name for p in found))}). Give the first and last name.")
        else:
            p = found.get()
            if not p.email:
                print(f"SAY\t{p.name} has no email of their own (household mail goes to the leader). Add the leader instead.")
            elif p.email.lower() in have:
                print(f"SAY\t{p.name} is already a tester.")
            else:
                have.add(p.email.lower())
                print(f"ADD\t{p.name}\t{p.email.lower()}")
PY
)

adds=() added=()
while IFS=$'\t' read -r kind a b; do
  case $kind in
    SAY) echo "$a" ;;
    HAVE) echo "  $a" ;;
    ADD) added+=("$a"); adds+=("$b") ;;
  esac
done <<<"$lookup"
if [[ $mode == list ]]; then
  echo "$(tr , '\n' <<<"$current" | grep -c @) testers get email."
  exit 0
fi
[[ ${#adds[@]} -gt 0 ]] || { echo "Nothing changed."; exit 0; }

backup="$env_file.bak-$(date +%Y%m%d-%H%M%S)"
sudo cp -p "$env_file" "$backup"
# Rewrite the line with Python, not sed, so no character in an address can break the edit.
sudo python3 - "$env_file" "$(IFS=,; echo "${adds[*]}")" <<'EDIT'
import sys
path, new = sys.argv[1], sys.argv[2]
lines = open(path).read().splitlines(keepends=True)
for i in reversed(range(len(lines))):
    if lines[i].startswith("MAIL_ONLY_TO="):
        old = lines[i].rstrip("\n").split("=", 1)[1].strip('"')
        lines[i] = f"MAIL_ONLY_TO={old.rstrip(',')},{new}\n"
        break
open(path, "w").writelines(lines)
EDIT
sudo systemctl restart "$service"
sleep 2
state=$(systemctl is-active "$service" || true)
for a in "${added[@]}"; do echo "Added $a."; done
total=$(sudo grep -E '^MAIL_ONLY_TO=' "$env_file" | tail -1 | cut -d= -f2- | tr , '\n' | grep -c @)
echo "$total testers now get email. Backup: $backup. Service $service: $state."
[[ $state == active ]] || { echo "The service didn't come back. Restore the backup and restart it." >&2; exit 1; }
REMOTE
