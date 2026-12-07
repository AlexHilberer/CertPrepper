"""Request headers for the model server: a bearer key (OpenAI-style), a Foundry API key, or an Entra token of the running identity."""

from functools import lru_cache

from django.conf import settings

from exams.ai import connection

SCOPE = "https://cognitiveservices.azure.com/.default"


@lru_cache(maxsize=1)
def credential():
    from azure.identity import DefaultAzureCredential

    return DefaultAzureCredential(managed_identity_client_id=settings.AZURE_CLIENT_ID or None)


def headers(conn=None):
    conn = conn or connection.default()
    if conn.provider == "openai":
        return {"Authorization": f"Bearer {conn.api_key}", "Content-Type": "application/json"}
    if conn.auth == "entra":
        return {"Authorization": f"Bearer {credential().get_token(SCOPE).token}", "Content-Type": "application/json"}
    return {"api-key": conn.api_key, "Content-Type": "application/json"}


def is_configured(conn=None):
    """True when a key is set or the Entra identity is used; an OpenAI-style server may need no key."""
    conn = conn or connection.default()
    if conn.provider == "openai":
        return bool(conn.endpoint)
    return conn.auth == "entra" or bool(conn.api_key)
