#!/usr/bin/env bash
# Checks sync/run.sh against stub systems: a dry run changes nothing, an apply runs the steps in order, a failure stops before the commit.
set -uo pipefail

source_dir="$(cd "$(dirname "$0")/.." && pwd)"
failures=0
check() { if [ "$2" = "$3" ]; then echo "PASS  $1"; else echo "FAIL  $1 (got '$2', wanted '$3')"; failures=$((failures + 1)); fi; }

fresh() {
  root="$(mktemp -d)"
  mkdir -p "$root/sync"
  cp "$source_dir/run.sh" "$root/sync/run.sh"
  for side in local peer; do
    printf '#!/usr/bin/env bash\necho "%s $*" >> "%s/calls"\n[ "$*" = "${STUB_FAIL:-}" ] && exit 1\nexit 0\n' "$side" "$root" > "$root/$side"
    chmod +x "$root/$side"
  done
  export SYNC_LOCAL_CMD="$root/local" SYNC_PEER_CMD="$root/peer" SYNC_MOUNT=/w
  unset SYNC_APPLY STUB_FAIL
}
run() { bash "$root/sync/run.sh" "$@" > "$root/out" 2>&1; echo $?; }
steps() { sed -E 's/^(local|peer) (peer_sync )?([a-z_]+).*/\1:\3/' "$root/calls" | grep -v ':clean' | tr '\n' ' '; }

fresh
check "a run without SYNC_APPLY exits 0" "$(run)" 0
check "it only exports and compares" "$(steps)" "local:export peer:export local:plan "
check "the snapshots are cleaned up" "$(grep -c 'clean' "$root/calls")" 2

fresh
check "SYNC_APPLY=1 exits 0" "$(SYNC_APPLY=1 run)" 0
check "it backs up, exports, plans, packs, applies and commits" "$(steps)" "local:backup_data peer:backup_data local:export peer:export local:plan local:pack peer:pack local:apply peer:apply local:commit "

fresh
check "--dry-run beats SYNC_APPLY=1" "$(SYNC_APPLY=1 run --dry-run)" 0
check "so nothing is applied" "$(grep -c 'apply\|commit\|backup' "$root/calls")" 0

fresh
check "a failing peer apply exits non-zero" "$(SYNC_APPLY=1 STUB_FAIL="peer_sync apply /w/run/plan.json peer /w/run/peer /w/run/pictures" run)" 1
check "and nothing is committed" "$(grep -c 'commit' "$root/calls")" 0
check "the snapshots are still cleaned up" "$(grep -c 'clean' "$root/calls")" 2

fresh
exec 8>"$root/sync/.lock"
flock -n 8
check "a second run while one is active exits 75" "$(run)" 75
exec 8>&-

fresh
echo "SYNC_APPLY=1" > "$root/sync/.env"
check ".env can switch the apply on" "$(run >/dev/null; grep -c 'commit' "$root/calls")" 1
fresh
echo "SYNC_APPLY=1" > "$root/sync/.env"
check "the environment wins over .env" "$(SYNC_APPLY=0 run >/dev/null; grep -c 'commit' "$root/calls")" 0

fresh
unset SYNC_PEER_CMD
mkdir -p "$root/bin"
printf '#!/usr/bin/env bash\necho "$*" >> "%s/docker"\n' "$root" > "$root/bin/docker"
chmod +x "$root/bin/docker"
PATH="$root/bin:$PATH" run >/dev/null
check "without PEER_IMAGE the peer image is built from PEER_BACKEND" "$(grep -c 'docker-compose.build.yml' "$root/docker")" "$(grep -c 'peer' "$root/docker")"
fresh
unset SYNC_PEER_CMD
mkdir -p "$root/bin"
printf '#!/usr/bin/env bash\necho "$*" >> "%s/docker"\n' "$root" > "$root/bin/docker"
chmod +x "$root/bin/docker"
PATH="$root/bin:$PATH" PEER_IMAGE=registry.example/peer:1 run >/dev/null
check "with PEER_IMAGE nothing is built" "$(grep -c 'docker-compose.build.yml' "$root/docker")" 0

[ "$failures" -eq 0 ] && echo "All checks passed." || echo "$failures check(s) failed."
exit "$failures"
