#!/usr/bin/env bash
# Runs the job and backup steps of deployment/azure/data.sh against stub `az`, `terraform`, `python3` and `sleep` commands that record their arguments; nothing touches Azure.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir "$work/bin" "$work/repo"
export LOG="$work/log"
: > "$LOG"

cat > "$work/bin/az" <<'STUB'
#!/usr/bin/env bash
echo "az $*" >> "$LOG"
case "$*" in
  "acr build"*) echo "WARNING: Queued a build with ID: cb1" >&2 ;;
  "acr task show-run"*) echo Succeeded ;;
  "storage blob list"*)
    # ARCHIVES (newline separated blob names) is what the container holds
    printf '%s\n' ${ARCHIVES-certprepper-20261103T020000Z.zip} ;;
  "containerapp job start"*) echo exec1 ;;
  "containerapp job execution show"*)
    # FAIL_ON names the command whose execution fails (its MANAGE_ARGS shows in the start line)
    if [ -n "${FAIL_ON:-}" ] && grep "containerapp job start" "$LOG" | tail -1 | grep -q -- "MANAGE_ARGS=$FAIL_ON"; then echo Failed; else echo Succeeded; fi ;;
  "containerapp job show"*"containers[0].image"*) echo "reg/importer:import" ;;
  "containerapp job show"*) echo "A=1 B=secretref:s" ;;
esac
STUB
cat > "$work/bin/terraform" <<'STUB'
#!/usr/bin/env bash
echo "terraform $*" >> "$LOG"
[ "${*: -2}" = "state list" ] && printf '%s\n' ${STATE:-}
exit 0
STUB
cat > "$work/bin/python3" <<'STUB'
#!/usr/bin/env bash
echo "python3 $*" >> "$LOG"
[ "${NO_DJANGO:-}" = 1 ] && [ "$1" = -c ] && exit 1
exit 0
STUB
cat > "$work/bin/sleep" <<'STUB'
#!/usr/bin/env bash
STUB
chmod +x "$work/bin/"*
export PATH="$work/bin:$PATH"

fail() { echo "FAIL: $*" >&2; echo "--- log" >&2; cat "$LOG" >&2; exit 1; }
starts() { grep "^az containerapp job start" "$LOG" | sed 's/.*MANAGE_ARGS=\(.*\) --command sh.*/\1/'; }

cd "$work/repo"
mkdir -p backend deployment/azure
touch deployment/azure/importer.Dockerfile backend/a.py
output() { echo "out-$1"; }
terraform="terraform -chdir=x"
tag=t1
source "$here/../lib.sh"
source "$here/../data.sh"
trap 'rm -rf "${tmp_dirs[@]}" "$work"' EXIT

# a manage command passes image, environment and its flags through MANAGE_ARGS
run_manage_command restore_data --verify --backup S1 >/dev/null
grep -q -- '--container-name importer --image reg/importer:import --env-vars A=1 B=secretref:s MANAGE_ARGS=restore_data --verify --backup S1 --command sh --args run_manage.sh' "$LOG" || fail "manage command arguments"

# snapshot: build, backup, then verify of the newest backup, in that order
: > "$LOG"
snapshot >/dev/null
[ "$(starts | tr '\n' '|')" = "backup_data|restore_data --verify|" ] || fail "snapshot order: $(starts)"
grep -q "^az acr build" "$LOG" || fail "snapshot did not build the importer image"

# snapshot: a failing verify fails the snapshot loudly
: > "$LOG"
status=0; FAIL_ON=restore_data snapshot 2>"$work/err" >/dev/null || status=$?
[ "$status" -ne 0 ] || fail "failed verify did not fail the snapshot"
grep -q "SNAPSHOT FAILED" "$work/err" || fail "no loud message"

# a failing backup never reaches the verify
: > "$LOG"
status=0; FAIL_ON=backup_data snapshot 2>/dev/null >/dev/null || status=$?
[ "$status" -ne 0 ] || fail "failed backup did not fail the snapshot"
[ "$(starts | tr '\n' '|')" = "backup_data|" ] || fail "verify ran after a failed backup"

# snapshot_before_change: silent on a first deployment, skipped by SKIP_SNAPSHOT, otherwise runs
: > "$LOG"; STATE="azurerm_container_registry.main" snapshot_before_change
[ -z "$(starts)" ] || fail "first deployment took a snapshot"
: > "$LOG"; STATE="azurerm_container_app_job.importer" SKIP_SNAPSHOT=1 snapshot_before_change
[ -z "$(starts)" ] || fail "SKIP_SNAPSHOT=1 did not skip"
: > "$LOG"; STATE="azurerm_container_app_job.importer" snapshot_before_change >/dev/null
[ "$(starts | tr '\n' '|')" = "backup_data|restore_data --verify|" ] || fail "existing deployment took no snapshot"

# a failed snapshot stops the change, unless skipped
status=0; (STATE="azurerm_container_app_job.importer" FAIL_ON=backup_data snapshot_before_change) 2>/dev/null >/dev/null || status=$?
[ "$status" -ne 0 ] || fail "failed snapshot did not stop the change"

# restore_check: latest, or the named backup
: > "$LOG"; restore_check >/dev/null
[ "$(starts)" = "restore_data --verify" ] || fail "restore_check latest: $(starts)"
: > "$LOG"; restore_check 20261103T020000Z >/dev/null
[ "$(starts)" = "restore_data --verify --backup 20261103T020000Z" ] || fail "restore_check stamp: $(starts)"

