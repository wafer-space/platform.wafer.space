# ruff: noqa: ERA001, E501
"""Base settings to build other settings files upon."""

from pathlib import Path
from typing import Any

import environ
from django.core.exceptions import ImproperlyConfigured

from config import formats as date_formats

BASE_DIR = Path(__file__).resolve(strict=True).parent.parent.parent
# wafer_space/
APPS_DIR = BASE_DIR / "wafer_space"
env = environ.Env()

READ_DOT_ENV_FILE = env.bool("DJANGO_READ_DOT_ENV_FILE", default=True)
if READ_DOT_ENV_FILE and (BASE_DIR / ".env").exists():
    # OS environment variables take precedence over variables from .env
    env.read_env(str(BASE_DIR / ".env"))


def required_host_list(var: str) -> list[str]:
    """Return a non-empty host allowlist from a comma-separated env variable.

    Fails fast (``ImproperlyConfigured``) when the variable is unset, empty, or
    contains only blanks/commas. Without this, ``env.list`` returns ``[]`` for
    an empty value and the app would boot with an unusable ``ALLOWED_HOSTS``,
    rejecting every request at runtime with ``DisallowedHost`` (issue #267).
    """
    hosts = [host.strip() for host in env.list(var) if host.strip()]
    if not hosts:
        msg = f"{var} must be set to a non-empty, comma-separated list of hosts."
        raise ImproperlyConfigured(msg)
    return hosts


# GENERAL
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#debug
DEBUG = None

# Local time zone. Choices are
# http://en.wikipedia.org/wiki/List_of_tz_zones_by_name
# though not all of them may be available with every OS.
# In Windows, this must be set to your system time zone.
TIME_ZONE = "UTC"

# https://docs.djangoproject.com/en/dev/ref/settings/#language-code
LANGUAGE_CODE = "en-us"
# https://docs.djangoproject.com/en/dev/ref/settings/#languages
# from django.utils.translation import gettext_lazy as _
# LANGUAGES = [
#     ('en', _('English')),
#     ('fr-fr', _('French')),
#     ('pt-br', _('Portuguese')),
# ]

# https://docs.djangoproject.com/en/dev/ref/settings/#site-id
SITE_ID = 1

# Site URL for email templates and absolute URLs
# Must be set in each environment (dev, pytest, stage, prod)
SITE_URL: str | None = None

# SHA-256 (hex) of the bearer token that may read /shuttles/<name>/run-sheet.json,
# the data manage-run-gsheet syncs into a run's spreadsheet. None disables
# the page (404). Set in prod from the RUN_SHEET_TOKEN_SHA256 secret.
RUN_SHEET_TOKEN_SHA256: str | None = None

# SHA-256 (hex) of the bearer token that may POST to
# /shuttles/<name>/set-slot.json (scripts/set_slot.py) to place a project in a
# slot. A separate token from the run-sheet one: that one only reads. None
# disables the endpoint (404). Set in stage and prod from the
# SLOT_API_TOKEN_SHA256 secret (each from its own secrets repo).
SLOT_API_TOKEN_SHA256: str | None = None

# Deploy target identifier displayed in page footer (alongside hostname and git commit)
# Set via DEPLOY_TARGET in .env file (optional, e.g., "staging", "prod-us-east-1")
DEPLOY_TARGET: str | None = env("DEPLOY_TARGET", default=None)

# https://docs.djangoproject.com/en/dev/ref/settings/#use-i18n
USE_I18N = True

# https://docs.djangoproject.com/en/dev/ref/settings/#use-tz
USE_TZ = True

# https://docs.djangoproject.com/en/dev/ref/settings/#locale-paths
LOCALE_PATHS = [str(BASE_DIR / "locale")]

# Date formats: day first or ISO 8601, never month first (#412).
# https://docs.djangoproject.com/en/dev/ref/settings/#format-module-path
# Django's own en and ml formats are month first; config/formats replaces them.
FORMAT_MODULE_PATH = ["config.formats"]
# Locales with no format of their own fall back to these.
DATE_FORMAT = date_formats.DATE_FORMAT
DATETIME_FORMAT = date_formats.DATETIME_FORMAT
TIME_FORMAT = date_formats.TIME_FORMAT
YEAR_MONTH_FORMAT = date_formats.YEAR_MONTH_FORMAT
MONTH_DAY_FORMAT = date_formats.MONTH_DAY_FORMAT
SHORT_DATE_FORMAT = date_formats.SHORT_DATE_FORMAT
SHORT_DATETIME_FORMAT = date_formats.SHORT_DATETIME_FORMAT

