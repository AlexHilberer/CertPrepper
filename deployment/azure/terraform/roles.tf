locals {
  # Every role that does not depend on the Function or the MCP app (those would make a cycle, see api.tf and mcp.tf); the hosted agents are created by `deploy.sh agents`.
  role_grants = merge({
    jobs_pull        = { role = "AcrPull", scope = azurerm_container_registry.main.id, principal = azurerm_user_assigned_identity.jobs.principal_id }
    deployer_secrets = { role = "Key Vault Secrets Officer", scope = azurerm_key_vault.main.id, principal = data.azurerm_client_config.current.object_id }
    jobs_secrets     = { role = "Key Vault Secrets User", scope = azurerm_key_vault.main.id, principal = azurerm_user_assigned_identity.jobs.principal_id }

    # `manage.py upload_packages` runs on the deployer's machine and queues the work, so it needs the storage data roles.
    deployer_blobs  = { role = "Storage Blob Data Contributor", scope = azurerm_storage_account.main.id, principal = data.azurerm_client_config.current.object_id }
    deployer_queue  = { role = "Storage Queue Data Contributor", scope = azurerm_storage_account.main.id, principal = data.azurerm_client_config.current.object_id }
    deployer_tables = { role = "Storage Table Data Contributor", scope = azurerm_storage_account.main.id, principal = data.azurerm_client_config.current.object_id }

    # Lets the developer login read backups back (restore_data --verify, export_packages); the account-wide contributor role above covers it too, this one stays if that is narrowed.
    deployer_backups_read = { role = "Storage Blob Data Reader", scope = azurerm_storage_container.containers["backups"].id, principal = data.azurerm_client_config.current.object_id }

    # Foundry roles alone cannot read traces.
    deployer_monitoring = { role = "Monitoring Reader", scope = azurerm_application_insights.api.id, principal = data.azurerm_client_config.current.object_id }
    deployer_logs       = { role = "Log Analytics Reader", scope = azurerm_application_insights.api.id, principal = data.azurerm_client_config.current.object_id }
    # Only with Foundry: callers reach the models with their identity (the account has local keys switched off), the deployer's own scripts too.
    }, !local.use_foundry ? {} : {
    project_pull      = { role = "AcrPull", scope = azurerm_container_registry.main.id, principal = azurerm_cognitive_account_project.main[0].identity[0].principal_id }
    api_invokes_agent = { role = "Foundry Agent Consumer", scope = azurerm_cognitive_account_project.main[0].id, principal = azurerm_user_assigned_identity.api.principal_id }
    deployer_agents   = { role = "Foundry Project Manager", scope = azurerm_cognitive_account_project.main[0].id, principal = data.azurerm_client_config.current.object_id }
    model_api         = { role = "Cognitive Services OpenAI User", scope = azurerm_cognitive_account.foundry[0].id, principal = azurerm_user_assigned_identity.api.principal_id }
    model_jobs        = { role = "Cognitive Services OpenAI User", scope = azurerm_cognitive_account.foundry[0].id, principal = azurerm_user_assigned_identity.jobs.principal_id }
    model_deployer    = { role = "Cognitive Services OpenAI User", scope = azurerm_cognitive_account.foundry[0].id, principal = data.azurerm_client_config.current.object_id }
  })
}

resource "azurerm_role_assignment" "grants" {
  for_each             = local.role_grants
  scope                = each.value.scope
  role_definition_name = each.value.role
  principal_id         = each.value.principal
}

moved {
  from = azurerm_role_assignment.jobs_pull
  to   = azurerm_role_assignment.grants["jobs_pull"]
}

moved {
  from = azurerm_role_assignment.project_pull
  to   = azurerm_role_assignment.grants["project_pull"]
}

moved {
  from = azurerm_role_assignment.deployer_secrets
  to   = azurerm_role_assignment.grants["deployer_secrets"]
}

moved {
  from = azurerm_role_assignment.jobs_secrets
  to   = azurerm_role_assignment.grants["jobs_secrets"]
}

moved {
  from = azurerm_role_assignment.api_invokes_agent
  to   = azurerm_role_assignment.grants["api_invokes_agent"]
}

moved {
  from = azurerm_role_assignment.deployer_agents
  to   = azurerm_role_assignment.grants["deployer_agents"]
}

moved {
  from = azurerm_role_assignment.deployer_storage["Storage Blob Data Contributor"]
  to   = azurerm_role_assignment.grants["deployer_blobs"]
}

moved {
  from = azurerm_role_assignment.deployer_storage["Storage Queue Data Contributor"]
  to   = azurerm_role_assignment.grants["deployer_queue"]
}

moved {
  from = azurerm_role_assignment.deployer_storage["Storage Table Data Contributor"]
  to   = azurerm_role_assignment.grants["deployer_tables"]
}

moved {
  from = azurerm_role_assignment.deployer_traces["Monitoring Reader"]
  to   = azurerm_role_assignment.grants["deployer_monitoring"]
}

moved {
  from = azurerm_role_assignment.deployer_traces["Log Analytics Reader"]
  to   = azurerm_role_assignment.grants["deployer_logs"]
}

moved {
  from = azurerm_role_assignment.model_users["api"]
  to   = azurerm_role_assignment.grants["model_api"]
}

moved {
  from = azurerm_role_assignment.model_users["jobs"]
  to   = azurerm_role_assignment.grants["model_jobs"]
}

moved {
  from = azurerm_role_assignment.model_users["deployer"]
  to   = azurerm_role_assignment.grants["model_deployer"]
}
