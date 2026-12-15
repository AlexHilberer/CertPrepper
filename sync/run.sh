#!/usr/bin/env bash
# Syncs the question bank and the people's data between this system and a second one (the peer); see README.md.
# Without SYNC_APPLY=1, or with --dry-run, it only reports what it would change.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
requested="${SYNC_APPLY-}"
[ -f "$here/.env" ] && { set -a; . "$here/.env"; set +a; }
[ -n "$requested" ] && SYNC_APPLY="$requested"
# The two commands run peer_sync inside each system; SYNC_LOCAL_CMD and SYNC_PEER_CMD replace them (the tests use stubs).
local_cmd="${SYNC_LOCAL_CMD:-docker compose -f $here/../deployment/local/docker-compose.yml exec -T backend python manage.py}"
# A ready PEER_IMAGE is pulled as it is; without one the image is built from the PEER_BACKEND folder.
peer_files="-f $here/docker-compose.yml"
[ -z "${PEER_IMAGE-}" ] && peer_files="$peer_files -f $here/docker-compose.build.yml"
peer_cmd="${SYNC_PEER_CMD:-docker compose $peer_files run --rm -T peer python manage.py}"
mount="${SYNC_MOUNT:-/sync-work}/run"
apply=0
[ "${SYNC_APPLY:-0}" = "1" ] && [ "${1:-}" != "--dry-run" ] && apply=1

mkdir -p "$here/work"
say() { echo "[$(date +%H:%M:%S)] $*"; }
exec 9>"$here/.lock"
flock -n 9 || { echo "Another sync run is active." >&2; exit 75; }

local_step() { # shellcheck disable=SC2086
  $local_cmd "$@"; }
peer_step() { # shellcheck disable=SC2086
  $peer_cmd "$@"; }
# The snapshots hold user data, so they are removed however the run ends.
trap 'local_step peer_sync clean "$mount" >/dev/null 2>&1 || true' EXIT

local_step peer_sync clean "$mount"
exclude=("--exclude" "${SYNC_EXCLUDE_USERS:-}")

if [ "$apply" -eq 1 ]; then
  say "Backing up both systems"
  local_step backup_data
  peer_step backup_data
fi

say "Exporting both systems"
local_step peer_sync export "$mount/local" "${exclude[@]}"
peer_step peer_sync export "$mount/peer" "${exclude[@]}"

say "Comparing"
local_step peer_sync plan "$mount/local" "$mount/peer" "$mount" "${exclude[@]}" --max-deletes "${SYNC_MAX_DELETES:-50}"

if [ "$apply" -ne 1 ]; then
  echo "Dry run: nothing was changed. Start with SYNC_APPLY=1 (and without --dry-run) to apply."
  exit 0
fi

say "Applying"
local_step peer_sync pack "$mount/plan.json" local "$mount/local" "$mount/pictures"
peer_step peer_sync pack "$mount/plan.json" peer "$mount/peer" "$mount/pictures"
local_step peer_sync apply "$mount/plan.json" local "$mount/local" "$mount/pictures"
peer_step peer_sync apply "$mount/plan.json" peer "$mount/peer" "$mount/pictures"
local_step peer_sync commit "$mount/plan.json"
say "Done."