# DATABASES
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#databases

DATABASES = {
    "default": env.db(
        "DATABASE_URL",
        default="postgres:///wafer_space",
    ),
}
DATABASES["default"]["ATOMIC_REQUESTS"] = True
# https://docs.djangoproject.com/en/stable/ref/settings/#std:setting-DEFAULT_AUTO_FIELD
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# CACHES
# ------------------------------------------------------------------------------
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "wafer-space-cache",
    },
}

# URLS
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#root-urlconf
ROOT_URLCONF = "config.urls"
# https://docs.djangoproject.com/en/dev/ref/settings/#wsgi-application
WSGI_APPLICATION = "config.wsgi.application"

# APPS
# ------------------------------------------------------------------------------
DJANGO_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.sites",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # "django.contrib.humanize", # Handy template tags
    "django.contrib.admin",
    "django.forms",
]
THIRD_PARTY_APPS = [
    "crispy_forms",
    "crispy_bootstrap5",
    "allauth",
    "allauth.account",
    "allauth.mfa",
    "allauth.socialaccount",
    # Social providers
    "allauth.socialaccount.providers.github",
    "allauth.socialaccount.providers.gitlab",
    "allauth.socialaccount.providers.openid_connect",  # LinkedIn uses OpenID Connect
    "allauth.socialaccount.providers.google",
    "allauth.socialaccount.providers.discord",
    # Background job processing
    "django_celery_results",
    # History tracking
    "simple_history",
]

LOCAL_APPS = [
    "wafer_space.core",
    "wafer_space.users",
    "wafer_space.legal",
    "wafer_space.notifications",
    "wafer_space.referrals",
    "wafer_space.projects",
    "wafer_space.shuttles",
    "wafer_space.coupons",
]
# https://docs.djangoproject.com/en/dev/ref/settings/#installed-apps
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

# MIGRATIONS
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#migration-modules
MIGRATION_MODULES = {"sites": "wafer_space.contrib.sites.migrations"}

# AUTHENTICATION
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#authentication-backends
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]
# https://docs.djangoproject.com/en/dev/ref/settings/#auth-user-model
AUTH_USER_MODEL = "users.User"
# https://docs.djangoproject.com/en/dev/ref/settings/#login-redirect-url
LOGIN_REDIRECT_URL = "users:redirect"
# https://docs.djangoproject.com/en/dev/ref/settings/#login-url
LOGIN_URL = "account_login"

# PASSWORDS
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#password-hashers
PASSWORD_HASHERS = [
    # https://docs.djangoproject.com/en/dev/topics/auth/passwords/#using-argon2-with-django
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
]
# https://docs.djangoproject.com/en/dev/ref/settings/#auth-password-validators
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# MIDDLEWARE
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#middleware
MIDDLEWARE = [
    # First, so every later middleware/view sees the real visitor IP
    "wafer_space.core.middleware.RealClientIPMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "wafer_space.legal.middleware.TOSAcceptanceMiddleware",
    # History tracking - captures user for each change
    "simple_history.middleware.HistoryRequestMiddleware",
]

# STATIC
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#static-root
STATIC_ROOT = str(BASE_DIR / "staticfiles")
# https://docs.djangoproject.com/en/dev/ref/settings/#static-url
STATIC_URL = "/static/"
# https://docs.djangoproject.com/en/dev/ref/contrib/staticfiles/#std:setting-STATICFILES_DIRS
STATICFILES_DIRS = [str(APPS_DIR / "static")]
# https://docs.djangoproject.com/en/dev/ref/contrib/staticfiles/#staticfiles-finders
STATICFILES_FINDERS = [
    "django.contrib.staticfiles.finders.FileSystemFinder",
    "django.contrib.staticfiles.finders.AppDirectoriesFinder",
]

# MEDIA
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#media-root
MEDIA_ROOT = str(APPS_DIR / "media")
# https://docs.djangoproject.com/en/dev/ref/settings/#media-url
# Nothing serves MEDIA_URL: user files are private and are downloaded only
# through permission-checked views (wafer_space/projects/file_serving.py).
MEDIA_URL = "/media/"
# When set, those views answer with an X-Accel-Redirect to this nginx
# `internal` location (an alias of MEDIA_ROOT) and nginx sends the file.
# When None, Django streams the file itself (dev and tests, no nginx).
MEDIA_X_ACCEL_REDIRECT_PREFIX: str | None = None

