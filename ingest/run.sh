#!/usr/bin/env bash
# Imports every package in ingest/inbox that the question bank does not hold yet and empties the inbox afterwards.
# `run.sh --bank` loads the whole bank folder (exam_questions) the same way for a fresh system; nothing is moved or deleted.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
inbox="$here/inbox"
work="$here/work"
mount="${INGEST_MOUNT:-/ingest}"
# The jobs belong to this user, so the import does not run as a person.
admin="${INGEST_ADMIN:-system}"
# The backend runs inside the compose stack; INGEST_CMD replaces this prefix (the tests use a stub).
command_prefix="${INGEST_CMD:-docker compose -f $here/../deployment/local/docker-compose.yml exec -T backend python manage.py}"

mkdir -p "$inbox" "$work"
exec 9>"$here/.lock"
flock -n 9 || { echo "Another ingest run is active." >&2; exit 75; }

if [ "${1:-}" = "--bank" ]; then
  # shellcheck disable=SC2086
  exec $command_prefix upload_packages "${INGEST_BANK:-/data}" --skip-known --auto-approve --no-match --max-parallel 3 --admin "$admin" --auto-reject
fi

# Moving the packages first keeps files that arrive during the run for the next one.
shopt -s nullglob
entries=()
while IFS= read -r -d '' entry; do entries+=("$entry"); done < <(find "$inbox" -mindepth 1 -maxdepth 1 ! -name '.*' -print0)
if [ "${#entries[@]}" -gt 0 ]; then
  batch="$work/$(date +%Y%m%d-%H%M%S)-$$"
  mkdir "$batch"
  mv -- "${entries[@]}" "$batch/"
fi

batches=("$work"/*/)
if [ "${#batches[@]}" -eq 0 ]; then
  echo "Nothing to import."
  exit 0
fi

# A batch that failed earlier stays in work/ and is tried again first.
status=0
for batch in "${batches[@]}"; do
  batch="${batch%/}"
  echo "Importing $(basename "$batch")"
  # shellcheck disable=SC2086
  if $command_prefix upload_packages "$mount/work/$(basename "$batch")" --skip-known --auto-approve --max-parallel 3 --admin "$admin" --auto-reject; then
    rm -rf -- "${work:?}/$(basename "$batch")"
  else
    echo "Kept $(basename "$batch") for the next run." >&2
    status=1
  fi
done
[ "$status" -eq 0 ] && echo "Done."
exit "$status"
