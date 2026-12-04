# Connecting Application Insights turns on the Traces and Monitor tabs and injects the connection string into new agent versions.
resource "azapi_resource" "project_appinsights" {
  count                     = local.use_foundry ? 1 : 0
  type                      = "Microsoft.CognitiveServices/accounts/projects/connections@2025-06-01"
  name                      = "appinsights"
  parent_id                 = azurerm_cognitive_account_project.main[0].id
  schema_validation_enabled = false

  body = {
    properties = {
      category      = "AppInsights"
      target        = azurerm_application_insights.api.id
      authType      = "ApiKey"
      isSharedToAll = true
      credentials   = { key = azurerm_application_insights.api.connection_string }
      metadata      = { ApiType = "Azure", ResourceId = azurerm_application_insights.api.id }
    }
  }
}

moved {
  from = azapi_resource.project_appinsights
  to   = azapi_resource.project_appinsights[0]
}