# TEMPLATES
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#templates
TEMPLATES = [
    {
        # https://docs.djangoproject.com/en/dev/ref/settings/#std:setting-TEMPLATES-BACKEND
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # https://docs.djangoproject.com/en/dev/ref/settings/#dirs
        "DIRS": [str(APPS_DIR / "templates")],
        # https://docs.djangoproject.com/en/dev/ref/settings/#app-dirs
        "APP_DIRS": True,
        "OPTIONS": {
            # https://docs.djangoproject.com/en/dev/ref/settings/#template-context-processors
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.template.context_processors.i18n",
                "django.template.context_processors.media",
                "django.template.context_processors.static",
                "django.template.context_processors.tz",
                "django.contrib.messages.context_processors.messages",
                "wafer_space.users.context_processors.allauth_settings",
                "wafer_space.contrib.git_info.git_info",
                "wafer_space.contrib.hostname_info.hostname_info",
            ],
        },
    },
]

# https://docs.djangoproject.com/en/dev/ref/settings/#form-renderer
FORM_RENDERER = "django.forms.renderers.TemplatesSetting"

# http://django-crispy-forms.readthedocs.io/en/latest/install.html#template-packs
CRISPY_TEMPLATE_PACK = "bootstrap5"
CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap5"

# FIXTURES
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#fixture-dirs
FIXTURE_DIRS = (str(APPS_DIR / "fixtures"),)

# SECURITY
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#session-cookie-httponly
SESSION_COOKIE_HTTPONLY = True
# https://docs.djangoproject.com/en/dev/ref/settings/#csrf-cookie-httponly
CSRF_COOKIE_HTTPONLY = True
# https://docs.djangoproject.com/en/dev/ref/settings/#x-frame-options
X_FRAME_OPTIONS = "DENY"
# Rewrite REMOTE_ADDR from the X-Real-IP header set by nginx
# (wafer_space.core.middleware.RealClientIPMiddleware, issue #274). Off by
# default; only stage/prod -- where nginx is the sole ingress -- turn it on.
TRUST_X_REAL_IP = False

# EMAIL
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#email-backend
EMAIL_BACKEND: str | None = None
# https://docs.djangoproject.com/en/dev/ref/settings/#email-timeout
EMAIL_TIMEOUT = 5

DEFAULT_FROM_EMAIL = "wafer.space Platform <noreply@platform.wafer.space>"
SERVER_EMAIL = DEFAULT_FROM_EMAIL
EMAIL_SUBJECT_PREFIX = "[wafer.space] "
ACCOUNT_EMAIL_SUBJECT_PREFIX = EMAIL_SUBJECT_PREFIX

# ADMIN
# ------------------------------------------------------------------------------
# Django Admin URL.
ADMIN_URL = "admin/"
# https://docs.djangoproject.com/en/dev/ref/settings/#admins
ADMINS = [("""Tim 'mithro' Ansell""", "tim@wafer.space")]
# https://docs.djangoproject.com/en/dev/ref/settings/#managers
MANAGERS = ADMINS
# https://cookiecutter-django.readthedocs.io/en/latest/settings.html#other-environment-settings
# Force the `admin` sign in process to go through the `django-allauth` workflow
DJANGO_ADMIN_FORCE_ALLAUTH = env.bool("DJANGO_ADMIN_FORCE_ALLAUTH", default=False)

# LOGGING
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#default-exception-reporter-filter
# Django only redacts settings by *name*; this subclass also scrubs
# ``scheme://user:password@`` credentials from string values so that
# CELERY_BROKER_URL (which embeds the DB password) is safe in admin emails.
DEFAULT_EXCEPTION_REPORTER_FILTER = (
    "wafer_space.core.debug.CredentialScrubbingReporterFilter"
)
# RateLimitedAdminEmailHandler's one email per error signature per hour is
# shared by every process, through the core.AdminEmailClaim table (issue
# #450). Off only in pytest.py.
ADMIN_EMAIL_RATE_LIMIT_SHARED = True
# https://docs.djangoproject.com/en/dev/ref/settings/#logging
# See https://docs.djangoproject.com/en/dev/topics/logging for
# more details on how to customize your logging configuration.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "%(levelname)s %(asctime)s %(module)s %(process)d %(thread)d %(message)s",
        },
    },
    "handlers": {
        "console": {
            "level": "DEBUG",
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
    },
    "root": {"level": "INFO", "handlers": ["console"]},
}


