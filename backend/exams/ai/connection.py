"""The model server of one use (pdf, assistant, embeddings): the global MODEL_* settings overlaid with that use's own endpoint, key and provider."""

from dataclasses import dataclass

from django.conf import settings


@dataclass(frozen=True)
class Connection:
    endpoint: str
    api_key: str
    provider: str
    auth: str


def default():
    return Connection(
        settings.FOUNDRY_ENDPOINT, settings.FOUNDRY_API_KEY, settings.MODEL_PROVIDER, settings.FOUNDRY_AUTH
    )


def for_use(use):
    own = settings.MODEL_OVERRIDES.get(use, {})
    base = default()
    return Connection(
        own.get("endpoint", base.endpoint),
        own.get("api_key", base.api_key),
        own.get("provider", base.provider),
        "key" if own.get("api_key") else base.auth,  # a key of its own means no running identity for this use
    )


def deployment_for(use):
    return {
        "pdf": settings.FOUNDRY_PDF_DEPLOYMENT,
        "assistant": settings.FOUNDRY_ASSISTANT_DEPLOYMENT,
        "embeddings": settings.FOUNDRY_EMBEDDINGS_DEPLOYMENT,
    }[use]
