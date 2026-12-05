"""Django settings for the SecondChance project."""
import os
import sys
from pathlib import Path

import dj_database_url
from django.contrib.messages import constants as message_constants
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')


def get_env(name, default=None, required=False):
    value = os.getenv(name, default)
    if required and not value:
        raise ImproperlyConfigured(
            f'Set the {name} environment variable. Copy .env.example to .env first.'
        )
    return value


def get_list(name, default=''):
    return [item.strip() for item in get_env(name, default).split(',') if item.strip()]


SECRET_KEY = get_env('DJANGO_SECRET_KEY', required=True)
DEBUG = get_env('DJANGO_DEBUG', 'False').lower() == 'true'
RUNNING_TESTS = len(sys.argv) > 1 and sys.argv[1] == 'test'

ALLOWED_HOSTS = get_list('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1')
# Full origins with https://, for example https://secondchance-marzan.onrender.com
CSRF_TRUSTED_ORIGINS = get_list('DJANGO_CSRF_TRUSTED_ORIGINS')

# Render sets this variable to the site's own host name, so the domain is trusted automatically.
RENDER_HOST = get_env('RENDER_EXTERNAL_HOSTNAME')
if RENDER_HOST:
    ALLOWED_HOSTS.append(RENDER_HOST)
    CSRF_TRUSTED_ORIGINS.append(f'https://{RENDER_HOST}')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'accounts',
    'pipeline',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'secondchance.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'secondchance.wsgi.application'

# PostgreSQL only (Supabase or local). The URL comes from .env, never from the code.
DATABASES = {
    'default': dj_database_url.parse(
        get_env('DATABASE_URL', required=True),
        conn_max_age=0,
    )
}

AUTH_USER_MODEL = 'accounts.User'
LOGIN_URL = 'accounts:login'
LOGIN_REDIRECT_URL = 'accounts:dashboard'
LOGOUT_REDIRECT_URL = 'accounts:login'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Manila'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'   # `collectstatic` copies everything here; WhiteNoise serves it

STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage'},
}

# Production security. Off while DEBUG is on (local work) and while the tests run.
# To look at the production-mode site on your own PC over plain http, set DJANGO_FORCE_HTTPS=False.
FORCE_HTTPS = get_env('DJANGO_FORCE_HTTPS', 'True').lower() == 'true'
if not DEBUG and not RUNNING_TESTS and FORCE_HTTPS:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')   # the host terminates HTTPS
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 3600

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Map Django message levels to Bootstrap alert colors.
MESSAGE_TAGS = {message_constants.ERROR: 'danger'}
