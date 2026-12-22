#!/usr/bin/env bash
# The server tests, four at a time, in about a minute.
#
#   tools/run_tests.sh                                   # everything, on SQLite
#   tools/run_tests.sh --mariadb                         # everything, on MariaDB, the servers' database
#   tools/run_tests.sh --mariadb club.tests.test_races   # only these
#
# MariaDB finds what SQLite hides: text too long for its column, and two requests at the same moment
# (test_races.py is skipped on SQLite). Before every deploy, run both. --mariadb starts its own server in
# a temporary folder, reachable only through a socket there, and removes it afterward. It never touches
# a MariaDB already on this computer, and needs mariadbd. The app's Python: PYTHON, or .venv/bin/python.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=$(realpath -s "${PYTHON:-.venv/bin/python}")
D=$(mktemp -d); pid=
trap '[[ $pid ]] && kill "$pid" 2>/dev/null && wait "$pid" 2>/dev/null; rm -rf "$D"' EXIT
where=SQLite
export DB_ENGINE=sqlite DJANGO_DEBUG=1 POC=1 SITE_URL=http://localhost:8765 PYTHONWARNINGS=ignore PY D
if [[ ${1:-} == --mariadb ]]; then
  shift; where=MariaDB
  mariadb-install-db --no-defaults --datadir="$D/data" --auth-root-authentication-method=normal --skip-test-db >"$D/install.txt" 2>&1 \
    || { cat "$D/install.txt" >&2; exit 1; }
  mariadbd --no-defaults --datadir="$D/data" --socket="$D/s" --skip-networking --innodb-flush-log-at-trx-commit=0 >"$D/db.txt" 2>&1 &
  pid=$!
  for _ in $(seq 60); do mariadb --no-defaults -uroot -S "$D/s" -e 'select 1' >/dev/null 2>&1 && break; sleep 0.5; done
  mariadb --no-defaults -uroot -S "$D/s" -e "create user t@localhost identified by 't'; grant all on *.* to t@localhost" \
    || { tail "$D/db.txt" >&2; exit 1; }
  export DB_ENGINE=mysql DB_HOST="$D/s" DB_USER=t DB_PASSWORD=t
fi
cd server
# Each job has its own database.
one() {
  local n=${1#club.tests.} t=$SECONDS code=0
  DB_NAME="t_${n//./_}" "$PY" manage.py test --noinput "$1" >"$D/$n.log" 2>&1 || code=$?
  echo "$( ((code)) && echo FAILED || echo 'ok    ') $n: $(grep -E '^Ran' "$D/$n.log" || echo 'did not run'), $((SECONDS - t))s in all"
  return $code
}
export -f one
if (($#)); then jobs=("$@"); else
  # The odd-value tests take the longest, so they go first, each on its own.
  jobs=(club.tests.test_security.OddValues{1,2,3,4}Tests)
  mapfile -t rest < <(grep -oP '^class \K\w+Tests(?=\()' club/tests/test_security.py | grep -v OddValues | sed 's/^/club.tests.test_security./'
                      ls -S club/tests/test_*.py | grep -v test_security | sed 's|/|.|g; s|\.py$||')
  jobs+=("${rest[@]}")
fi
if printf '%s\n' "${jobs[@]}" | xargs -P4 -I{} bash -c 'one {}'; then
  echo "All passed on $where: $(cat "$D"/*.log | grep -oP '^Ran \K\d+' | paste -sd+ | bc) tests."
else
  for f in "$D"/*.log; do sed -n '/^=====/,$p' "$f" | tail -40; done
  exit 1
fi
