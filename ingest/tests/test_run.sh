#!/usr/bin/env bash
# Checks ingest/run.sh against a stub backend: success empties the inbox, failure keeps the work, an empty inbox is a no-op.
set -uo pipefail

source_dir="$(cd "$(dirname "$0")/.." && pwd)"
failures=0
check() { if [ "$2" = "$3" ]; then echo "PASS  $1"; else echo "FAIL  $1 (got '$2', wanted '$3')"; failures=$((failures + 1)); fi; }

fresh() {
  root="$(mktemp -d)"
  mkdir -p "$root/ingest/inbox"
  touch "$root/ingest/inbox/.gitkeep"
  cp "$source_dir/run.sh" "$root/ingest/run.sh"
  printf '#!/usr/bin/env bash\necho "$@" >> "%s/calls"\nexit "${STUB_EXIT:-0}"\n' "$root" > "$root/stub"
  chmod +x "$root/stub"
  export INGEST_CMD="$root/stub" INGEST_MOUNT="$root/ingest"
}
run() { bash "$root/ingest/run.sh" > "$root/out" 2>&1; echo $?; }

fresh
check "an empty inbox is a no-op" "$(run)" 0
check "an empty inbox calls nothing" "$(test -e "$root/calls" && echo called || echo none)" none

fresh
mkdir -p "$root/ingest/inbox/acme/ac-1" "$root/ingest/inbox/.partial"
echo '{}' > "$root/ingest/inbox/acme/ac-1/exam.json"
check "success exits 0" "$(STUB_EXIT=0 run)" 0
check "success empties the inbox but keeps .gitkeep" "$(ls -A "$root/ingest/inbox" | tr '\n' ' ')" ".gitkeep .partial "
check "success removes the work folder" "$(ls -A "$root/ingest/work" | wc -l | tr -d ' ')" 0
check "the command gets the skip-known options" "$(grep -c -- '--skip-known --auto-approve' "$root/calls")" 1
check "the jobs belong to the system user" "$(grep -c -- '--admin system' "$root/calls")" 1
check "flawed questions are rejected, not left for a review" "$(grep -c -- '--auto-reject' "$root/calls")" 1

fresh
mkdir -p "$root/ingest/inbox/acme/ac-1"
echo '{}' > "$root/ingest/inbox/acme/ac-1/exam.json"
check "failure exits non-zero" "$(STUB_EXIT=1 run)" 1
check "failure keeps the packages in work" "$(find "$root/ingest/work" -name exam.json | wc -l | tr -d ' ')" 1
mkdir -p "$root/ingest/inbox/acme/ac-2"
echo '{}' > "$root/ingest/inbox/acme/ac-2/exam.json"
check "a failing batch does not stop the later ones" "$(STUB_EXIT=1 run)" 1
check "both batches are tried" "$(grep -c upload_packages "$root/calls")" 3
check "the retry processes the kept work" "$(STUB_EXIT=0 run)" 0
check "the retry clears the work" "$(ls -A "$root/ingest/work" | wc -l | tr -d ' ')" 0

fresh
mkdir -p "$root/ingest/inbox/acme/ac-1"
check "bank mode exits 0" "$(bash "$root/ingest/run.sh" --bank > "$root/out" 2>&1; echo $?)" 0
check "bank mode reads the bank folder with no-match" "$(grep -c -- '/data --skip-known --auto-approve --no-match' "$root/calls")" 1
check "bank mode imports as the system user too" "$(grep -c -- '--no-match --max-parallel 3 --admin system' "$root/calls")" 1
check "bank mode leaves the inbox alone" "$(ls -A "$root/ingest/inbox/acme" | tr -d '\n')" "ac-1"

fresh
mkdir -p "$root/ingest/inbox/acme"
( exec 9>"$root/ingest/.lock"; flock -n 9; sleep 3 ) &
sleep 0.5
check "a second run is refused while one is active" "$(run)" 75
wait

exit "$failures"