def deployed_logging() -> dict[str, Any]:
    """LOGGING for prod and stage, where errors email ADMINS (issue #293).

    The wafer_space logger is at INFO, like root: a logger's level is
    checked before its records propagate, so ERROR here dropped every
    wafer_space.* INFO and WARNING record before it reached the console or
    the Celery worker log (issue #434). The mail_admins handler's own
    ERROR level keeps the email to errors.
    """
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {
            "require_debug_false": {"()": "django.utils.log.RequireDebugFalse"}
        },
        "formatters": {
            "verbose": {
                "format": (
                    "%(levelname)s %(asctime)s %(module)s %(process)d "
                    "%(thread)d %(message)s"
                ),
            },
        },
        "handlers": {
            # Rate-limited: at most one email per error signature per hour,
            # so a repeating failure (e.g. a periodic task erroring every few
            # minutes) cannot flood ADMINS. See issue #293.
            "mail_admins": {
                "level": "ERROR",
                "filters": ["require_debug_false"],
                "class": "wafer_space.core.log.RateLimitedAdminEmailHandler",
            },
            "console": {
                "level": "DEBUG",
                "class": "logging.StreamHandler",
                "formatter": "verbose",
            },
        },
        "root": {"level": "INFO", "handlers": ["console"]},
        "loggers": {
            "django.request": {
                "handlers": ["mail_admins"],
                "level": "ERROR",
                "propagate": True,
            },
            "django.security.DisallowedHost": {
                "level": "ERROR",
                "handlers": ["console", "mail_admins"],
                "propagate": True,
            },
            # Application errors (logger.error/logger.exception anywhere
            # under wafer_space.*, including Celery tasks and the
            # task_failure bridge in config/celery.py) email ADMINS, and
            # every record from INFO up propagates to root's console and
            # the Celery worker log. Celery's root-logger hijack in workers
            # does not touch explicitly-configured loggers, so this works in
            # web and worker processes alike. See issue #293: metadata
            # fetches failed every 5 minutes for a month with no email.
            "wafer_space": {
                "handlers": ["mail_admins"],
                "level": "INFO",
                "propagate": True,
            },
        },
    }


# django-allauth
# ------------------------------------------------------------------------------
ACCOUNT_ALLOW_REGISTRATION = env.bool("DJANGO_ACCOUNT_ALLOW_REGISTRATION", True)
# https://docs.allauth.org/en/latest/account/configuration.html
ACCOUNT_LOGIN_METHODS = {"username"}
# https://docs.allauth.org/en/latest/account/configuration.html
ACCOUNT_SIGNUP_FIELDS = ["email*", "username*", "password1*", "password2*"]
# https://docs.allauth.org/en/latest/account/configuration.html
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
# https://docs.allauth.org/en/latest/account/configuration.html
ACCOUNT_ADAPTER = "wafer_space.users.adapters.AccountAdapter"
# https://docs.allauth.org/en/latest/account/forms.html
ACCOUNT_FORMS = {"signup": "wafer_space.users.forms.UserSignupForm"}
# https://docs.allauth.org/en/latest/socialaccount/configuration.html
SOCIALACCOUNT_ADAPTER = "wafer_space.users.adapters.SocialAccountAdapter"
# https://docs.allauth.org/en/latest/socialaccount/configuration.html
SOCIALACCOUNT_FORMS = {"signup": "wafer_space.users.forms.UserSocialSignupForm"}

# Social Account Providers Configuration
# ------------------------------------------------------------------------------
SOCIALACCOUNT_PROVIDERS = {
    "github": {
        "APP": {
            "client_id": None,
            "secret": None,
        },
        "SCOPE": [
            "user:email",
        ],
        "VERIFIED_EMAIL": True,
    },
    "gitlab": {
        "APP": {
            "client_id": None,
            "secret": None,
        },
        "SCOPE": [
            "read_user",
            "email",
        ],
        "VERIFIED_EMAIL": True,
    },
    "google": {
        "APP": {
            "client_id": None,
            "secret": None,
        },
        "SCOPE": [
            "profile",
            "email",
        ],
        "AUTH_PARAMS": {
            "access_type": "online",
        },
        "VERIFIED_EMAIL": True,
    },
    "openid_connect": {
        "APPS": [
            {
                "provider_id": "linkedin",
                "name": "LinkedIn",
                "client_id": None,
                "secret": None,
                "settings": {
                    "server_url": "https://www.linkedin.com/oauth",
                },
            }
        ],
        # OpenID Connect scope is automatically handled by the provider
        # LinkedIn requires: openid, profile, email
    },
    "discord": {
        "APP": {
            "client_id": None,
            "secret": None,
        },
        "SCOPE": [
            "identify",
            "email",
        ],
        "VERIFIED_EMAIL": True,
    },
}

