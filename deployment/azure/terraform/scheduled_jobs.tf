# Weekly manage jobs on the importer image: the backup (var.backup_enabled) and the budget resume (var.budget_resume_enabled), which queues the imports again that failed because the monthly model cost control was used up (storage access only).
locals {
  scheduled_manage_jobs = merge(
    var.backup_enabled ? {
      backup = {
        name    = "job-certprepper-backup-${local.suffix}"
        timeout = 7200
        cron    = var.backup_schedule
        command = "backup_data"
        cpu     = 0.5
        memory  = "1Gi"
        env     = concat(local.manage_env, local.backup_env)
      }
    } : {},
    var.budget_resume_enabled ? {
      resume = {
        name    = "job-certprepper-resume-${local.suffix}"
        timeout = 600
        cron    = "0 4 * * 1"
        command = "resume_budget_jobs"
        cpu     = 0.25
        memory  = "0.5Gi"
        env     = local.manage_env
      }
    } : {},
  )
}

moved {
  from = azurerm_container_app_job.backup[0]
  to   = azurerm_container_app_job.scheduled_manage["backup"]
}

moved {
  from = azurerm_container_app_job.budget_resume[0]
  to   = azurerm_container_app_job.scheduled_manage["resume"]
}

resource "azurerm_container_app_job" "scheduled_manage" {
  for_each                     = local.scheduled_manage_jobs
  name                         = each.value.name
  resource_group_name          = azurerm_resource_group.main.name
  location                     = azurerm_resource_group.main.location
  container_app_environment_id = azurerm_container_app_environment.jobs.id
  replica_timeout_in_seconds   = each.value.timeout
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

  schedule_trigger_config {
    cron_expression          = each.value.cron
    parallelism              = 1
    replica_completion_count = 1
  }

  template {
    container {
      name    = each.key
      image   = "${azurerm_container_registry.main.login_server}/certprepper-importer:import"
      command = ["python", "manage.py", each.value.command]
      cpu     = each.value.cpu
      memory  = each.value.memory

      dynamic "env" {
        for_each = each.value.env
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
