"""Request headers for the model server: a bearer key (OpenAI-style), an API key, or a bearer token a provider function supplies."""

from django.conf import settings
from django.utils.module_loading import import_string

from exams.ai import connection


def bearer_token():
    return import_string(settings.MODEL_TOKEN_PROVIDER)()


def headers(conn=None):
    conn = conn or connection.default()
    if conn.provider == "openai":
        return {"Authorization": f"Bearer {conn.api_key}", "Content-Type": "application/json"}
    if conn.auth == "token":
        return {"Authorization": f"Bearer {bearer_token()}", "Content-Type": "application/json"}
    return {"api-key": conn.api_key, "Content-Type": "application/json"}


def is_configured(conn=None):
    """True when a key is set or a token provider is used; an OpenAI-style server may need no key."""
    conn = conn or connection.default()
    if conn.provider == "openai":
        return bool(conn.endpoint)
    return conn.auth == "token" or bool(conn.api_key)