# Auto-link social accounts to existing email accounts
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_EMAIL_VERIFICATION = "none"  # Use email from social provider if verified
SOCIALACCOUNT_LOGIN_ON_GET = (
    True  # Skip intermediate confirmation page before OAuth redirect
)

# Enable email-based authentication and automatic account linking
# This allows users to login with any OAuth provider that has a matching verified email
# and automatically connects the social account to their existing account
SOCIALACCOUNT_EMAIL_AUTHENTICATION = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True

# Celery Configuration
# ------------------------------------------------------------------------------
# IMPORTANT: This project uses PostgreSQL as the Celery broker via SQLAlchemy.
# Redis and RabbitMQ are BANNED - they add unnecessary deployment complexity
# for a project that will never operate at scale requiring dedicated message brokers.
# Convert DATABASE_URL to sqla+postgresql:// format for Celery broker
_database_url = env("DATABASE_URL", default="postgres:///wafer_space")
if _database_url.startswith("postgres://"):
    _database_url = _database_url.replace("postgres://", "postgresql://", 1)
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default=f"sqla+{_database_url}")
CELERY_RESULT_BACKEND = "django-db"
CELERY_CACHE_BACKEND = "django-cache"

# Celery task configuration
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE
CELERY_ENABLE_UTC = True

# Task routing and execution
# Tasks without an explicit queue, including Celery's built-in
# celery.backend_cleanup that beat schedules daily at 04:00 to enforce
# CELERY_RESULT_EXPIRES, go to this queue. Celery's own default ("celery")
# has no deployed worker, so backend_cleanup never ran and the result table
# grew without bound (issue #382). none:ro:default is the catch-all worker
# (database only, read-only filesystem).
CELERY_TASK_DEFAULT_QUEUE = "none:ro:default"
CELERY_TASK_ALWAYS_EAGER = False  # Set to True for synchronous testing
CELERY_TASK_EAGER_PROPAGATES = True

# Task result configuration
# Results expire after 1 hour; backend_cleanup deletes them daily, so a row
# lives between 1 and 25 hours. This must stay above CELERY_TASK_TIME_LIMIT:
# cleanup deletes by date_done regardless of state, and
# checks_cleanup_stale_pending_tasks reads a STARTED row as "still running"
# until it is older than the hard time limit (then its worker died, #183).
# The deployed workers run the default prefork pool, which enforces the time
# limit; the Procfile's solo/threads pools (development only) do not.
CELERY_RESULT_EXPIRES = 3600
# Store each result's task name (and args, kwargs and worker) on its
# TaskResult row. checks_orch_stalled finds checks_running's results by
# task_name, which django-celery-results writes only when this is on
# (issue #426). The arguments are database ids, an image digest and a slot
# size: no secrets or personal data, and they already sit in kombu_message.
CELERY_RESULT_EXTENDED = True
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 30 * 60  # 30 minutes hard time limit
CELERY_TASK_SOFT_TIME_LIMIT = 25 * 60  # 25 minutes soft time limit

# Worker pool process recycling (issue #309)
# Prefork pool processes accumulate memory indefinitely (2-3.5GB RSS each in
# prod after ~9 days). Recycling a child after N tasks or ~1GiB RSS returns
# that memory to the OS; the replacement happens after the in-flight task
# completes, so long-running tasks are never interrupted.
CELERY_WORKER_MAX_TASKS_PER_CHILD = 100
# Checked after each task against *peak* RSS (getrusage ru_maxrss), so a
# child whose task transiently spiked past the limit is recycled even if
# the memory was since freed.
CELERY_WORKER_MAX_MEMORY_PER_CHILD = 1024 * 1024  # kB (~1GiB peak RSS)

