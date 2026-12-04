# With an external model provider there is no Foundry hosted agent, so import and verification run on queue-triggered jobs (one execution per waiting message).
locals {
  queue_model_jobs = local.use_foundry ? {} : {
    import = {
      name    = "job-certprepper-imports-${local.suffix}"
      image   = "${azurerm_container_registry.main.login_server}/certprepper-importer:import"
      command = ["python", "manage.py", "process_imports", "--once"]
      queues  = ["import-jobs", "import-commit", "import-embed"]
      cpu     = 1
      memory  = "2Gi"
      extra   = []
    }
    verify = {
      name    = "job-certprepper-verify-${local.suffix}"
      image   = "${azurerm_container_registry.main.login_server}/certprepper-verify-agent:verify"
      command = ["python", "main.py", "--queue", "--once"]
      queues  = ["verify-requests"]
      cpu     = 1
      memory  = "2Gi"
      extra   = [{ name = "DEBUG", value = "0" }, { name = "STORAGE_ACCOUNT_NAME", value = azurerm_storage_account.main.name }, { name = "AZURE_CLIENT_ID", value = azurerm_user_assigned_identity.jobs.client_id }, { name = "DJANGO_SECRET_KEY", secret_name = "django-secret-key" }]
    }
  }
}

resource "azapi_resource" "queue_model_job" {
  for_each                  = local.queue_model_jobs
  type                      = "Microsoft.App/jobs@2025-01-01"
  name                      = each.value.name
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
        replicaTimeout    = 7200
        replicaRetryLimit = 0
        eventTriggerConfig = {
          parallelism            = 1
          replicaCompletionCount = 1
          scale = {
            minExecutions   = 0
            maxExecutions   = 1 # the import worker takes messages in order, so one at a time
            pollingInterval = 30
            rules = [for queue in each.value.queues : {
              name     = queue
              type     = "azure-queue"
              identity = azurerm_user_assigned_identity.jobs.id
              metadata = {
                accountName = azurerm_storage_account.main.name
                queueName   = azapi_resource.queues[queue].name
                queueLength = "1"
              }
            }]
          }
        }
        registries = [{ server = azurerm_container_registry.main.login_server, identity = azurerm_user_assigned_identity.jobs.id }]
        secrets = [for name in concat(["django-secret-key"], local.model_secrets) : {
          name        = name
          identity    = azurerm_user_assigned_identity.jobs.id
          keyVaultUrl = azurerm_key_vault_secret.secrets[name].versionless_id
        }]
      }
      template = {
        containers = [{
          name      = "worker"
          image     = each.value.image
          command   = each.value.command
          resources = { cpu = each.value.cpu, memory = each.value.memory }
          env       = [for e in concat(each.key == "import" ? local.manage_env : [], each.value.extra, local.model_env) : try(e.secret_name, null) != null ? { name = e.name, secretRef = e.secret_name } : { name = e.name, value = e.value }]
        }]
      }
    }
  }

  depends_on = [azurerm_role_assignment.grants, azurerm_role_assignment.storage]
}
