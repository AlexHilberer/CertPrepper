# Background work runs on Container Apps jobs: they scale to zero and the free monthly grant covers them.
resource "azurerm_user_assigned_identity" "jobs" {
  name                = "id-certprepper-jobs-${local.suffix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  tags                = local.tags
}

resource "azurerm_container_app_environment" "jobs" {
  name                = "cae-certprepper-jobs-${local.suffix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  tags                = local.tags
}

locals {
  site_url = "https://${azurerm_static_web_app.main.default_host_name}"
  job_environment = {
    BACKEND_URL          = local.site_url
    STORAGE_ACCOUNT_NAME = azurerm_storage_account.main.name
    AZURE_CLIENT_ID      = azurerm_user_assigned_identity.jobs.client_id
  }
}

# Builds one requested PDF per execution. The queue scale rule authenticates with the jobs' identity (azurerm cannot express that), so this job is defined through azapi.
resource "azapi_resource" "worker" {
  type                      = "Microsoft.App/jobs@2025-01-01"
  name                      = "job-certprepper-pdf-${local.suffix}"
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
            maxExecutions   = 2
            pollingInterval = 30
            rules = [{
              name     = "export-queue"
              type     = "azure-queue"
              identity = azurerm_user_assigned_identity.jobs.id
              metadata = {
                accountName = azurerm_storage_account.main.name
                queueName   = azapi_resource.queues["export-requests"].name
                queueLength = "1"
              }
            }]
          }
        }
        registries = [{ server = azurerm_container_registry.main.login_server, identity = azurerm_user_assigned_identity.jobs.id }]
        secrets    = [{ name = "export-service-token", identity = azurerm_user_assigned_identity.jobs.id, keyVaultUrl = azurerm_key_vault_secret.secrets["export-service-token"].versionless_id }]
      }
      template = {
        containers = [{
          name      = "worker"
          image     = "${azurerm_container_registry.main.login_server}/certprepper-exporter:${var.image_tag}"
          command   = ["python", "-m", "app.worker", "--once"]
          resources = { cpu = 1, memory = "2Gi" }
          env = concat(
            [for name, value in local.job_environment : { name = name, value = value }],
            [{ name = "EXPORT_SERVICE_TOKEN", secretRef = "export-service-token" }],
          )
        }]
      }
    }
  }

  depends_on = [azurerm_role_assignment.grants, azurerm_role_assignment.storage]
}

# Every Sunday: queue a rebuild of the missing, outdated and failed PDFs.
resource "azurerm_container_app_job" "weekly" {
  count                        = var.scheduled_jobs ? 1 : 0
  name                         = "job-certprepper-weekly-${local.suffix}"
  resource_group_name          = azurerm_resource_group.main.name
  location                     = azurerm_resource_group.main.location
  container_app_environment_id = azurerm_container_app_environment.jobs.id
  replica_timeout_in_seconds   = 3600
  replica_retry_limit          = 0
  tags                         = local.tags

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.jobs.id]
  }

  registry {
    server   = azurerm_container_registry.main.login_server
    identity = azurerm_user_assigned_identity.jobs.id
  }

  secret {
    name                = "export-service-token"
    identity            = azurerm_user_assigned_identity.jobs.id
    key_vault_secret_id = azurerm_key_vault_secret.secrets["export-service-token"].versionless_id
  }

  schedule_trigger_config {
    cron_expression          = "0 2 * * 0"
    parallelism              = 1
    replica_completion_count = 1
  }

  template {
    container {
      name    = "weekly"
      image   = "${azurerm_container_registry.main.login_server}/certprepper-exporter:${var.image_tag}"
      command = ["python", "-m", "app.weekly"]
      cpu     = 0.25
      memory  = "0.5Gi"

      env {
        name  = "BACKEND_URL"
        value = local.site_url
      }
      env {
        name        = "EXPORT_SERVICE_TOKEN"
        secret_name = "export-service-token"
      }
    }
  }

  depends_on = [azurerm_role_assignment.grants]
}

resource "azurerm_container_app_job" "importer" {
  name                         = "job-certprepper-import-${local.suffix}"
  resource_group_name          = azurerm_resource_group.main.name
  location                     = azurerm_resource_group.main.location
  container_app_environment_id = azurerm_container_app_environment.jobs.id
  replica_timeout_in_seconds   = 7200
  replica_retry_limit          = 0
  tags                         = local.tags

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.jobs.id]
  }

  registry {
    server   = azurerm_container_registry.main.login_server
    identity = azurerm_user_assigned_identity.jobs.id
  }

  secret {
    name                = "django-secret-key"
    identity            = azurerm_user_assigned_identity.jobs.id
    key_vault_secret_id = azurerm_key_vault_secret.secrets["django-secret-key"].versionless_id
  }

  dynamic "secret" {
    for_each = local.model_secrets
    content {
      name                = secret.value
      identity            = azurerm_user_assigned_identity.jobs.id
      key_vault_secret_id = azurerm_key_vault_secret.secrets[secret.value].versionless_id
    }
  }

  manual_trigger_config {
    parallelism              = 1
    replica_completion_count = 1
  }

  template {
    container {
      name   = "importer"
      image  = "${azurerm_container_registry.main.login_server}/certprepper-importer:import"
      cpu    = 1
      memory = "2Gi"

      dynamic "env" {
        for_each = concat(local.manage_env, local.model_env, local.backup_env)
        content {
          name        = env.value.name
          value       = try(env.value.value, null)
          secret_name = try(env.value.secret_name, null)
        }
      }
    }
  }

  depends_on = [azurerm_role_assignment.grants, azurerm_role_assignment.storage, azurerm_role_assignment.backup_remote]
}
