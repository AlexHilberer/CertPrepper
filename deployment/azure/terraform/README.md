# Terraform

The Terraform configuration builds the whole Azure resource group of CertPrepper: storage, Static Web App, Flex Consumption Function, Key Vault, registry, Container Apps jobs, MCP app, AI Foundry with its model deployments, monitoring, the backup jobs and the role assignments between them.

## Purpose

One resource group, `rg-certprepper` by default, with no virtual network. The configuration is run through `deployment/azure/deploy.sh` (see the [deploy README](../README.md)); calling `terraform` by hand needs the same environment variables.

## Where it fits

`deploy.sh` exports `TF_VAR_entra_client_id`, `TF_VAR_entra_client_secret`, `TF_VAR_entra_tenant_id` and `TF_VAR_image_tag` and runs `terraform -chdir=deployment/azure/terraform`. Terraform creates the infrastructure; the code and images are put there by `deploy.sh`. Four things are outside Terraform: the Entra app registration (created by hand; Terraform only appends its redirect URIs), the hosted agents and their roles (`deploy.sh agents`), the application code, and the question bank.

`terraform.tfvars` (copied from `terraform.tfvars.example`) and the local state `terraform.tfstate*` are git-ignored; the state contains secrets.

```mermaid
flowchart TB
  subgraph front["Front and API"]
    swa["Static Web App"] -->|"linked backend"| func["Flex Function: Django API"]
  end
  subgraph data["Data and secrets"]
    st[("Storage account")]
    kv["Key Vault"]
    bk[("Optional backup account")]
  end
  subgraph work["Background work"]
    jobs["Container Apps jobs: pdf, weekly, importer, backup, backup request, budget resume"]
    mcp["MCP Container App"]
    reg["Registry"]
  end
  subgraph ai["AI"]
    fo["AI Foundry: embeddings, pdf, assistant"]
  end
  api_id(["API identity"]) --> st
  api_id --> fo
  jobs_id(["Jobs identity"]) --> st
  jobs_id --> bk
  jobs_id --> kv
  jobs_id --> fo
  jobs_id -->|AcrPull| reg
  mcp_id(["MCP identity"]) --> st
  mcp_id --> kv
  mcp_id -->|AcrPull| reg
  dep_id(["Deployer"]) --> st
  dep_id --> kv
  dep_id --> fo
  func -.- api_id
  jobs -.- jobs_id
  mcp -.- mcp_id
```

## Files

| File | What it does |
| ------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `main.tf` | Resource group, random suffix for names, Django secret key, shared locals and tags. |
| `versions.tf` | Terraform version, providers (azurerm, azapi, random) and azurerm provider settings. |
| `variables.tf` | Input variables with defaults and descriptions. |
| `outputs.tf` | Values `deploy.sh` reads (names, URLs, deployment token, agent environment). |
| `storage.tf` | Storage account, tables, containers, queues, lifecycle rules and the API and jobs data roles. |
| `roles.tf` | `local.role_grants` and the one `azurerm_role_assignment.grants` that creates them: registry pull, Key Vault, Foundry, deployer storage and monitoring roles, model access. |
| `api.tf` | Static Web App, Function plan and app, the API identity and the link between them. |
| `entra.tf` | Appends the Static Web App and MCP callbacks to the Entra app registration. |
| `keyvault.tf` | Key Vault and its secrets. |
| `registry.tf` | Container registry. |
| `jobs.tf` | Container Apps environment, the jobs identity, the PDF worker, the weekly PDF job and the importer job. |
| `agent.tf` | Application Insights connection of the Foundry project. |
| `mcp.tf` | MCP server Container App, its identity and roles. |
| `backup.tf` | The backup-request job and the backup access of the jobs and API identities. |
| `scheduled_jobs.tf` | The weekly manage jobs (`for_each` over `local.scheduled_manage_jobs`): backup and budget resume, `job-certprepper-resume-<suffix>` running `resume_budget_jobs` (storage access only). |
| `backup_account.tf` | Optional separate backup account with its container, lifecycle rule and deployer read role. |
| `foundry.tf`        | AI Foundry account, project and three model deployments (all with `count` 0 when `model_provider = external`).                                                                                                         |
| `models.tf`         | `local.use_foundry`, the model settings of the API and the model environment of the jobs for either provider, and a check that an external provider is fully configured.                                               |
| `model_jobs.tf`     | With `model_provider = external`: the queue-triggered jobs that replace the hosted agents, one for the import queues (`process_imports --once`) and one for `verify-requests` (agent image, `main.py --queue --once`). |
| `monitoring.tf` | Log Analytics workspace and Application Insights. |