# bank_export: runs export_packages in backend with the account from Terraform
: > "$LOG"; bank_export out_dir --zip
grep -q "^python3 manage.py export_packages $work/repo/out_dir --zip" "$LOG" || fail "export_packages call"
[ "$STORAGE_ACCOUNT_NAME" = out-storage_account_name ] || fail "account name not taken from Terraform"

# bank_export: without Django it prints the command and fails
status=0; NO_DJANGO=1 bank_export 2>"$work/err" || status=$?
[ "$status" -eq 2 ] && grep -q "manage.py export_packages" "$work/err" || fail "no hint without Django"

# a fresh deployment is one without an importer job in the state
STATE="azurerm_container_registry.main" deployment_is_fresh || fail "registry only was not fresh"
STATE="azurerm_container_app_job.importer" deployment_is_fresh && fail "existing deployment was fresh"

# bank_choice: the default applies when BANK is unset, BANK wins, bad values fail
unset BANK
bank_choice latest >/dev/null; [ "$bank" = latest ] || fail "default latest"
bank_choice >/dev/null; [ "$bank" = none ] || fail "default none"
BANK=none bank_choice latest >/dev/null; [ "$bank" = none ] || fail "BANK did not win"
bank_choice latest | grep -q "out-backup_location" || fail "plan does not name the backup location"
BANK=20261103T020000Z bank_choice >/dev/null; [ "$bank" = 20261103T020000Z ] || fail "stamp"
BANK=packages:/p bank_choice >/dev/null; [ "$bank" = packages:/p ] || fail "packages"
status=0; BANK=yesterday bank_choice 2>"$work/err" >/dev/null || status=$?
[ "$status" -eq 2 ] && grep -q "BANK must be" "$work/err" || fail "bad BANK accepted"

# load_bank latest: restores the newest archive found by listing, no overwrite flag
: > "$LOG"; bank=latest load_bank >/dev/null
[ "$(starts)" = "restore_data" ] || fail "latest restore: $(starts)"
grep -q "storage blob list .*--account-name out-backup_location.*--prefix certprepper-" "$LOG" || fail "container not listed: $(grep 'blob list' "$LOG")"
grep -q -- "--overwrite" "$LOG" && fail "overwrite passed by default"
grep -q "latest.json\|manifest.json" "$LOG" && fail "old layout still referenced"

# load_bank latest with several archives and other blobs: restores, never asks for a stamp
: > "$LOG"; ARCHIVES="notes.txt certprepper-20261101T020000Z.zip certprepper-20261108T020000Z.zip certprepper-x.tmp" bank=latest load_bank >/dev/null
[ "$(starts)" = "restore_data" ] || fail "latest of several: $(starts)"

# load_bank latest with no archive: skips with a message, succeeds, restores nothing
: > "$LOG"; ARCHIVES="" bank=latest load_bank 2>"$work/err" >/dev/null || fail "no archive failed"
[ -z "$(starts)" ] && grep -q "No backup in" "$work/err" || fail "no archive was not skipped clearly"

# load_bank stamp: restores that archive; a missing one (also when others exist) fails
: > "$LOG"; bank=20261103T020000Z load_bank >/dev/null
[ "$(starts)" = "restore_data --backup 20261103T020000Z" ] || fail "stamp restore: $(starts)"
for held in "" "certprepper-20261101T020000Z.zip"; do
  : > "$LOG"; status=0; ARCHIVES="$held" bank=20261103T020000Z load_bank 2>"$work/err" >/dev/null || status=$?
  [ "$status" -ne 0 ] && grep -q "Backup 20261103T020000Z does not exist" "$work/err" || fail "missing named backup: $status"
  [ -z "$(starts)" ] || fail "missing named backup was restored"
done

# load_bank passes extra restore_data arguments on (an explicit --overwrite)
: > "$LOG"; bank=latest load_bank --overwrite >/dev/null
[ "$(starts)" = "restore_data --overwrite" ] || fail "extra args: $(starts)"

# load_bank none: nothing runs
: > "$LOG"; bank=none load_bank
[ ! -s "$LOG" ] || fail "BANK=none ran something"

# load_bank packages: upload_packages from this machine, folder must exist
mkdir pk; : > "$LOG"; bank=packages:pk load_bank
grep -q "^python3 manage.py upload_packages $work/repo/pk --auto-approve --no-match --max-parallel 3" "$LOG" || fail "upload_packages call"
[ -z "$(starts)" ] || fail "packages ran a job"
status=0; bank=packages:nope load_bank 2>/dev/null || status=$?
[ "$status" -ne 0 ] || fail "missing package folder accepted"

# migrate_layout: builds the importer image unless it was just built, then runs index_users once; a failure fails it
: > "$LOG"; IMPORTER_BUILT= migrate_layout >/dev/null
[ "$(starts)" = "index_users" ] || fail "migrate_layout: $(starts)"
grep -q "^az acr build" "$LOG" || fail "migrate_layout did not build the importer image"
: > "$LOG"; IMPORTER_BUILT=1 migrate_layout >/dev/null
grep -q "^az acr build" "$LOG" && fail "migrate_layout built the image again"
status=0; FAIL_ON=index_users migrate_layout >/dev/null 2>&1 || status=$?
[ "$status" -ne 0 ] || fail "a failed index_users did not fail migrate_layout"

echo "all deployment/azure/data.sh tests passed"
