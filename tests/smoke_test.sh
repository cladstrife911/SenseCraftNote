#!/usr/bin/env bash
# Read-only checks against a running instance. Sends no messages and changes nothing.
# Usage: tests/smoke_test.sh [base_url]   (default http://localhost:8042)
set -uo pipefail
BASE="${1:-http://localhost:8042}"
fails=0

check() {  # check <description> <expected> <actual>
  if [ "$2" = "$3" ]; then echo "PASS  $1"; else echo "FAIL  $1 (expected '$2', got '$3')"; fails=$((fails + 1)); fi
}
status() { curl -s -o /dev/null -w '%{http_code}' "$@"; }

check "health check"                         "ok"  "$(curl -s "$BASE/healthz")"
check "/ redirects to sign-in"               "302" "$(status "$BASE/")"
check "/login page"                          "200" "$(status "$BASE/login")"
check "/display is public"                   "200" "$(status "$BASE/display")"
check "/api/latest is public"                "200" "$(status "$BASE/api/latest")"
check "/api/latest has q, a, date, time, h"  "yes" "$(curl -s "$BASE/api/latest" | python3 -c \
  'import json,sys; d=json.load(sys.stdin); print("yes" if isinstance(d,list) and {"q","a","date","time","h"} <= d[0].keys() else "no")')"
check "posting without a password refused"   "401" "$(status -X POST -H 'Content-Type: application/json' -d '{"text":"x"}' "$BASE/api/messages")"
admin="$(status "$BASE/admin")"
case "$admin" in
  302) echo "PASS  /admin enabled (redirects to token sign-in)";;
  404) echo "INFO  /admin disabled (ADMIN_TOKEN not set)";;
  *)   echo "FAIL  /admin returned $admin"; fails=$((fails + 1));;
esac

echo
[ "$fails" -eq 0 ] && echo "All checks passed." || { echo "$fails check(s) failed."; exit 1; }
