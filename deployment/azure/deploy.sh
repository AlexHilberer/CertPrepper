#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."

test -f deployment/azure/.env || { echo "Copy deployment/azure/.env.example to deployment/azure/.env and fill in the ENTRA_* values first" >&2; exit 2; }
set -a; source deployment/azure/.env; set +a
for name in ENTRA_TENANT_ID ENTRA_BACKEND_CLIENT_ID ENTRA_BACKEND_CLIENT_SECRET; do
  test -n "${!name:-}" || { echo "$name is not set in deployment/azure/.env" >&2; exit 2; }
done
export ARM_SUBSCRIPTION_ID="${ARM_SUBSCRIPTION_ID:-$(az account show --query id -o tsv)}"
export TF_VAR_entra_client_id="$ENTRA_BACKEND_CLIENT_ID"
export TF_VAR_entra_client_secret="$ENTRA_BACKEND_CLIENT_SECRET"
export TF_VAR_entra_tenant_id="$ENTRA_TENANT_ID"
# MODEL_PROVIDER is foundry (default: the Foundry resource of this deployment) or external (any OpenAI-compatible provider, set by the MODEL_* values below).
export TF_VAR_model_provider="${MODEL_PROVIDER:-foundry}"
if [ "$TF_VAR_model_provider" = external ]; then
  # Each use (PDF, ASSISTANT, EMBEDDINGS) needs an endpoint and a key: its own MODEL_<USE>_ENDPOINT / MODEL_<USE>_API_KEY or the global MODEL_ENDPOINT / MODEL_API_KEY.
  for use in PDF ASSISTANT EMBEDDINGS; do
    for field in ENDPOINT API_KEY; do
      own="MODEL_${use}_${field}"; global="MODEL_${field}"
      test -n "${!own:-}" || test -n "${!global:-}" || { echo "Set $own or $global in deployment/azure/.env (needed for MODEL_PROVIDER=external)" >&2; exit 2; }
    done
  done
  test -n "${MODEL_EMBEDDINGS_DEPLOYMENT:-}" || { echo "MODEL_EMBEDDINGS_DEPLOYMENT is not set in deployment/azure/.env (needed for MODEL_PROVIDER=external)" >&2; exit 2; }
  test -n "${MODEL_NAME:-}" || { test -n "${MODEL_PDF_DEPLOYMENT:-}" && test -n "${MODEL_ASSISTANT_DEPLOYMENT:-}"; } || { echo "Set MODEL_NAME, or both MODEL_PDF_DEPLOYMENT and MODEL_ASSISTANT_DEPLOYMENT, in deployment/azure/.env" >&2; exit 2; }
  export TF_VAR_model_endpoint="${MODEL_ENDPOINT:-}" TF_VAR_model_name="${MODEL_NAME:-}" TF_VAR_model_embeddings_name="$MODEL_EMBEDDINGS_DEPLOYMENT" TF_VAR_model_api_key="${MODEL_API_KEY:-}"
  export TF_VAR_model_pdf_name="${MODEL_PDF_DEPLOYMENT:-}" TF_VAR_model_assistant_name="${MODEL_ASSISTANT_DEPLOYMENT:-}"
  export TF_VAR_model_pdf_endpoint="${MODEL_PDF_ENDPOINT:-}" TF_VAR_model_assistant_endpoint="${MODEL_ASSISTANT_ENDPOINT:-}" TF_VAR_model_embeddings_endpoint="${MODEL_EMBEDDINGS_ENDPOINT:-}"
  export TF_VAR_model_pdf_api_key="${MODEL_PDF_API_KEY:-}" TF_VAR_model_assistant_api_key="${MODEL_ASSISTANT_API_KEY:-}" TF_VAR_model_embeddings_api_key="${MODEL_EMBEDDINGS_API_KEY:-}"
fi
terraform="terraform -chdir=deployment/azure/terraform"
approve="${AUTO_APPROVE:+-auto-approve}"
tag="${IMAGE_TAG:-$(date +%Y%m%d%H%M%S)}"
output() { $terraform output -raw "$1"; }
source deployment/azure/lib.sh
source deployment/azure/data.sh

# BANK picks the question bank: latest (default for a fresh deployment and for redeploy), a backup name, packages:<dir> or none (default for an existing deployment); BANK_ARGS go to restore_data.
up() {
  local fresh=""
  $terraform init -input=false >/dev/null
  deployment_is_fresh && fresh=1
  bank_choice "${fresh:+latest}" || exit 2
  snapshot_before_change
  # A first deployment needs the registry before the images, and the images before the apps that run them.
  if ! $terraform state list 2>/dev/null | grep -qx azurerm_container_registry.main; then
    $terraform apply -target=azurerm_container_registry.main $approve
  fi
  local registry; registry="$(output registry_name)"
  # The snapshot has just built the importer image from the same code.
  local importer_step=build_importer
  [ -z "${IMPORTER_BUILT:-}" ] || importer_step=true
  local verify_step=true
  # Without Foundry the verifier runs on a queue-triggered job from the agent image.
  [ "$TF_VAR_model_provider" != external ] || verify_step='acr_build certprepper-verify-agent:verify agent.Dockerfile backend deployment/azure/agents -- --build-arg AGENT=verify_agent'
  in_parallel \
    'acr_build "certprepper-exporter:$tag" exporter.Dockerfile backend exporter' \
    'acr_build "certprepper-mcp:$tag" mcp.Dockerfile backend' \
    "$importer_step" \
    "$verify_step"
  TF_VAR_image_tag="$tag" $terraform apply $approve
  drop_stray_webjobs_setting
  prune_images "$registry"
  static
  load_bank ${BANK_ARGS[@]+"${BANK_ARGS[@]}"}
  migrate_layout
}