## How it works

Resource names carry a five-character random suffix (`main.tf`), so they differ per deployment. Tags are `project = certprepper` plus `extra_tags`.

- **Storage** (`storage.tf`): shared-key access and public blobs are off; blob versioning and 14-day soft delete are on. Tables, queues and containers are created through the management API with `azapi`, so Terraform needs no data-plane access. Queues: `export-requests`, `verify-requests`, `import-jobs`, `import-commit`, `import-embed`, `backup-requests`. Containers: `media`, `uploads`, `exports`, `function-packages`, `imports`, `backups`. A management policy deletes blob versions after 30 days and `imports/` blobs 14 days after modification, and applies the backup lifecycle below.
- **API** (`api.tf`): Static Web App Standard with custom Entra sign-in; a Linux Flex Consumption plan (`FC1`) and a Python 3.11 Function (`AUTH_MODE=azure`, `maximum_instance_count` from `function_max_instances`, Key Vault references for secrets). `azurerm_static_web_app_function_app_registration` links the Function, so the browser reaches `/api` through the Static Web App. Dispatcher triggers for the import and verify queues are disabled while `import_agent_url` or `verify_agent_url` is empty.
- **Entra** (`entra.tf`): runs `deployment/azure/scripts/entra_redirect.sh` to append `https://<swa host>/.auth/login/aad/callback` and `<mcp url>/oauth/callback` to the app registration, and removes them on destroy. The list is never replaced.
- **Key Vault** (`keyvault.tf`): RBAC vault with `django-secret-key`, `export-service-token` and `entra-client-secret`. The deployer is Secrets Officer; the API, jobs and MCP identities are Secrets Users.
- **Registry** (`registry.tf`): Basic SKU, admin user off.
- **Roles** (`roles.tf`, `storage.tf`, `api.tf`, `mcp.tf`, `backup.tf`): the API identity has blob, queue and table data roles on the storage account, Cognitive Services OpenAI User on Foundry and Foundry Agent Consumer on the project. The jobs identity has the same storage roles, AcrPull, Secrets User and OpenAI User. The MCP identity has Table Data Contributor on the account, Blob Data Reader on `media` and `uploads`, Secrets User and AcrPull. The Foundry project identity has AcrPull. The deployer has storage blob, queue and table roles, Secrets Officer, Foundry Project Manager, OpenAI User, Monitoring Reader and Log Analytics Reader. The API's Key Vault role and the MCP roles live beside their resources because they depend on the Function and the MCP app.
- **Jobs** (`jobs.tf`): the PDF worker is an event job (1 vCPU, 2 GiB, one hour timeout, 0 to 2 executions, one per message on `export-requests`); its queue rule authenticates with the jobs identity, so it is defined with `azapi`. The weekly job (`0 2 * * 0`, `app.weekly`) exists only when `scheduled_jobs` is true. The importer job is manual and runs manage commands for `deploy.sh`.
- **MCP** (`mcp.tf`): Container App, 0.5 vCPU, 1 GiB, 0 to 3 replicas, external ingress on port 8001.
- **Budget resume** (`scheduled_jobs.tf`): while `budget_resume_enabled` is true, a weekly job (Mondays 04:00 UTC, 0.25 vCPU, 10-minute timeout) on the importer image runs `resume_budget_jobs`, which queues imports again that failed because the monthly model cost control was used up. The jobs identity's storage roles cover it.
- **Backups** (`backup.tf`, `scheduled_jobs.tf`, `backup_account.tf`): while `backup_enabled` is true, a weekly job (`backup_schedule`, default `0 3 * * 6`) runs `backup_data`, and the event job `job-certprepper-bkreq-<suffix>` runs `run_backup_request --once` for each message on `backup-requests` (admins queue them through `POST /api/admin/backups/`). With `backup_storage_account_id` or `create_backup_account` the archives go to another account and the jobs and API identities get Blob Data Contributor there. `create_backup_account` creates `certprepperbk<suffix>` (shared key off, versioning, 30-day soft delete, GRS or ZRS, container `backups`) and gives the deployer Blob Data Reader; setting both variables fails a precondition.
- **Foundry** (`foundry.tf`): an AIServices account with local keys off and a project. Deployments, all `GlobalStandard`: `embeddings` (text-embedding-3-small, 300K tokens a minute), `pdf` (gpt-6.1-terra, 1000K), `assistant` (gpt-6-luna, 250K). They are chained with `depends_on` because the resource accepts one change at a time.
- **Monitoring** (`monitoring.tf`, `agent.tf`): Log Analytics (30 days, 0.1 GB a day cap), Application Insights for the Function and the Foundry project's connection, which enables traces for the hosted agents.

