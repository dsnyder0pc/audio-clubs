#!/usr/bin/env bash
# Check that an AZAVClub site answers correctly from the outside.
#   ops/verify.sh app.example.org                 (through DNS)
#   ops/verify.sh app.example.org --ip 203.0.113.7 (a new server, before DNS points at it)
# Exit status is the number of failed checks.
set -u
DOMAIN=${1:?Usage: verify.sh DOMAIN [--ip ADDRESS]}
IP=''
[[ ${2:-} == --ip ]] && IP=${3:?--ip needs an address}
R=()
[[ $IP ]] && R=(--resolve "$DOMAIN:443:$IP" --resolve "$DOMAIN:80:$IP")
B=https://$DOMAIN
fails=0
check() {  # check DESCRIPTION COMMAND...
  if "${@:2}" >/dev/null 2>&1; then printf '  ok    %s\n' "$1"; else printf '  FAIL  %s\n' "$1"; fails=$((fails + 1)); fi
}
code() { [[ $(curl -s "${R[@]}" -o /dev/null -w '%{http_code}' "$1") == "$2" ]]; }
body_has() { curl -s "${R[@]}" "$1" | grep -qF "$2"; }
header_has() { curl -s "${R[@]}" -D - -o /dev/null "$1" | grep -qiF "$2"; }
cert_days() {
  local end; end=$(echo | openssl s_client -connect "${IP:-$DOMAIN}:443" -servername "$DOMAIN" 2>/dev/null | openssl x509 -noout -enddate | cut -d= -f2)
  [[ $end ]] && echo $(( ($(date -d "$end" +%s) - $(date +%s)) / 86400 ))
}

echo "Checking $B${IP:+ at $IP}"
days=$(cert_days)
check "certificate valid for $DOMAIN (${days:-?} days left)" test "${days:-0}" -gt 14
check "http redirects to https" header_has "http://$DOMAIN/" "location: https://$DOMAIN/"
check "Members app page" body_has "$B/" "AZAVClub"
check "SC app page" body_has "$B/sc/" "Steering Committee"
check "privacy page" code "$B/privacy.html" 200
check "QR code reader script" code "$B/vendor/jsQR-1.4.0.js" 200
check "app server answers" body_has "$B/api/me" '"signed_in": false'
check "not in maintenance" code "$B/api/me" 200
check "scanned card link opens My Card" header_has "$B/c/TEST-0000" "location: $B/members/#card"
check "hidden files refused" code "$B/.env" 403
check "HSTS header" header_has "$B/" "strict-transport-security"
if curl -s "${R[@]}" "$B/api/me" | grep -qF '"poc": true'; then
  check "test site kept out of search engines" header_has "$B/" "x-robots-tag: noindex"
fi
echo "$fails failed."
exit "$fails"