# Broker watchdog (issue #426, wafer_space/core/broker_watchdog.py)
# A worker whose consumer stops taking messages stays alive, so systemd
# shows it running. Every worker's main process polls the broker, and exits
# (CRITICAL to ADMINS, then exit code 70 for systemd to restart it) once a
# message has waited this long with nothing taken and no task running.
# A running task never counts, however long it runs; this is how long an
# idle worker may leave a message waiting. From checks-orch's log on
# 16 Oct 2026 (hetzner-ansible NOTE 28 B2): after deploy 1's kombu purge,
# messages reached the worker within 5.5 s of being sent (p99 2.3 s), and
# the longest any checks_* task ran was 24.3 s, even in the queue-bloat
# era (#382). 5 minutes is about 12 times that.
WORKER_WEDGE_EXIT_SECONDS = 5 * 60
WORKER_WEDGE_POLL_SECONDS = 30
# checks_orch_stalled (issue #426) emails ADMINS once checks_running, which
# checks-orch runs every 15 s, has recorded no result for this long. Gaps
# between checks_running completions on 16 Oct 2026 (hetzner-ansible NOTE
# 28 B2): after deploy 1's kombu purge, n=2869, p50 13.3 s, p99 19.6 s and
# max 27.7 s. Before it, the worst were 384 s (the queue-bloat era, #382)
# and 626 s (the purge, workers stopped). 10 minutes stays quiet in normal
# running and fires in real outages like those.
CHECKS_ORCH_STALL_ALERT_SECONDS = 10 * 60

# Download task configuration
# Celery retry settings for download tasks (built-in retry mechanism)
DOWNLOAD_TASK_MAX_RETRIES = 2  # Total of 3 attempts (initial + 2 retries)
DOWNLOAD_TASK_RETRY_BASE_DELAY_SECONDS = 60  # 1 minute base delay
DOWNLOAD_TASK_RETRY_BACKOFF_MULTIPLIER = 2  # Exponential backoff: 60s, 120s

# Download state verification configuration
# Fallback system to detect orphaned tasks and recover from queue loss
DOWNLOAD_STATE_CHECK_INTERVAL_SECONDS = 60.0  # Check every 1 minute

# MEDIA_ROOT/temp sweep (issue #364): staging directories left by killed
# workers are removed once nothing in them has changed for this long. It
# must exceed the longest a task may run (CELERY_TASK_TIME_LIMIT, enforced
# by the deployed prefork workers) so a live task's directory is never
# taken; download staging also needs its file to have no download or retry
# in progress. An ERROR is logged above the reclaim threshold.
TEMP_SWEEP_INTERVAL_SECONDS = 60.0 * 60  # Hourly
TEMP_SWEEP_MIN_AGE_SECONDS = 6 * 60 * 60  # 6 hours (time limit is 30 min)
TEMP_SWEEP_ALERT_BYTES = 10 * 1024 * 1024 * 1024  # 10 GiB in one sweep

# Docker client configuration
# ------------------------------------------------------------------------------
# Timeout for Docker SDK HTTP client (default 60s is too short for some operations)
DOCKER_CLIENT_TIMEOUT = 300  # 5 minutes

# Precheck (Manufacturability Checking) configuration
# See: Design document for manufacturability checking implementation
PRECHECK_DOCKER_IMAGE = "ghcr.io/wafer-space/gf180mcu-precheck:latest"
PRECHECK_TIMEOUT_SECONDS = 20 * 60 * 60  # 20 hours hard limit
PRECHECK_SOFT_TIMEOUT_BUFFER = 60 * 60  # 1 hour buffer before hard limit
PRECHECK_SCAN_INTERVAL_SECONDS = 30.0  # Scan for files ready to check every 30s

# Per-check container memory policy (applied in tasks_checks.do_starting):
# the soft limit (Docker mem_reservation, cgroup memory.low) is the expected
# working set; the hard limit (mem_limit) is ALWAYS 2x the soft limit as a
# runaway backstop, and swap is disabled (memswap_limit == mem_limit).
PRECHECK_MEM_SOFT_LIMIT_GB = 32

# Docker server configuration
# Servers are selected in priority order (lowest number = highest priority)
# Override in environment-specific settings
DOCKER_SERVERS: list[dict[str, str | int]] = []

