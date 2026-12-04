locals {
  vault_reference = { for name, secret in azurerm_key_vault_secret.secrets : name => "@Microsoft.KeyVault(SecretUri=${secret.versionless_id})" }
}

# The frontend, with sign-in handled by Static Web Apps itself (it does not pass cookies from the API through).
resource "azurerm_static_web_app" "main" {
  name                = "swa-certprepper-${local.suffix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  sku_tier            = "Standard"
  sku_size            = "Standard"
  tags                = local.tags

  app_settings = {
    AAD_CLIENT_ID     = var.entra_client_id
    AAD_CLIENT_SECRET = var.entra_client_secret
  }
}

# The API: Django on a Flex Consumption function (free monthly grant), reachable only through the Static Web App.
resource "azurerm_service_plan" "functions" {
  name                = "plan-certprepper-functions-${local.suffix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  os_type             = "Linux"
  sku_name            = "FC1"
  tags                = local.tags
}

resource "azurerm_user_assigned_identity" "api" {
  name                = "id-certprepper-api-${local.suffix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  tags                = local.tags
}

resource "azurerm_role_assignment" "api_secrets" {
  scope                = azurerm_key_vault.main.id
  role_definition_name = "Key Vault Secrets User"
  principal_id         = azurerm_function_app_flex_consumption.api.identity[0].principal_id
}

resource "azurerm_function_app_flex_consumption" "api" {
  name                              = local.function_name
  resource_group_name               = azurerm_resource_group.main.name
  location                          = azurerm_resource_group.main.location
  service_plan_id                   = azurerm_service_plan.functions.id
  storage_container_type            = "blobContainer"
  storage_container_endpoint        = "${azurerm_storage_account.main.primary_blob_endpoint}${azurerm_storage_container.containers["function-packages"].name}"
  storage_authentication_type       = "UserAssignedIdentity"
  storage_user_assigned_identity_id = azurerm_user_assigned_identity.api.id
  runtime_name                      = "python"
  runtime_version                   = "3.11"
  maximum_instance_count            = var.function_max_instances
  https_only                        = true
  tags                              = local.tags

  identity {
    type         = "SystemAssigned, UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.api.id]
  }

  dynamic "always_ready" {
    for_each = var.function_always_ready > 0 ? [1] : []
    content {
      name           = "http"
      instance_count = var.function_always_ready
    }
  }

  site_config {
    minimum_tls_version                    = "1.2"
    application_insights_connection_string = azurerm_application_insights.api.connection_string
  }

  app_settings = merge(local.model_settings, {
    DEBUG                                          = "0"
    ALLOWED_HOSTS                                  = "${azurerm_static_web_app.main.default_host_name},${local.function_name}.azurewebsites.net"
    AUTH_MODE                                      = "azure"
    MCP_PUBLIC_URL                                 = local.mcp_url
    ENTRA_ADMIN_EMAILS                             = join(",", var.entra_admin_emails)
    ENTRA_ADMIN_OIDS                               = join(",", var.entra_admin_oids)
    STORAGE_ACCOUNT_NAME                           = azurerm_storage_account.main.name
    AZURE_CLIENT_ID                                = azurerm_user_assigned_identity.api.client_id
    AzureWebJobsStorage__accountName               = azurerm_storage_account.main.name
    AzureWebJobsStorage__credential                = "managedidentity"
    AzureWebJobsStorage__clientId                  = azurerm_user_assigned_identity.api.client_id
    DJANGO_SECRET_KEY                              = local.vault_reference["django-secret-key"]
    EXPORT_SERVICE_TOKEN                           = local.vault_reference["export-service-token"]
    VERIFY_AGENT_URL                               = var.verify_agent_url
    "AzureWebJobs.dispatch_verify.Disabled"        = !local.use_foundry || var.verify_agent_url == "" ? "true" : "false"
    IMPORT_AGENT_URL                               = var.import_agent_url
    "AzureWebJobs.dispatch_import_jobs.Disabled"   = !local.use_foundry || var.import_agent_url == "" ? "true" : "false"
    "AzureWebJobs.dispatch_import_commit.Disabled" = !local.use_foundry || var.import_agent_url == "" ? "true" : "false"
    "AzureWebJobs.dispatch_import_embed.Disabled"  = !local.use_foundry || var.import_agent_url == "" ? "true" : "false"
    BACKUP_SCHEDULE_TEXT                           = local.backup_schedule_text
  }, local.backup_account == "" ? {} : { BACKUP_STORAGE_ACCOUNT_NAME = local.backup_account })

  depends_on = [azurerm_role_assignment.storage]

  lifecycle {
    ignore_changes = [auth_settings_v2]
  }
}

resource "azurerm_static_web_app_function_app_registration" "api" {
  static_web_app_id = azurerm_static_web_app.main.id
  function_app_id   = azurerm_function_app_flex_consumption.api.id
}
