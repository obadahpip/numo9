"""Local development settings."""

import base64
import hashlib
import json

import dj_database_url

from .base import *  # noqa: F403
from .base import BASE_DIR, FIELD_ENCRYPTION_KEYS, FRONTEND_URL, INSTALLED_APPS
from .env import env_bool, env_list, env_str

# Dev-only tooling (not installed in runtime images).
INSTALLED_APPS = [*INSTALLED_APPS, "django_migration_linter"]

SECRET_KEY = env_str("DJANGO_SECRET_KEY", "dev-insecure-secret-key-do-not-use-in-production")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", ["localhost", "127.0.0.1", "[::1]"])
# The web app (Next.js dev server) forwards /api/v1 and /_allauth here (A-02-T10), so unsafe
# requests carry the web app's Origin, not the backend's: trust it for the CSRF origin check.
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", [FRONTEND_URL])

_DEFAULT_DB_URL = "sqlite:///" + (BASE_DIR / "db.sqlite3").as_posix()

DATABASES = {
    "default": dj_database_url.parse(env_str("DATABASE_URL", _DEFAULT_DB_URL), conn_max_age=60)
}

# Field encryption (S-03-T04): a fixed key derived from a public label when none is configured —
# for local data only; never valid in staging/prod (they require NUMO9_FIELD_ENCRYPTION_KEYS).
if not FIELD_ENCRYPTION_KEYS:
    FIELD_ENCRYPTION_KEYS = json.dumps(
        {"dev-local": base64.b64encode(hashlib.sha256(b"numo9-dev-field-key").digest()).decode()}
    )
    FIELD_ENCRYPTION_ACTIVE_KEY = "dev-local"

# allauth headless OpenAPI description at /_allauth/openapi.html (A-02), dev only.
HEADLESS_SERVE_SPECIFICATION = True

# Webhook endpoints on localhost / the LAN (a local webhook sink), W-01-T22 — dev only.
NUMO9_WEBHOOKS_ALLOW_PRIVATE = True
