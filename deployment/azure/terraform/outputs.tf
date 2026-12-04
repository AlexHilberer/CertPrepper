output "resource_group_name" {
  value = azurerm_resource_group.main.name
}

output "site_url" {
  value = local.site_url
}

output "static_web_app_name" {
  value = azurerm_static_web_app.main.name
}

output "static_web_deployment_token" {
  value     = azurerm_static_web_app.main.api_key
  sensitive = true
}

output "function_app_name" {
  value = azurerm_function_app_flex_consumption.api.name
}

output "worker_job_name" {
  value = azapi_resource.worker.name
}

output "weekly_job_name" {
  value = one(azurerm_container_app_job.weekly[*].name)
}

output "importer_job_name" {
  value = azurerm_container_app_job.importer.name
}

output "registry_name" {
  value = azurerm_container_registry.main.name
}

output "storage_account_name" {
  value = azurerm_storage_account.main.name
}

output "key_vault_name" {
  value = azurerm_key_vault.main.name
}

output "model_provider" {
  value = var.model_provider
}

output "foundry_endpoint" {
  value = local.use_foundry ? local.foundry_names.endpoint : ""
}

output "foundry_deployments" {
  value = local.use_foundry ? { embeddings = local.foundry_names.embeddings, pdf = local.foundry_names.pdf, assistant = local.foundry_names.assistant } : {}
}

output "appinsights_connection_string" {
  value       = azurerm_application_insights.api.connection_string
  sensitive   = true # printed on purpose by `terraform output -raw` for the frontend build
  description = "Built into the frontend for page views and error reports (not a secret: browsers see it)."
}


output "backup_job_name" {
  value = try(azurerm_container_app_job.scheduled_manage["backup"].name, null)
}

output "backup_location" {
  value       = !local.backup_remote_enabled ? "${azurerm_storage_account.main.name}/backups" : "${local.backup_account}/backups"
  description = "Storage account and container that hold the backups"
}

output "mcp_url" {
  value = "${local.mcp_url}/mcp"
}

output "foundry_account_name" {
  value = local.use_foundry ? azurerm_cognitive_account.foundry[0].name : ""
}

output "foundry_project_name" {
  value = local.use_foundry ? azurerm_cognitive_account_project.main[0].name : ""
}

# Environment of the import hosted agent (JSON), read by `deploy.sh agents`.
output "agent_environment" {
  value = jsonencode({
    DEBUG                       = "0"
    DJANGO_SECRET_KEY           = "unused-the-agent-signs-nothing"
    STORAGE_ACCOUNT_NAME        = azurerm_storage_account.main.name
    MODEL_AUTH                  = "entra"
    MODEL_ENDPOINT              = local.use_foundry ? local.foundry_names.endpoint : ""
    MODEL_EMBEDDINGS_DEPLOYMENT = local.use_foundry ? local.foundry_names.embeddings : ""
    MODEL_PDF_DEPLOYMENT        = local.use_foundry ? local.foundry_names.pdf : ""
    MODEL_ASSISTANT_DEPLOYMENT  = local.use_foundry ? local.foundry_names.assistant : ""
    PYTHONNOUSERSITE            = "1"
  })
}
