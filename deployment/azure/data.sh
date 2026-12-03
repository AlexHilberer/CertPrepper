# Manage commands in the importer job and the backup steps built on them; sourced by deploy.sh and its tests, expects `output`, `terraform`, `tag` and the helpers of lib.sh.

# The maintenance image runs manage commands in Azure (report, backup_data, restore_data); the question bank is not part of it.
build_importer() { acr_build certprepper-importer:import importer.Dockerfile backend && IMPORTER_BUILT=1; }

run_import_job() {
  local group job execution state
  group="$(output resource_group_name)"
  job="$(output importer_job_name)"
  execution="$(az containerapp job start --resource-group "$group" --name "$job" "$@" --query name -o tsv)"
  test -n "$execution" || { echo "The import job did not return an execution name" >&2; return 1; }
  job_finished() {
    state="$(az containerapp job execution show --resource-group "$group" --name "$job" --job-execution-name "$execution" --query properties.status -o tsv)"
    case "$state" in
      Succeeded) echo "Job completed: $execution" ;;
      Failed|Stopped|Degraded) echo "Job $state: $execution" >&2; return 2 ;;
      *) return 1 ;;
    esac
  }
  poll 480 15 job_finished || { [ $? -ne 1 ] || echo "Job $execution did not finish within two hours" >&2; return 1; }
}

# Runs a manage.py command in the importer image; an override needs the image and replaces the job's environment, so both are passed on.
run_manage_command() {
  local group job image env
  group="$(output resource_group_name)"
  job="$(output importer_job_name)"
  image="$(az containerapp job show --resource-group "$group" --name "$job" --query 'properties.template.containers[0].image' -o tsv)"
  env="$(az containerapp job show --resource-group "$group" --name "$job" --query "properties.template.containers[0].env[].join('=', [name, secretRef && join('', ['secretref:', secretRef]) || value])" -o tsv | tr '\n' ' ')"
  # shellcheck disable=SC2086
  # Workaround: az passes no argument that starts with a dash, so the flags travel in MANAGE_ARGS to run_manage.sh. See deployment/azure/README.md
  run_import_job --container-name importer --image "$image" --env-vars $env "MANAGE_ARGS=$*" --command sh --args run_manage.sh
}

# A backup, then a complete read-back of the newest one (nothing written); any failure is a failure of the snapshot.
snapshot() {
  build_importer && run_manage_command backup_data && run_manage_command restore_data --verify \
    || { echo "SNAPSHOT FAILED: the backup was not written or does not read back completely." >&2; return 1; }
  echo "Snapshot verified."
}

# Takes a snapshot before a change when a deployment exists; SKIP_SNAPSHOT=1 skips it and a failure stops the change.
snapshot_before_change() {
  [ -z "${SKIP_SNAPSHOT:-}" ] || return 0
  $terraform state list 2>/dev/null | grep -qx azurerm_container_app_job.importer || return 0
  echo "Taking a snapshot before changing anything (SKIP_SNAPSHOT=1 skips it)."
  snapshot || { echo "Nothing was changed. Fix the backup, or rerun with SKIP_SNAPSHOT=1." >&2; exit 1; }
}

# migrate_layout: brings the stored rows to the layout the code reads fastest (the user name column and the question content hashes the PDF fingerprints read); safe to repeat, and the code gives the same answers before it ran.
migrate_layout() {
  [ -n "${IMPORTER_BUILT:-}" ] || build_importer
  run_manage_command index_users
  run_manage_command index_content_hashes
}

# restore_check [stamp]: reads the latest or the named backup completely without writing.
restore_check() {
  build_importer && run_manage_command restore_data --verify ${1:+--backup "$1"}
}

# manage_local args...: runs manage.py in backend/ on the owner's machine, which needs the blob, queue and table data roles.
manage_local() {
  local python="${PYTHON:-python3}"
  export STORAGE_ACCOUNT_NAME="${STORAGE_ACCOUNT_NAME:-$(output storage_account_name)}"
  if ! "$python" -c 'import django' 2>/dev/null; then
    echo "Python with the backend requirements is needed here. In a virtualenv with backend/requirements.txt installed, run:" >&2
    echo "  (cd backend && STORAGE_ACCOUNT_NAME=$STORAGE_ACCOUNT_NAME python manage.py $*)" >&2
    return 2
  fi
  (cd backend && "$python" manage.py "$@")
}

# bank_export [dir] [export_packages args...]: writes the question bank as packages from the owner's machine; export_packages writes to a local folder only, so there is no job-side export.
bank_export() {
  local dir="${1:-exam_questions_backup}"
  [ $# -eq 0 ] || shift
  mkdir -p "$dir"
  dir="$(cd "$dir" && pwd)"
  manage_local export_packages "$dir" "$@"
}

# A deployment is fresh when the state has no importer job yet (checked before the apply).
deployment_is_fresh() { ! $terraform state list 2>/dev/null | grep -qx azurerm_container_app_job.importer; }

# bank_choice default: sets `bank` from BANK (or the default) and says what will happen with the question bank.
bank_choice() {
  bank="${BANK:-${1:-none}}"
  case "$bank" in
    latest) echo "Question bank: the newest backup in $(output backup_location) is restored into the instance after the deployment." ;;
    none) echo "Question bank: none; the data is left as it is." ;;
    packages:?*) echo "Question bank: the packages in ${bank#packages:} are uploaded from this machine after the deployment." ;;
    *)
      [[ "$bank" =~ ^[0-9]{8}T[0-9]{6}Z$ ]] || { echo "BANK must be latest, a backup name like 20261103T020000Z, packages:<dir> or none (got '$bank')" >&2; return 2; }
      echo "Question bank: backup $bank of $(output backup_location) is restored into the instance after the deployment." ;;
  esac
}

# load_bank [restore_data args...]: puts the question bank chosen by bank_choice into the deployed instance; restore_data refuses a system that holds data unless --overwrite is passed; the backups are the `certprepper-<stamp>.zip` blobs found by listing the container.
load_bank() {
  local location archives name="$bank" dir
  case "$bank" in
    none) return 0 ;;
    packages:*)
      dir="${bank#packages:}"
      [ -d "$dir" ] || { echo "BANK package folder $dir does not exist" >&2; return 1; }
      dir="$(cd "$dir" && pwd)"
      manage_local upload_packages "$dir" --auto-approve --no-match --max-parallel 3
      return ;;
  esac
  location="$(output backup_location)"
  archives="$(az storage blob list --auth-mode login --account-name "${location%%/*}" --container-name "${location#*/}" --prefix certprepper- --query "[?ends_with(name, '.zip')].name" -o tsv | sort)"
  if [ "$name" = latest ]; then
    [ -n "$archives" ] || { echo "No backup in $location. Nothing was restored; the instance is empty. Load the bank with BANK=packages:<dir>." >&2; return 0; }
    run_manage_command restore_data "$@"
  else
    grep -qx "certprepper-$name.zip" <<< "$archives" || { echo "Backup $name does not exist in $location." >&2; return 1; }
    run_manage_command restore_data --backup "$name" "$@"
  fi
}