# Workaround: an apply or deployment can leave an AzureWebJobsStorage connection string with an empty key that overrides the identity settings and silences every queue trigger. See deployment/azure/README.md
drop_stray_webjobs_setting() {
  az functionapp config appsettings delete --resource-group "$(output resource_group_name)" --name "$(output function_app_name)" --setting-names AzureWebJobsStorage >/dev/null
}

# A Basic registry has no retention policy, so keep only the three newest exporter tags.
prune_images() {
  local old tag_name
  old="$(az acr repository show-tags --name "$1" --repository certprepper-exporter --orderby time_desc --query '[3:]' -o tsv)"
  for tag_name in $old; do
    az acr repository delete --name "$1" --image "certprepper-exporter:$tag_name" --yes
    az acr repository delete --name "$1" --image "certprepper-mcp:$tag_name" --yes || true
  done
}

api() {
  local work build_id site attempt
  make_tmp; work="$TMP"
  build_id="$(date +%Y%m%d%H%M%S)"
  site="$(output site_url)"
  cp -r backend "$work/backend"
  echo "BUILD_ID = \"$build_id\"" > "$work/backend/exams/build_info.py"
  (cd "$work/backend" && zip -qr "$work/api.zip" . -x '*.pyc' '*/__pycache__/*' 'exams/tests/*')
  drop_stray_webjobs_setting
  # An upload sometimes never goes live; uploading the same package again fixes it, so the live build id decides.
  for attempt in 1 2 3; do
    # The CLI's own follow-up health check needs a host key and can fail even though the package was deployed.
    az functionapp deployment source config-zip --resource-group "$(output resource_group_name)" --name "$(output function_app_name)" --src "$work/api.zip" --build-remote true \
      || echo "The CLI could not confirm the deployment itself; checking the live build next." >&2
    if poll 24 15 page_has "$site/api/health/" "\"build\":\"$build_id\""; then
      echo "The Function is running build $build_id."
      return
    fi
    echo "Build $build_id is not live after attempt $attempt." >&2
  done
  echo "The Function did not switch to build $build_id." >&2
  return 1
}

frontend() {
  npm ci --prefix frontend
  # The remote site is Previsionz unless CERTPREPPER_REMOTE_BRAND=generic; a VITE_BRAND from the shell is ignored on purpose, because the build default is generic.
  VITE_BRAND="${CERTPREPPER_REMOTE_BRAND:-previsionz}" VITE_APPINSIGHTS_CONNECTION_STRING="$(output appinsights_connection_string 2>/dev/null || true)" npm run build --prefix frontend
  sed -i "s/__ENTRA_TENANT_ID__/$ENTRA_TENANT_ID/" frontend/dist/staticwebapp.config.json
  SWA_CLI_DEPLOYMENT_TOKEN="$(output static_web_deployment_token)" frontend/node_modules/.bin/swa deploy frontend/dist --env production
  local url; url="$(output site_url)"
  site_ready() { page_has "$url/" '<title>CertPrepper</title>' && page_has "$url/api/health/" '"status":"ok"'; }
  if poll 30 15 site_ready; then
    echo "Static Web App and Function API are ready: $url"
    return
  fi
  echo "Static Web App or Function API did not become ready: $url" >&2
  return 1
}

static() { api; frontend; }

