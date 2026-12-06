resource "azurerm_storage_account" "main" {
  name                            = local.storage_name
  resource_group_name             = azurerm_resource_group.main.name
  location                        = azurerm_resource_group.main.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false
  shared_access_key_enabled       = false # only Entra identities with a data role can use the account
  default_to_oauth_authentication = true

  blob_properties {
    versioning_enabled = true
    delete_retention_policy {
      days = 14
    }
    container_delete_retention_policy {
      days = 14
    }
  }
  tags = local.tags

}

# Tables and the queue go through the Azure resource API only, so Terraform never needs data-plane access (shared keys are off).
resource "azapi_resource" "tables" {
  for_each  = toset(["providers", "exams", "panels", "questions", "users", "exports", "progress", "study", "notes", "attempts", "flags", "embeddings", "qchecks", "imports", "importitems", "mcpclients", "mcpstates", "mcpcodes", "mcptokens", "backuprequests"])
  type      = "Microsoft.Storage/storageAccounts/tableServices/tables@2023-05-01"
  parent_id = "${azurerm_storage_account.main.id}/tableServices/default"
  name      = each.key
  body      = {}
}

resource "azurerm_storage_container" "containers" {
  for_each              = toset(["media", "uploads", "exports", "function-packages", "imports", "backups"])
  name                  = each.key
  storage_account_id    = azurerm_storage_account.main.id
  container_access_type = "private"
}

# One queue per kind of work, so a flood of one never waits behind another.
resource "azapi_resource" "queues" {
  for_each  = toset(["export-requests", "verify-requests", "import-jobs", "import-commit", "import-embed", "backup-requests"])
  type      = "Microsoft.Storage/storageAccounts/queueServices/queues@2023-05-01"
  parent_id = "${azurerm_storage_account.main.id}/queueServices/default"
  name      = each.key
  body      = {}
}

moved {
  from = azapi_resource.export_requests
  to   = azapi_resource.queues["export-requests"]
}

moved {
  from = azapi_resource.verify_requests
  to   = azapi_resource.queues["verify-requests"]
}

moved {
  from = azapi_resource.import_queues["import-jobs"]
  to   = azapi_resource.queues["import-jobs"]
}

moved {
  from = azapi_resource.import_queues["import-commit"]
  to   = azapi_resource.queues["import-commit"]
}

moved {
  from = azapi_resource.import_queues["import-embed"]
  to   = azapi_resource.queues["import-embed"]
}

# Uploaded dumps and their page renders are only working files.
resource "azurerm_storage_management_policy" "imports" {
  storage_account_id = azurerm_storage_account.main.id

  rule {
    name    = "delete-old-versions"
    enabled = true
    filters {
      blob_types = ["blockBlob"]
    }
    actions {
      version {
        delete_after_days_since_creation = 30
      }
    }
  }

  rule {
    name    = "delete-old-imports"
    enabled = true
    filters {
      prefix_match = ["imports/"]
      blob_types   = ["blockBlob"]
    }
    actions {
      base_blob {
        delete_after_days_since_modification_greater_than = 14
      }
    }
  }

  rule {
    name    = "age-backups"
    enabled = true
    filters {
      prefix_match = ["backups/certprepper-"]
      blob_types   = ["blockBlob"]
    }
    actions {
      base_blob {
        tier_to_cool_after_days_since_modification_greater_than    = var.backup_cool_after_days > 0 ? var.backup_cool_after_days : null
        tier_to_archive_after_days_since_modification_greater_than = var.backup_archive_after_days > 0 ? var.backup_archive_after_days : null
        delete_after_days_since_modification_greater_than          = var.backup_delete_after_days > 0 ? var.backup_delete_after_days : null
      }
    }
  }
}

locals {
  # Who may do what with the data: the API reads and writes everything and queues exports; the PDF jobs store results.
  storage_roles = {
    api_blobs   = { role = "Storage Blob Data Contributor", principal = azurerm_user_assigned_identity.api.principal_id }
    api_queue   = { role = "Storage Queue Data Contributor", principal = azurerm_user_assigned_identity.api.principal_id }
    api_tables  = { role = "Storage Table Data Contributor", principal = azurerm_user_assigned_identity.api.principal_id }
    jobs_tables = { role = "Storage Table Data Contributor", principal = azurerm_user_assigned_identity.jobs.principal_id }
    jobs_blobs  = { role = "Storage Blob Data Contributor", principal = azurerm_user_assigned_identity.jobs.principal_id }
    jobs_queue  = { role = "Storage Queue Data Contributor", principal = azurerm_user_assigned_identity.jobs.principal_id }
  }
}

resource "azurerm_role_assignment" "storage" {
  for_each             = local.storage_roles
  scope                = azurerm_storage_account.main.id
  role_definition_name = each.value.role
  principal_id         = each.value.principal
}
