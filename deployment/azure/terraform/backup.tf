# Backups: a weekly job (var.backup_enabled) writes every table and image to the backups container, here, in the optional account of backup_account.tf or in another one;
# `deploy.sh backup` and `deploy.sh restore` run the same commands by hand (see backend/exams/backup/README.md).
locals {
  # An explicit id wins over the account created by backup_account.tf.
  backup_remote_enabled = var.backup_storage_account_id != "" || var.create_backup_account
  backup_account_id     = var.backup_storage_account_id != "" ? var.backup_storage_account_id : (var.create_backup_account ? azurerm_storage_account.backup[0].id : "")
  backup_account        = !local.backup_remote_enabled ? "" : element(split("/", local.backup_account_id), length(split("/", local.backup_account_id)) - 1)

  # Shared by the importer and scheduled manage jobs, which run the importer image.
  manage_env = [
    { name = "STORAGE_ACCOUNT_NAME", value = azurerm_storage_account.main.name },
    { name = "AZURE_CLIENT_ID", value = azurerm_user_assigned_identity.jobs.client_id },
    { name = "DJANGO_SECRET_KEY", secret_name = "django-secret-key" },
  ]
  backup_schedule_text = var.backup_schedule == "0 3 * * 6" ? "Saturdays at 03:00 UTC" : "cron ${var.backup_schedule} (UTC)"
  backup_env           = local.backup_account == "" ? [] : [{ name = "BACKUP_STORAGE_ACCOUNT_NAME", value = local.backup_account }]
}

# The jobs identity may write to the other account (the account of this deployment is covered by its storage roles).
resource "azurerm_role_assignment" "backup_remote" {
  count                = local.backup_remote_enabled ? 1 : 0
  scope                = local.backup_account_id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_user_assigned_identity.jobs.principal_id
}

# The API lists, downloads and deletes the backups of another account for the admin page (the account of this deployment is covered by api_blobs).
resource "azurerm_role_assignment" "backup_remote_api" {
  count                = local.backup_remote_enabled ? 1 : 0
  scope                = local.backup_account_id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_user_assigned_identity.api.principal_id
}

# Runs the backups that admins request in the app, one execution per queued request. The queue rule uses the jobs identity (azurerm cannot express that), so it is defined through azapi like the PDF worker.
resource "azapi_resource" "backup_request" {
  count                     = var.backup_enabled ? 1 : 0
  type                      = "Microsoft.App/jobs@2025-01-01"
  name                      = "job-certprepper-bkreq-${local.suffix}"
  parent_id                 = azurerm_resource_group.main.id
  location                  = azurerm_resource_group.main.location
  tags                      = local.tags
  schema_validation_enabled = false

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.jobs.id]
  }

  body = {
    properties = {
      environmentId = azurerm_container_app_environment.jobs.id
      configuration = {
        triggerType       = "Event"
        replicaTimeout    = 3600
        replicaRetryLimit = 0
        eventTriggerConfig = {
          parallelism            = 1
          replicaCompletionCount = 1
          scale = {
            minExecutions   = 0
            maxExecutions   = 1
            pollingInterval = 30
            rules = [{
              name     = "backup-queue"
              type     = "azure-queue"
              identity = azurerm_user_assigned_identity.jobs.id
              metadata = {
                accountName = azurerm_storage_account.main.name
                queueName   = azapi_resource.queues["backup-requests"].name
                queueLength = "1"
              }
            }]
          }
        }
        registries = [{ server = azurerm_container_registry.main.login_server, identity = azurerm_user_assigned_identity.jobs.id }]
        secrets    = [{ name = "django-secret-key", identity = azurerm_user_assigned_identity.jobs.id, keyVaultUrl = azurerm_key_vault_secret.secrets["django-secret-key"].versionless_id }]
      }
      template = {
        containers = [{
          name      = "backup-request"
          image     = "${azurerm_container_registry.main.login_server}/certprepper-importer:import"
          command   = ["python", "manage.py", "run_backup_request", "--once"]
          resources = { cpu = 0.5, memory = "1Gi" }
          env       = [for e in concat(local.manage_env, local.backup_env) : try(e.secret_name, null) != null ? { name = e.name, secretRef = e.secret_name } : { name = e.name, value = e.value }]
        }]
      }
    }
  }

  depends_on = [azurerm_role_assignment.grants, azurerm_role_assignment.storage, azurerm_role_assignment.backup_remote]
}
