resource "azurerm_key_vault" "main" {
  name                       = local.key_vault_name
  resource_group_name        = azurerm_resource_group.main.name
  location                   = azurerm_resource_group.main.location
  tenant_id                  = data.azurerm_client_config.current.tenant_id
  sku_name                   = "standard"
  rbac_authorization_enabled = true
  soft_delete_retention_days = 7
  purge_protection_enabled   = false
  tags                       = local.tags
}

resource "random_password" "export_service_token" {
  length  = 48
  special = false
}

locals {
  secrets = merge({
    "django-secret-key"    = random_password.django_secret_key.result
    "export-service-token" = random_password.export_service_token.result
    "entra-client-secret"  = var.entra_client_secret
    },
    local.use_foundry || !local.has_global_key ? {} : { "model-api-key" = var.model_api_key },
    local.use_foundry ? {} : { for use in local.own_key_uses : "model-${use}-api-key" => local.use_key_vars[use] },
  )
}

resource "azurerm_key_vault_secret" "secrets" {
  for_each     = nonsensitive(toset(keys(local.secrets)))
  name         = each.key
  value        = local.secrets[each.key]
  key_vault_id = azurerm_key_vault.main.id
  depends_on   = [azurerm_role_assignment.grants]
}
