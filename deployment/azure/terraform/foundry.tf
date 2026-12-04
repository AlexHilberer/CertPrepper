# Azure AI Foundry: one resource with a default project and two pay-per-token deployments (nothing is billed while they sit unused).
resource "azurerm_cognitive_account" "foundry" {
  count                         = local.use_foundry ? 1 : 0
  name                          = "ais-certprepper-${local.suffix}"
  resource_group_name           = azurerm_resource_group.main.name
  location                      = azurerm_resource_group.main.location
  kind                          = "AIServices"
  sku_name                      = "S0"
  custom_subdomain_name         = "ais-certprepper-${local.suffix}"
  project_management_enabled    = true
  local_auth_enabled            = false # every caller signs in with its Entra identity
  public_network_access_enabled = true
  tags                          = local.tags

  identity {
    type = "SystemAssigned"
  }
}

resource "azurerm_cognitive_account_project" "main" {
  count                = local.use_foundry ? 1 : 0
  name                 = "certprepper"
  cognitive_account_id = azurerm_cognitive_account.foundry[0].id
  location             = azurerm_resource_group.main.location
  display_name         = "CertPrepper"
  description          = "Embeddings and question answering for CertPrepper"
  tags                 = local.tags

  identity {
    type = "SystemAssigned"
  }
}

resource "azurerm_cognitive_deployment" "embeddings" {
  count                = local.use_foundry ? 1 : 0
  name                 = "embeddings"
  cognitive_account_id = azurerm_cognitive_account.foundry[0].id

  model {
    format  = "OpenAI"
    name    = "text-embedding-3-small"
    version = "1"
  }

  sku {
    name     = "GlobalStandard"
    capacity = 300 # thousand tokens per minute; billed per token, so a high limit costs nothing while unused and speeds up a backfill
  }

  # A resource accepts only one change at a time, so the project, then the deployments, go one after another.
  depends_on = [azurerm_cognitive_account_project.main]
}

resource "azurerm_cognitive_deployment" "pdf" {
  count                = local.use_foundry ? 1 : 0
  name                 = "pdf"
  cognitive_account_id = azurerm_cognitive_account.foundry[0].id

  model {
    format  = "OpenAI"
    name    = "gpt-6.1-terra"
    version = "2026-10-26"
  }

  sku {
    name     = "GlobalStandard"
    capacity = 1000 # thousand tokens per minute (this subscription's quota for gpt-6.1-terra); billed per token, so the limit only decides how fast a bulk import or picture translation can run
  }

  depends_on = [azurerm_cognitive_deployment.embeddings]
}

resource "azurerm_cognitive_deployment" "assistant" {
  count                = local.use_foundry ? 1 : 0
  name                 = "assistant"
  cognitive_account_id = azurerm_cognitive_account.foundry[0].id

  model {
    format  = "OpenAI"
    name    = "gpt-6-luna"
    version = "2026-09-22"
  }

  sku {
    name     = "GlobalStandard"
    capacity = 250 # thousand tokens per minute: the most this subscription's quota allows for gpt-6-luna; billed per token
  }

  depends_on = [azurerm_cognitive_deployment.pdf]
}

moved {
  from = azurerm_cognitive_account.foundry
  to   = azurerm_cognitive_account.foundry[0]
}

moved {
  from = azurerm_cognitive_account_project.main
  to   = azurerm_cognitive_account_project.main[0]
}

moved {
  from = azurerm_cognitive_deployment.embeddings
  to   = azurerm_cognitive_deployment.embeddings[0]
}

moved {
  from = azurerm_cognitive_deployment.pdf
  to   = azurerm_cognitive_deployment.pdf[0]
}

moved {
  from = azurerm_cognitive_deployment.assistant
  to   = azurerm_cognitive_deployment.assistant[0]
}