# Builds an agent image (import or verify), creates or updates its hosted agent, gives its identity access and prints its Responses URL.
deploy_agent() {
  local kind="$1" agent_dir name image registry account project base principal client storage foundry url status version
  case "$kind" in
    import) agent_dir=import_agent; name=certprepper-import; image=certprepper-agent ;;
    verify) agent_dir=verify_agent; name=certprepper-verify; image=certprepper-verify-agent ;;
    *) echo "Unknown agent $kind (import or verify)" >&2; return 2 ;;
  esac
  registry="$(output registry_name)"
  account="$(output foundry_account_name)"; project="$(output foundry_project_name)"
  base="https://$account.services.ai.azure.com/api/projects/$project"
  acr_build "$image:$tag" agent.Dockerfile backend deployment/azure/agents -- --build-arg "AGENT=$agent_dir"
  agent_call() { az rest --resource https://ai.azure.com --url "$base/$2?api-version=v1" --method "$1" "${@:3}"; }
  agent_body() {
    CLIENT="${1:-}" IMAGE="$registry.azurecr.io/$image:$tag" ENVIRONMENT="$(output agent_environment)" python3 -c '
import json, os
env = json.loads(os.environ["ENVIRONMENT"])
if os.environ["CLIENT"]:
    env["AZURE_CLIENT_ID"] = os.environ["CLIENT"]
print(json.dumps({"definition": {"kind": "hosted", "container_configuration": {"image": os.environ["IMAGE"]}, "cpu": "1", "memory": "2Gi", "protocol_versions": [{"protocol": "responses", "version": "2.0.0"}], "environment_variables": env}}))'
  }
  if ! agent_call GET "agents/$name" >/dev/null 2>&1; then
    agent_call POST agents --body "$(agent_body | python3 -c 'import json,sys; d=json.load(sys.stdin); d["name"]="'"$name"'"; print(json.dumps(d))')" >/dev/null
  fi
  agent_principal() {
    principal="$(agent_call GET "agents/$name" --query instance_identity.principal_id -o tsv 2>/dev/null || true)"
    [ -n "$principal" ] && [ "$principal" != "None" ]
  }
  poll 20 15 agent_principal || { echo "The agent identity did not appear" >&2; return 1; }
  client="$(agent_call GET "agents/$name" --query instance_identity.client_id -o tsv)"
  storage="$(az storage account show --name "$(output storage_account_name)" --query id -o tsv)"
  foundry="$(az cognitiveservices account show --resource-group "$(output resource_group_name)" --name "$account" --query id -o tsv)"
  # A new identity takes a moment to be known to role assignments.
  grant() { poll 6 30 az role assignment create --assignee-object-id "$principal" --assignee-principal-type ServicePrincipal --role "$1" --scope "$2" >/dev/null; }
  for role in "Storage Blob Data Contributor" "Storage Queue Data Contributor" "Storage Table Data Contributor"; do
    grant "$role" "$storage"
  done
  grant "Cognitive Services OpenAI User" "$foundry"
  version="$(agent_call POST "agents/$name/versions" --body "$(agent_body "$client")" --query version -o tsv)"
  local status=""
  version_active() {
    status="$(agent_call GET "agents/$name/versions/$version" --query status -o tsv 2>/dev/null || true)"
    [ "$status" = "failed" ] && { echo "The agent version failed" >&2; return 2; }
    [ "$status" = "active" ]
  }
  poll 40 15 version_active || { [ $? -eq 1 ] || return 1; }
  url="$base/agents/$name/endpoint/protocols/openai/responses?api-version=v1"
  echo "Agent $name $status. Set TF_VAR_${kind}_agent_url='$url' for the next apply."
}

agents() {
  [ "$TF_VAR_model_provider" != external ] || { echo "MODEL_PROVIDER=external has no hosted agents: import and verify run on queue-triggered jobs (deploy.sh up)" >&2; return 2; }
  case "${1:-all}" in
    all) deploy_agent import; deploy_agent verify ;;
    *) deploy_agent "$1" ;;
  esac
}


case "${1:-}" in
  plan) : "${IMAGE_TAG:?set IMAGE_TAG to the tag of the images already in the registry}"; $terraform init -input=false >/dev/null && TF_VAR_image_tag="$tag" $terraform plan ;;
  up) up ;;
  apply) : "${IMAGE_TAG:?set IMAGE_TAG to the tag of the images already in the registry}"; TF_VAR_image_tag="$tag" $terraform apply $approve && drop_stray_webjobs_setting ;;
  api) api ;;
  frontend) frontend ;;
  static) static ;;
  migrate) migrate_layout ;;
  agents) agents "${@:2}" ;;
  report) run_manage_command report_exports ;;
  embed) build_importer; run_manage_command embed_questions "${@:2}" ;;
  backup) build_importer; run_manage_command backup_data "${@:2}" ;;
  restore) build_importer; run_manage_command restore_data "${@:2}" ;;
  snapshot) snapshot ;;
  restore-check) restore_check "${2:-}" ;;
  bank-export) bank_export "${@:2}" ;;
  redeploy) BANK="${BANK:-latest}"; BANK_ARGS=("${@:2}"); up ;;
  similar) build_importer; run_manage_command similar_report "${@:2}" ;;
  images) build_importer; run_manage_command convert_images "${@:2}" ;;
  archive) build_importer; run_manage_command archive_pdfs ;;
  resume-budget) build_importer; run_manage_command resume_budget_jobs "${@:2}" ;;
  all) up && echo "Open $(output site_url) and sign in with Entra ID; load the questions with manage.py upload_packages (see deployment/azure/README.md)" ;;
  destroy) $terraform destroy $approve ;;
  *) echo "usage: $0 plan|up|apply|api|frontend|static|migrate|agents|report|embed|similar|images|archive|resume-budget|backup|restore|snapshot|restore-check|bank-export|redeploy|all|destroy (BANK=latest|<backup name>|packages:<dir>|none for up and redeploy)" >&2; exit 2 ;;
esac
