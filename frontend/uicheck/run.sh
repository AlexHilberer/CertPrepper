#!/usr/bin/env bash
# Runs one browser check (with lib.js) in the Playwright image against http://localhost:5173; the backend must run with AUTH_MODE=local.
set -euo pipefail
cd "$(dirname "$0")/../.."
export COMPOSE_FILE=deployment/local/docker-compose.yml
script="${1:?usage: frontend/uicheck/run.sh <script name without .js, see frontend/uicheck/README.md>}"
# A throwaway user can be given as TEST_USER_USERNAME and TEST_USER_PASSWORD.
[ -n "${TEST_USER_USERNAME:-}" ] || source <(grep -E "^TEST_USER_(USERNAME|PASSWORD)=" deployment/local/.env | sed 's/^/export /')
if [ "$script" = admin ]; then
  docker compose exec -T backend python manage.py shell -c "
from exams.store import progress, users
from exams.store.records import User
users.save_user(User(id='local-uicheck-temp', username='uicheck-temp', display_name='UI Check Temp', role='user'))
progress.record_result('local-uicheck-temp', 'az-900', 1, 1, 1)"
fi
cid=$(docker create --network host -v "$PWD/frontend/public":/public:ro -w /work -e SHOT_DIR=/work -e U="$TEST_USER_USERNAME" -e P="$TEST_USER_PASSWORD" -e WIDTH="${WIDTH:-390}" -e THEME="${THEME:-light}" mcr.microsoft.com/playwright:v1.48.0-jammy sh -c "npm i playwright@1.48.0 >/dev/null 2>&1; node $script.js")
trap 'docker rm "$cid" >/dev/null' EXIT
docker cp "frontend/uicheck/$script.js" "$cid:/work/$script.js"
docker cp frontend/uicheck/lib.js "$cid:/work/lib.js"
status=0
docker start -a "$cid" || status=$?
if [ -n "${SHOTS_OUT:-}" ]; then mkdir -p "$SHOTS_OUT"; docker cp "$cid:/work/." "$SHOTS_OUT/" >/dev/null 2>&1 || true; fi
exit "$status"