### Backup lifecycle

Rule `age-backups` applies to blobs with prefix `backups/certprepper-`, counted from the last modification: Cool after `backup_cool_after_days` (30), Archive after `backup_archive_after_days` (90), delete after `backup_delete_after_days` (365); `0` disables a step. It exists in the main account and, with `create_backup_account`, in the backup account. Azure runs policies about once a day. An Archive blob must be rehydrated before it can be restored (see the [runbook](../../../docs/runbook-recovery.md)).

### Operating notes

- `image_tag` must be the tag the jobs run; the default `latest` would change the job images, so `deploy.sh plan` and `apply` require `IMAGE_TAG`.
- The subscription may add tags to every resource; declare them in `extra_tags` so plans show no tag changes.
- Static Web Apps limits API requests to 45 seconds and needs the Standard plan for the linked backend and custom sign-in.

## Interfaces

| Variable | Meaning |
| ---------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| `location`, `resource_group_name` | Region (`westeurope`) and group name. |
| `entra_client_id`, `entra_client_secret`, `entra_tenant_id` | App registration values; set by `deploy.sh` from `.env`. |
| `entra_admin_emails`, `entra_admin_oids` | Who becomes admin on sign-in; object ids replace the weaker email match. |
| `image_tag` | Tag of the exporter, MCP and job images. |
| `function_max_instances`, `function_always_ready` | Function scale limit (100) and always-ready HTTP instances (0; each is billed around the clock). |
| `import_agent_url`, `verify_agent_url` | Responses endpoints printed by `deploy.sh agents`. |
| `scheduled_jobs` | `false` removes the weekly PDF job. |
| `backup_enabled`, `backup_schedule` | Backup jobs and cron (UTC). |
| `budget_resume_enabled` | The weekly budget resume job. |
| `create_backup_account`, `backup_account_replication`, `backup_storage_account_id` | Separate backup account (`GRS` or `ZRS`) or an existing one. |
| `backup_cool_after_days`, `backup_archive_after_days`, `backup_delete_after_days` | Lifecycle steps. |
| `extra_tags` | Tags added by subscription policy. |

Outputs read by `deploy.sh`: `resource_group_name`, `site_url`, `static_web_app_name`, `static_web_deployment_token`, `function_app_name`, `worker_job_name`, `weekly_job_name`, `importer_job_name`, `registry_name`, `storage_account_name`, `key_vault_name`, `model_provider`, `foundry_endpoint`, `foundry_deployments` (empty with an external provider), `foundry_account_name`, `foundry_project_name`, `agent_environment`, `appinsights_connection_string`, `backup_job_name`, `backup_location`, `mcp_url`.

## Tests

`terraform -chdir=deployment/azure/terraform validate` checks the configuration; `deploy.sh plan` (with `IMAGE_TAG`) shows what an apply would change.
