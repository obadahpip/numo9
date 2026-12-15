"""Automated test settings."""

import base64
import hashlib
import json

from .base import *  # noqa: F403
from .base import FIELD_ENCRYPTION_KEYS, INSTALLED_APPS
from .database import database
from .env import env_list, env_str

# Test/CI-only: `manage.py lintmigrations` (S-01-T08) and the test-only app with concrete
# models for abstract bases such as OrgOwnedModel (A-01-T02).
INSTALLED_APPS = [*INSTALLED_APPS, "django_migration_linter", "tests.testapp"]
# The test-only app is held to the OrgOwnedModel rule too (A-01-T08).
TENANCY_BUSINESS_APP_PREFIXES = ("numo9.", "tests.")
# ...and the test-only API views to the permission-declaration check (A-03-T05).
RBAC_VIEW_MODULE_PREFIXES = ("numo9.", "tests.")
# Third-party migrations (django-allauth, A-02) are reviewed upstream, not by our linter.
MIGRATION_LINTER_OPTIONS = {
    "exclude_apps": ["account", "headless", "mfa", "usersessions", "django_celery_beat"],
    # Reviewed (A-03-T07): User.public_id is added nullable, filled row by row, then made
    # required + unique in one migration. The linter flags the NOT NULL / UNIQUE steps; they are
    # safe here — every existing row is filled first, and in Phase 0 there is no production
    # deployment whose old code could insert users while the migration runs.
    # Reviewed (U-04-T02): the billing columns of entitlements_subscription are new and empty for
    # every row, so the partial unique index on stripe_subscription_id (non-empty values only) and
    # the customer index build on an index of blanks; the table has one row per organisation.
    # Reviewed (B-03-T05): contacts.external_id is new and "" on every existing row, and the
    # unique constraint is partial (non-empty values only), so adding it can't fail or rewrite.
    # Reviewed (H-01-T04): items.sku and items.barcode are new (0003) and NULL on every existing
    # row; the code was already unique for items not archived, and the migration renames the
    # archived duplicates before the unconditional unique index is built (items table is small).
    # Reviewed (FN-01-T07…T12): finance_loan is new on the FN-01 branch and empty when the later
    # FN-01 migrations add its columns; their foreign-key indexes and the partial unique index
    # on the disbursement entry build on an empty table.
    # Reviewed (M-01-T15): people_worker is new on the M-01 branch; external_id is "" on every
    # existing row and its unique constraint is partial (non-empty values only), as B-03-T05.
    # Reviewed (N-03-T02): payroll_payrunitem.kind widens from varchar(10) to varchar(16) — a
    # metadata-only change in PostgreSQL (no rewrite, no lock beyond the ALTER); the payroll
    # tables are new in Phase 3 with no production rows.
    "ignore_name": [
        "0002_user_public_id",
        "0004_subscription_billing",
        "0013_external_id",
        "0004_remove_item_items_item_code_unique_and_more",
        "0003_loan_disbursement",
        "0004_loan_existing",
        "0005_loan_revolving_loanevent",
        "0006_worker_external_id",
        "0009_pay_item_types",
    ],
}

SECRET_KEY = env_str("DJANGO_SECRET_KEY", "test-insecure-secret-key")
DEBUG = False
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", ["testserver", "localhost"])

# NUMO9_DB_POOL=pgbouncer runs the suite through PgBouncer in transaction mode (S-06-T01).
DATABASES = {"default": database(env_str("DATABASE_URL", "sqlite://:memory:"), conn_max_age=0)}
# The read replica (S-06-T10) as a test mirror of the primary: its own connection to the same
# test database (tests/test_replica_routing.py).
DATABASES["replica"] = {**DATABASES["default"], "TEST": {"MIRROR": "default"}}

# Fast hashing in tests only (tests/test_auth_signup.py checks the Argon2id configuration of base).
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
# No calls to the Pwned Passwords API from tests (the validator is tested with a stub).
BREACHED_PASSWORD_CHECK = False
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

# Celery (A-08-T01): in-process broker and results, so tests run a real worker thread without a
# Redis server (tests/test_celery.py). The Redis integration test runs when
# NUMO9_TEST_REDIS_URL is set.
# The worker-restart test (A-08-T09) starts real worker processes on a Redis broker:
# NUMO9_TEST_CELERY_BROKER_URL points them (and only them) at it.
CELERY_BROKER_URL = env_str("NUMO9_TEST_CELERY_BROKER_URL", "memory://")
CELERY_RESULT_BACKEND = "cache+memory://"
# Usage metering (S-06-T07): in-process stream; tests/test_metering.py also runs on Redis when
# NUMO9_TEST_REDIS_URL is set.
METERING_REDIS_URL = ""
# Per-organisation rate limit (S-06-T05): off for the suite (tests make bursts of requests per
# organisation); tests/test_rate_limit.py turns it on, in-process and on Redis when
# NUMO9_TEST_REDIS_URL is set.
NUMO9_ORG_RATE_LIMIT_ENABLED = False
NUMO9_RATE_LIMIT_REDIS_URL = ""
# Exceptions engine (K-09-T05): no incremental job per posting in the suite (tests count the jobs
# they start); tests/test_assurance_runner.py turns it on.
NUMO9_ASSURANCE_ON_POSTING = False

# Field encryption (S-03-T04): a fixed key derived from a public label when none is configured —
# for local data only; never valid in staging/prod (they require NUMO9_FIELD_ENCRYPTION_KEYS).
if not FIELD_ENCRYPTION_KEYS:
    FIELD_ENCRYPTION_KEYS = json.dumps(
        {"test-local": base64.b64encode(hashlib.sha256(b"numo9-test-field-key").digest()).decode()}
    )
    FIELD_ENCRYPTION_ACTIVE_KEY = "test-local"

# Job tray event stream (A-08-T06): fast and short in tests.
JOBS_SSE_POLL_SECONDS = 0.02
JOBS_SSE_MAX_SECONDS = 1.0

# Hypercare support (T-05H-T05): issues go to the in-process memory tracker, never to GitHub.
NUMO9_SUPPORT_TRACKER = "memory"
