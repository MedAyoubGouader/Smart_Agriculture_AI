"""
Configuration partagée — Smart Agriculture AI.

Les valeurs propres à chaque poste (secrets, base de données, chemins) restent dans le fichier
`.env` à la racine du dépôt (modèle : `.env.example`).
"""

from datetime import timedelta
from pathlib import Path

import environ
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
PROJECT_DIR = BASE_DIR.parent  # racine du dépôt

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DJANGO_ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1", "[::1]"]),
    CORS_ALLOWED_ORIGINS=(list, ["http://localhost:5173", "http://127.0.0.1:5173"]),
)
environ.Env.read_env(PROJECT_DIR / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY", default="")
if not SECRET_KEY:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY manque dans .env. Voir README.md.")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS")

# Données
RAW_DATA_DIR = Path(env("RAW_DATA_DIR", default=str(PROJECT_DIR / "raw")))  # lecture seule
DATA_DIR = PROJECT_DIR / "data"  # data/geo, data/referentiels, data/modelling
# Sorties de Colab (prévisions, scores, historique, modèles) : lues seulement, jamais modifiées.
MODELLING_DIR = Path(env("MODELLING_DIR", default=str(DATA_DIR / "modelling")))
# Fichiers préparés pour l'import (ex. historique des céréales après 2020 tiré des CRDA).
PROCESSED_DIR = Path(env("PROCESSED_DIR", default=str(DATA_DIR / "processed")))

# Assistant agricole : clé et modèle dans .env seulement (la clé ne part jamais vers le navigateur).
ANTHROPIC_API_KEY = env("ANTHROPIC_API_KEY", default="")
ASSISTANT_MODELE = env("ASSISTANT_MODELE", default="")
ASSISTANT_EFFORT = env("ASSISTANT_EFFORT", default="medium")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Bibliothèques
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    # Applications du projet (une app = une fonctionnalité, créée à son étape avec startapp)
    "core.apps.CoreConfig",
    "comptes.apps.ComptesConfig",  # C1
    "referentiels.apps.ReferentielsConfig",  # C2 (gouvernorats, cultures, campagnes)
    "donnees.apps.DonneesConfig",  # C2 (rendements officiels passés)
    "exploitations.apps.ExploitationsConfig",  # C4 (mes exploitations, tableau de bord)
    "prediction.apps.PredictionConfig",  # C5 (prévisions importées, calculs, service de prédiction)
    "administration.apps.AdministrationConfig",  # C10 (tableau de bord administrateur)
    "meteo.apps.MeteoConfig",  # météo du jour (Open-Meteo), servira aussi à l'assistant
    "planning.apps.PlanningConfig",  # C8 (tâches des exploitations)
    "assistant.apps.AssistantConfig",  # C6 (assistant agricole : chat, conseils, plans à confirmer)
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "smartagriculture.urls"

# Templates : utilisés seulement par l'interface d'administration Django.
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "smartagriculture.wsgi.application"
ASGI_APPLICATION = "smartagriculture.asgi.application"

# PostgreSQL 18 classique (pas de PostGIS)
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("DB_NAME", default="smartagri"),
        "USER": env("DB_USER", default="smartagri"),
        "PASSWORD": env("DB_PASSWORD", default=""),
        "HOST": env("DB_HOST", default="localhost"),
        "PORT": env("DB_PORT", default="5432"),
    }
}

if env("DB_ENGINE", default="postgres") == "sqlite":
    DATABASES["default"] = {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db_omar.sqlite3",
    }

# Comptes (C1)
AUTH_USER_MODEL = "comptes.Utilisateur"
AUTHENTICATION_BACKENDS = ["comptes.backends.ConnexionBackend"]  # nom d'utilisateur ou e-mail

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "Africa/Tunis"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# API
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"]
    + (["rest_framework.renderers.BrowsableAPIRenderer"] if DEBUG else []),
    # Authentification par jeton JWT ; toute route est privée sauf mention AllowAny.
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
}

CORS_ALLOWED_ORIGINS = env("CORS_ALLOWED_ORIGINS")

# Log de toutes les requêtes SQL générées par l'ORM (comme dans le cours),
# activable en développement avec DJANGO_LOG_SQL=True dans .env
if DEBUG and env.bool("DJANGO_LOG_SQL", default=False):
    LOGGING = {
        "version": 1,
        "handlers": {
            "console": {"level": "DEBUG", "class": "logging.StreamHandler"},
        },
        "loggers": {
            "django.db.backends": {"level": "DEBUG", "handlers": ["console"]},
        },
    }
