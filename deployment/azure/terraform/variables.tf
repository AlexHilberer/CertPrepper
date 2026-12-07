variable "location" {
  description = "Azure region for everything in the resource group"
  type        = string
  default     = "westeurope"
}

variable "resource_group_name" {
  description = "The one resource group that holds every resource of this stack"
  type        = string
  default     = "rg-certprepper"
}

variable "entra_client_id" {
  description = "Application (client) id of the Entra app registration used for sign-in"
  type        = string
}

variable "entra_client_secret" {
  description = "Client secret of that registration; the Static Web App uses it to sign people in"
  type        = string
  sensitive   = true
}

variable "entra_admin_emails" {
  description = "Addresses that become admin when they sign in"
  type        = list(string)
  default     = []
}

variable "entra_admin_oids" {
  description = "Entra object ids that become admin when they sign in; when set, it replaces the weaker match by email"
  type        = list(string)
  default     = []
}

variable "image_tag" {
  description = "Tag of the exporter image the Container Apps jobs run"
  type        = string
  default     = "latest"
}

variable "function_max_instances" {
  description = "Upper limit of Function instances; 100 is the platform maximum, lower it to brake costs"
  type        = number
  default     = 100
}

variable "function_always_ready" {
  description = "Always-ready HTTP instances of the API Function (0 = scale to zero); each is billed for its memory (2 GB) around the clock with no free grant"
  type        = number
  default     = 0
}

variable "extra_tags" {
  description = "Tags the subscription adds to every resource (for example owner); declared here so Terraform stops removing them"
  type        = map(string)
  default     = {}
}

variable "backup_storage_account_id" {
  description = "Resource id of another storage account that receives the backups, so they survive the loss of this resource group; empty keeps them in the backups container of this account"
  type        = string
  default     = ""
}

variable "scheduled_jobs" {
  description = "Whether the weekly PDF rebuild job exists; turn off for a temporary deployment (before backup_enabled existed this also switched off the backup job)"
  type        = bool
  default     = true
}

variable "backup_enabled" {
  description = "Whether the weekly backup job exists, independent of scheduled_jobs; false removes it"
  type        = bool
  default     = true
}

variable "budget_resume_enabled" {
  description = "Whether the weekly job exists that queues imports again after the monthly model budget resets; false removes it"
  type        = bool
  default     = true
}

variable "create_backup_account" {
  description = "Create a separate storage account for the backups (see backup_account.tf); ignored when backup_storage_account_id is set"
  type        = bool
  default     = false
}

variable "backup_account_replication" {
  description = "Replication of the separate backup account (GRS or ZRS)"
  type        = string
  default     = "GRS"

  validation {
    condition     = contains(["GRS", "ZRS"], var.backup_account_replication)
    error_message = "backup_account_replication must be GRS or ZRS."
  }
}

variable "backup_schedule" {
  description = "Cron expression (UTC) of the weekly backup job"
  type        = string
  default     = "0 3 * * 6"
}

variable "entra_tenant_id" {
  description = "Tenant of the Entra app registration when it differs from the subscription's tenant"
  type        = string
  default     = ""
}

variable "model_provider" {
  description = "Where the models come from: foundry (the Azure AI Foundry resource of this deployment) or external (any OpenAI-compatible provider; no Foundry resources are created)"
  type        = string
  default     = "foundry"

  validation {
    condition     = contains(["foundry", "external"], var.model_provider)
    error_message = "model_provider must be foundry or external."
  }
}

variable "model_endpoint" {
  description = "Base URL of the external provider, for example https://api.openai.com/v1"
  type        = string
  default     = ""
}

variable "model_name" {
  description = "Chat model of the external provider (used for every purpose unless model_pdf_name or model_assistant_name is set)"
  type        = string
  default     = ""
}

variable "model_embeddings_name" {
  description = "Embeddings model of the external provider"
  type        = string
  default     = ""
}

variable "model_api_key" {
  description = "API key of the external provider; stored in Key Vault"
  type        = string
  default     = ""
  sensitive   = true
}

variable "model_pdf_name" {
  description = "Chat model of the PDF reader (and verifier, image text) with an external provider; empty uses model_name"
  type        = string
  default     = ""
}

variable "model_assistant_name" {
  description = "Chat model of the assistants (answer lookup, voice, question helper) with an external provider; empty uses model_name"
  type        = string
  default     = ""
}

variable "model_pdf_endpoint" {
  description = "Own base URL for the PDF use with an external provider; empty uses model_endpoint"
  type        = string
  default     = ""
}

variable "model_assistant_endpoint" {
  description = "Own base URL for the assistant use with an external provider; empty uses model_endpoint"
  type        = string
  default     = ""
}

variable "model_embeddings_endpoint" {
  description = "Own base URL for the embeddings use with an external provider; empty uses model_endpoint"
  type        = string
  default     = ""
}

variable "model_pdf_api_key" {
  description = "Own API key for the PDF use with an external provider; empty uses model_api_key; stored in Key Vault"
  type        = string
  default     = ""
  sensitive   = true
}

variable "model_assistant_api_key" {
  description = "Own API key for the assistant use with an external provider; empty uses model_api_key; stored in Key Vault"
  type        = string
  default     = ""
  sensitive   = true
}

variable "model_embeddings_api_key" {
  description = "Own API key for the embeddings use with an external provider; empty uses model_api_key; stored in Key Vault"
  type        = string
  default     = ""
  sensitive   = true
}

variable "import_agent_url" {
  description = "Responses endpoint of the import hosted agent (printed by deploy.sh agents); empty switches the import dispatchers off"
  type        = string
  default     = ""
}

variable "verify_agent_url" {
  description = "Responses endpoint of the question verifier hosted agent (printed by deploy.sh agents verify); empty switches the dispatcher off"
  type        = string
  default     = ""
}

variable "backup_cool_after_days" {
  description = "Days after creation until a backup archive moves to the Cool tier; 0 disables this step"
  type        = number
  default     = 30

  validation {
    condition     = var.backup_cool_after_days >= 0 && var.backup_cool_after_days == floor(var.backup_cool_after_days)
    error_message = "backup_cool_after_days must be a whole number, 0 or more."
  }
}

variable "backup_archive_after_days" {
  description = "Days after creation until a backup archive moves to the Archive tier (it must be rehydrated before a restore); 0 disables this step"
  type        = number
  default     = 90

  validation {
    condition     = var.backup_archive_after_days >= 0 && var.backup_archive_after_days == floor(var.backup_archive_after_days)
    error_message = "backup_archive_after_days must be a whole number, 0 or more."
  }
}

variable "backup_delete_after_days" {
  description = "Days after creation until a backup archive is deleted; 0 disables this step"
  type        = number
  default     = 365

  validation {
    condition     = var.backup_delete_after_days >= 0 && var.backup_delete_after_days == floor(var.backup_delete_after_days)
    error_message = "backup_delete_after_days must be a whole number, 0 or more."
  }
}