# Celery Beat periodic tasks
CELERY_BEAT_SCHEDULE = {
    # Download recovery
    "ensure-download-tasks-queued": {
        "task": "wafer_space.projects.tasks_download.ensure_download_tasks_queued",
        "schedule": DOWNLOAD_STATE_CHECK_INTERVAL_SECONDS,
    },
    # Orphaned MEDIA_ROOT/temp staging directories (issue #364)
    "sweep-orphaned-temp-dirs": {
        "task": "wafer_space.projects.tasks_download.sweep_orphaned_temp_dirs",
        "schedule": TEMP_SWEEP_INTERVAL_SECONDS,
    },
    # Manufacturability check creation (creates checks for verified files)
    "checks-create": {
        "task": "wafer_space.projects.tasks_checks.checks_create",
        "schedule": 15.0,
    },
    # Manufacturability check lifecycle - polling architecture (15s intervals)
    # Each task polls for checks in a specific state and advances them to the next state
    "checks-pending": {
        "task": "wafer_space.projects.tasks_checks.checks_pending",
        "schedule": 15.0,
    },
    "checks-dispatching": {
        "task": "wafer_space.projects.tasks_checks.checks_dispatching",
        "schedule": 15.0,
    },
    "checks-starting": {
        "task": "wafer_space.projects.tasks_checks.checks_starting",
        "schedule": 15.0,
    },
    "checks-running": {
        "task": "wafer_space.projects.tasks_checks.checks_running",
        "schedule": 15.0,
    },
    "checks-analyzing": {
        "task": "wafer_space.projects.tasks_checks.checks_analyzing",
        "schedule": 15.0,
    },
    "checks-cancelling": {
        "task": "wafer_space.projects.tasks_checks.checks_cancelling",
        "schedule": 15.0,
    },
    # Alerts when checks-orch stops running the dispatchers above (issue #426)
    "checks-orch-stalled": {
        "task": "wafer_space.projects.tasks_checks.checks_orch_stalled",
        "schedule": 60.0,
    },
    # Cleanup and retry tasks (60s intervals)
    "checks-retry": {
        "task": "wafer_space.projects.tasks_checks.checks_retry",
        "schedule": 60.0,
    },
    "checks-cleanup-orphaned-docker": {
        "task": "wafer_space.projects.tasks_checks.checks_cleanup_orphaned_docker",
        "schedule": 60.0,
        # A run blocked on a stalled Docker API holds its worker for up to
        # DOCKER_CLIENT_TIMEOUT (300 s). Discard beat runs queued behind it
        # instead of letting them pile up and race on removes (issue #474).
        "options": {"expires": 55},
    },
    "checks-cleanup-stale-files": {
        "task": "wafer_space.projects.tasks_checks.checks_cleanup_stale_files",
        "schedule": 60.0,
    },
    "checks-cleanup-stale-pending-tasks": {
        "task": "wafer_space.projects.tasks_checks.checks_cleanup_stale_pending_tasks",
        "schedule": 60.0,
    },
    "checks-cleanup-superseded": {
        "task": "wafer_space.projects.tasks_checks.checks_cleanup_superseded",
        "schedule": 60.0,
    },
    "checks-drc-update-requeue": {
        "task": "wafer_space.projects.tasks_checks.checks_drc_update_requeue",
        "schedule": 60.0,
    },
    # Precheck revision tracking
    "revisions-needs-fetching": {
        "task": "wafer_space.projects.tasks_revisions.revisions_needs_fetching",
        "schedule": 300.0,  # Every 5 minutes
    },
}

# File Download and Processing Configuration
# ------------------------------------------------------------------------------
# Maximum file size limits for downloads and content extraction
MAX_DOWNLOAD_SIZE = 100 * 1024 * 1024 * 1024  # 100GB raw download
MAX_EXTRACTED_SIZE = 10 * 1024 * 1024 * 1024  # 10GB after extraction/decompression
# Characters of a check's processing log that pages and the polling JSON show;
# the full log is behind projects:check_log (issue #308).
LOG_TAIL_CHARS = 64 * 1024
# Characters per database read when projects:check_log streams a log that has
# no saved file yet (a running check).
CHECK_LOG_STREAM_CHARS = 1024 * 1024

# GitHub API Configuration
# ------------------------------------------------------------------------------
# GitHub Personal Access Token for Actions artifact downloads
# Requires 'actions:read' permission scope
# Must be set via environment variable when downloading GitHub artifacts
GITHUB_TOKEN = env("GITHUB_TOKEN", default=None)

# Your stuff...
# ------------------------------------------------------------------------------
