"""Where and how a model request is sent: the Foundry shape (API-key header, deployment paths), or any OpenAI-compatible server."""

from urllib.parse import quote

from exams.ai import connection

CHAT_API_VERSION = "2025-04-01-preview"
EMBEDDINGS_API_VERSION = "2024-10-21"


def is_openai(conn=None):
    return (conn or connection.default()).provider == "openai"


def base(conn=None):
    return (conn or connection.default()).endpoint.rstrip("/")


def chat_url(deployment, conn=None):
    if is_openai(conn):
        return f"{base(conn)}/chat/completions"
    return f"{base(conn)}/openai/deployments/{quote(deployment)}/chat/completions?api-version={CHAT_API_VERSION}"


def embeddings_url(deployment, conn=None):
    if is_openai(conn):
        return f"{base(conn)}/embeddings"
    return f"{base(conn)}/openai/deployments/{quote(deployment)}/embeddings?api-version={EMBEDDINGS_API_VERSION}"


def chat_body(body, model, conn=None):
    """Foundry takes the model from the URL; OpenAI-style servers want it in the body, a `system` role and no reasoning effort."""
    if not is_openai(conn):
        return body
    messages = [
        {**message, "role": "system"} if message["role"] == "developer" else message for message in body["messages"]
    ]
    return {
        **{key: value for key, value in body.items() if key != "reasoning_effort"},
        "messages": messages,
        "model": model,
    }


def embeddings_body(body, model, conn=None):
    return {**body, "model": model} if is_openai(conn) else body
