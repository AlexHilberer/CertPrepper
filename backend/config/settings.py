import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from .system_config import setting

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get("DEBUG", "0") == "1"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY is required")
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1,backend").split(",")

INSTALLED_APPS = [
    "rest_framework",
    "exams",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "exams.accounts.identity.UserMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
    }
]

# Data lives in the stores the three *_BACKEND settings name; there is no Django database.
DATABASES = {}
SESSION_ENGINE = "django.contrib.sessions.backends.signed_cookies"
STORAGE_PREFIX = os.environ.get("STORAGE_PREFIX", "")
STORE_BACKEND = os.environ.get("STORE_BACKEND", "postgres")
BLOB_BACKEND = os.environ.get("BLOB_BACKEND", "filesystem")
QUEUE_BACKEND = os.environ.get("QUEUE_BACKEND", "postgres")
POSTGRES_DSN = os.environ.get("POSTGRES_DSN", "")
BLOB_ROOT = os.environ.get("BLOB_ROOT", "/blobs")
BACKUP_SCHEDULE_TEXT = os.environ.get("BACKUP_SCHEDULE_TEXT", "Saturdays at 03:00 UTC")
if "postgres" in f"{STORE_BACKEND}{QUEUE_BACKEND}" and not POSTGRES_DSN:
    raise ImproperlyConfigured("Set POSTGRES_DSN (postgresql://user:password@host:5432/database)")
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

MEDIA_URL = "/api/media/"
UPLOAD_URL = "/api/uploads/"

AUTH_PROVIDER = os.environ.get("AUTH_PROVIDER", "local")
PUBLIC_URL = os.environ.get("PUBLIC_URL", "http://localhost:5173").rstrip("/")
CSRF_TRUSTED_ORIGINS = [PUBLIC_URL]
if not DEBUG:
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

EXPORT_SERVICE_TOKEN = os.environ.get("EXPORT_SERVICE_TOKEN", "")
MCP_PUBLIC_URL = os.environ.get("MCP_PUBLIC_URL", "").rstrip("/")

REST_FRAMEWORK = {
    "EXCEPTION_HANDLER": "exams.core.exceptions.handle_exception",
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_AUTHENTICATION_CLASSES": ["exams.accounts.identity.UserAuthentication"],
    "UNAUTHENTICATED_USER": "exams.accounts.identity.Anonymous",
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
}


def model_env(name, default=""):
    """MODEL_<name> wins: a Foundry hosted agent may not set FOUNDRY_* variables itself."""
    return os.environ.get(f"MODEL_{name}", os.environ.get(f"FOUNDRY_{name}", default))


FOUNDRY_ENDPOINT = model_env("ENDPOINT")
FOUNDRY_API_KEY = model_env("API_KEY")
MODEL_PROVIDER = model_env("PROVIDER", "foundry")  # "openai" talks to any OpenAI-compatible server
if MODEL_PROVIDER not in ("foundry", "openai"):
    raise ImproperlyConfigured(f"MODEL_PROVIDER must be 'foundry' or 'openai', not {MODEL_PROVIDER!r}")
FOUNDRY_AUTH = model_env(
    "AUTH", "key"
)  # "token" signs the model calls with the bearer token MODEL_TOKEN_PROVIDER returns
MODEL_TOKEN_PROVIDER = os.environ.get("MODEL_TOKEN_PROVIDER", "")  # dotted path of a function returning that token
FOUNDRY_EMBEDDINGS_DEPLOYMENT = model_env("EMBEDDINGS_DEPLOYMENT")
MODEL_NAME = model_env("NAME")  # one chat model for every use; the two settings below override it
FOUNDRY_PDF_DEPLOYMENT = model_env("PDF_DEPLOYMENT", MODEL_NAME or "pdf")
FOUNDRY_ASSISTANT_DEPLOYMENT = model_env("ASSISTANT_DEPLOYMENT", MODEL_NAME or "assistant")
# A use may have its own server: MODEL_<USE>_ENDPOINT, _API_KEY and _PROVIDER; what is left empty comes from the settings above.
MODEL_OVERRIDES = {}
for _use in ("pdf", "assistant", "embeddings"):
    _own = {key: model_env(f"{_use.upper()}_{key.upper()}") for key in ("endpoint", "api_key", "provider")}
    MODEL_OVERRIDES[_use] = {key: value for key, value in _own.items() if value}
    if MODEL_OVERRIDES[_use].get("provider", "openai") not in ("foundry", "openai"):
        raise ImproperlyConfigured(f"MODEL_{_use.upper()}_PROVIDER must be 'foundry' or 'openai'")
FOUNDRY_CHAT_TOKENS_PER_MINUTE = int(
    os.environ.get("FOUNDRY_CHAT_TOKENS_PER_MINUTE", setting("llm", "chat_tokens_per_minute"))
)
SIMILARITY_THRESHOLD = float(os.environ.get("SIMILARITY_THRESHOLD", setting("similarity", "threshold")))
SIMILARITY_STRONG = float(os.environ.get("SIMILARITY_STRONG", setting("similarity", "strong_threshold")))

# Pieces of a large upload arrive as raw request bodies of up to 8 MB.
DATA_UPLOAD_MAX_MEMORY_SIZE = 9 * 1024 * 1024
