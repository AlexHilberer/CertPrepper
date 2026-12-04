# Where the models come from: the Foundry resource of this deployment, or an external OpenAI-compatible provider.
locals {
  use_foundry = var.model_provider == "foundry"

  foundry_names = local.use_foundry ? {
    endpoint   = azurerm_cognitive_account.foundry[0].endpoint
    embeddings = azurerm_cognitive_deployment.embeddings[0].name
    pdf        = azurerm_cognitive_deployment.pdf[0].name
    assistant  = azurerm_cognitive_deployment.assistant[0].name
  } : null

  # The API's model settings; the key of an external provider is a Key Vault reference.
  model_settings = local.use_foundry ? {
    FOUNDRY_ENDPOINT              = local.foundry_names.endpoint
    FOUNDRY_AUTH                  = "entra"
    FOUNDRY_EMBEDDINGS_DEPLOYMENT = local.foundry_names.embeddings
    FOUNDRY_PDF_DEPLOYMENT        = local.foundry_names.pdf
    FOUNDRY_ASSISTANT_DEPLOYMENT  = local.foundry_names.assistant
    } : {
    MODEL_PROVIDER              = "openai"
    MODEL_ENDPOINT              = var.model_endpoint
    MODEL_NAME                  = var.model_name
    MODEL_EMBEDDINGS_DEPLOYMENT = var.model_embeddings_name
    MODEL_API_KEY               = local.vault_reference["model-api-key"]
  }

  # The same for jobs: a secret_name refers to a secret block of the job.
  model_env = local.use_foundry ? [
    { name = "FOUNDRY_AUTH", value = "entra" },
    { name = "FOUNDRY_ENDPOINT", value = local.foundry_names.endpoint },
    { name = "FOUNDRY_EMBEDDINGS_DEPLOYMENT", value = local.foundry_names.embeddings },
    ] : [
    { name = "MODEL_PROVIDER", value = "openai" },
    { name = "MODEL_ENDPOINT", value = var.model_endpoint },
    { name = "MODEL_NAME", value = var.model_name },
    { name = "MODEL_EMBEDDINGS_DEPLOYMENT", value = var.model_embeddings_name },
    { name = "MODEL_API_KEY", secret_name = "model-api-key" },
  ]
  model_secrets = local.use_foundry ? [] : ["model-api-key"]
}

check "external_model_is_complete" {
  assert {
    condition     = local.use_foundry || (var.model_endpoint != "" && var.model_name != "" && var.model_embeddings_name != "" && var.model_api_key != "")
    error_message = "With model_provider = external, set model_endpoint, model_name, model_embeddings_name and model_api_key."
  }
}
