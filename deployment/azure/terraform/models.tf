# Where the models come from: the Foundry resource of this deployment, or an external OpenAI-compatible provider.
locals {
  use_foundry = var.model_provider == "foundry"

  foundry_names = local.use_foundry ? {
    endpoint   = azurerm_cognitive_account.foundry[0].endpoint
    embeddings = azurerm_cognitive_deployment.embeddings[0].name
    pdf        = azurerm_cognitive_deployment.pdf[0].name
    assistant  = azurerm_cognitive_deployment.assistant[0].name
  } : null

  # With an external provider each use (pdf, assistant, embeddings) may have its own endpoint and key; empty means the global ones.
  use_endpoints = {
    pdf        = var.model_pdf_endpoint
    assistant  = var.model_assistant_endpoint
    embeddings = var.model_embeddings_endpoint
  }
  use_key_vars = {
    pdf        = var.model_pdf_api_key
    assistant  = var.model_assistant_api_key
    embeddings = var.model_embeddings_api_key
  }
  own_key_uses   = [for use, key in local.use_key_vars : use if nonsensitive(key != "")]
  has_global_key = nonsensitive(var.model_api_key != "")
  # Names that differ from model_name.
  use_names = { for use, name in { MODEL_PDF_DEPLOYMENT = var.model_pdf_name, MODEL_ASSISTANT_DEPLOYMENT = var.model_assistant_name } : use => name if name != "" }

  # The API's model settings; the keys of an external provider are Key Vault references.
  model_settings = local.use_foundry ? {
    FOUNDRY_ENDPOINT              = local.foundry_names.endpoint
    FOUNDRY_AUTH                  = "entra"
    FOUNDRY_EMBEDDINGS_DEPLOYMENT = local.foundry_names.embeddings
    FOUNDRY_PDF_DEPLOYMENT        = local.foundry_names.pdf
    FOUNDRY_ASSISTANT_DEPLOYMENT  = local.foundry_names.assistant
    } : merge({
      MODEL_PROVIDER              = "openai"
      MODEL_ENDPOINT              = var.model_endpoint
      MODEL_NAME                  = var.model_name
      MODEL_EMBEDDINGS_DEPLOYMENT = var.model_embeddings_name
    },
    local.has_global_key ? { MODEL_API_KEY = local.vault_reference["model-api-key"] } : {},
    { for use in local.own_key_uses : "MODEL_${upper(use)}_API_KEY" => local.vault_reference["model-${use}-api-key"] },
    { for use, endpoint in local.use_endpoints : "MODEL_${upper(use)}_ENDPOINT" => endpoint if endpoint != "" },
    local.use_names,
  )

  # The same for jobs: a secret_name refers to a secret block of the job.
  model_env = local.use_foundry ? [
    { name = "FOUNDRY_AUTH", value = "entra" },
    { name = "FOUNDRY_ENDPOINT", value = local.foundry_names.endpoint },
    { name = "FOUNDRY_EMBEDDINGS_DEPLOYMENT", value = local.foundry_names.embeddings },
    ] : concat([
      { name = "MODEL_PROVIDER", value = "openai" },
      { name = "MODEL_ENDPOINT", value = var.model_endpoint },
      { name = "MODEL_NAME", value = var.model_name },
      { name = "MODEL_EMBEDDINGS_DEPLOYMENT", value = var.model_embeddings_name },
    ],
    local.has_global_key ? [{ name = "MODEL_API_KEY", secret_name = "model-api-key" }] : [],
    [for use in local.own_key_uses : { name = "MODEL_${upper(use)}_API_KEY", secret_name = "model-${use}-api-key" }],
    [for use, endpoint in local.use_endpoints : { name = "MODEL_${upper(use)}_ENDPOINT", value = endpoint } if endpoint != ""],
    [for name, value in local.use_names : { name = name, value = value }],
  )
  model_secrets = local.use_foundry ? [] : concat(
    local.has_global_key ? ["model-api-key"] : [],
    [for use in local.own_key_uses : "model-${use}-api-key"],
  )
}

check "external_model_is_complete" {
  assert {
    condition = local.use_foundry || (
      alltrue([
        for use in ["pdf", "assistant", "embeddings"] :
        (local.use_endpoints[use] != "" || var.model_endpoint != "") && (contains(local.own_key_uses, use) || local.has_global_key)
      ])
      && (var.model_name != "" || (var.model_pdf_name != "" && var.model_assistant_name != ""))
      && var.model_embeddings_name != ""
    )
    error_message = "With model_provider = external, every use (pdf, assistant, embeddings) needs an endpoint and an API key, its own or the global model_endpoint and model_api_key, and chat models via model_name or model_pdf_name plus model_assistant_name; model_embeddings_name is always needed."
  }
}
