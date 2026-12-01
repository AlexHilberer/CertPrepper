#!/usr/bin/env bash
# Runs the helpers of deployment/azure/lib.sh against stub `az`, `curl` and `sleep` commands that record their arguments; nothing touches Azure.
set -euo pipefail
source "$(dirname "$0")/stubs.sh"

cat > "$work/bin/az" <<'STUB'
#!/usr/bin/env bash
echo "az $*" >> "$LOG"
case "$*" in "acr task show-run"*) echo Succeeded; exit 0 ;; "acr build"*) echo "WARNING: Queued a build with ID: cb1" >&2 ;; esac
for last; do :; done
set -- "$@" ; args=("$@"); for i in "${!args[@]}"; do [ "${args[$i]}" = --file ] && { [ -f "${args[$((i + 1))]}" ] || { echo "Unable to find ${args[$((i + 1))]}" >&2; exit 1; }; }; done
[ -d "$last" ] && (cd "$last" && find . -type f | sort | sed 's/^/ctx /' >> "$LOG")
exit 0
STUB
cat > "$work/bin/curl" <<'STUB'
#!/usr/bin/env bash
echo "curl $*" >> "$LOG"
printf '%s' "${CURL_BODY:-}"
STUB
use_stubs

expect() { grep -qxF -- "$1" "$LOG" || fail "missing log line: $1"; }
count() { grep -c -- "$1" "$LOG" || true; }

cd "$work/repo"
mkdir -p backend exporter deployment/azure/agents/import_agent deployment/azure
touch backend/a.py exporter/b.py deployment/azure/agents/import_agent/main.py deployment/azure/x.Dockerfile deployment/azure/agent.Dockerfile
output() { echo "myregistry"; }
tag=t1
source "$here/../lib.sh"
trap 'rm -rf "${tmp_dirs[@]}" "$work"' EXIT

# acr_build uploads only the named folders plus the Dockerfile
acr_build "certprepper-exporter:$tag" x.Dockerfile backend exporter
line="$(grep '^az acr build' "$LOG")"
case "$line" in *"--registry myregistry --image certprepper-exporter:t1 --file deploy/x.Dockerfile --no-wait ."*) ;; *) fail "unexpected acr build: $line" ;; esac
expect "ctx ./backend/a.py"; expect "ctx ./exporter/b.py"; expect "ctx ./deploy/x.Dockerfile"
[ "$(count '^ctx')" -eq 3 ] || fail "context holds more than backend, exporter and the Dockerfile"

# build args come after the double dash
: > "$LOG"
acr_build certprepper-agent:t1 agent.Dockerfile backend deployment/azure/agents -- --build-arg AGENT=import_agent
grep -q -- '--file deploy/agent.Dockerfile --build-arg AGENT=import_agent --no-wait .' "$LOG" || fail "build arg missing"
expect "ctx ./agents/import_agent/main.py"

# in_parallel runs every command and fails when one fails
: > "$LOG"
in_parallel 'echo a >> "$LOG"' 'echo b >> "$LOG"' || fail "in_parallel failed"
[ "$(count '^[ab]$')" -eq 2 ] || fail "in_parallel did not run both"
if in_parallel 'true' 'false' 'echo c >> "$LOG"'; then fail "in_parallel hid a failure"; fi
expect c

# a failed build is reported
: > "$LOG"
cp "$work/bin/az" "$work/az.orig"
cat > "$work/bin/az" <<'STUB'
#!/usr/bin/env bash
case "$*" in "acr build"*) echo "WARNING: Queued a build with ID: cb9" >&2 ;; "acr task show-run"*) echo Failed ;; esac
STUB
if acr_build certprepper-exporter:t1 x.Dockerfile backend 2>/dev/null; then fail "a failed build counted as built"; fi
cp "$work/az.orig" "$work/bin/az"

# poll: succeeds on the third try after two sleeps
: > "$LOG"
echo 0 > "$work/n"
third() { local n; n=$(($(cat "$work/n") + 1)); echo "$n" > "$work/n"; [ "$n" -ge 3 ]; }
poll 5 15 third || fail "poll did not succeed"
[ "$(count '^sleep 15$')" -eq 2 ] || fail "expected two sleeps"

# poll: gives up with status 1 after all tries
: > "$LOG"
status=0; poll 4 7 false || status=$?
[ "$status" -eq 1 ] || fail "expected status 1, got $status"
[ "$(count '^sleep 7$')" -eq 4 ] || fail "expected four sleeps"

# poll: a status above 1 stops at once and is passed on
: > "$LOG"
status=0; poll 4 7 bash -c 'exit 2' || status=$?
[ "$status" -eq 2 ] || fail "expected status 2, got $status"
[ "$(count '^sleep')" -eq 0 ] || fail "slept after an abort"

# page_has reads the page with curl and greps it
: > "$LOG"
CURL_BODY='{"status":"ok"}' page_has "https://site/api/health/" '"status":"ok"' || fail "pattern not found"
CURL_BODY='{"status":"down"}' page_has "https://site/api/health/" '"status":"ok"' && fail "wrong page accepted"
expect "curl -fsS https://site/api/health/"

# az through poll, as grant() in deploy.sh uses it
: > "$LOG"
poll 6 30 az role assignment create --role R --scope S >/dev/null
expect "az role assignment create --role R --scope S"

# poll: a polled command may set a variable called status (the agent version check does) without breaking the loop
: > "$LOG"
status=""; tried=0
sets_status() { tried=$((tried + 1)); status="active"; [ "$tried" -ge 2 ]; }
poll 5 1 sets_status || fail "poll broke when the command set a variable called status"
[ "$status" = "active" ] || fail "the command's status variable was lost"
[ "$tried" -eq 2 ] || fail "expected two tries, got $tried"

echo "all deployment/azure/lib.sh tests passed"
