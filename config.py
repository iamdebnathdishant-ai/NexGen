import os
import secrets
import sys
from datetime import timedelta
from urllib.parse import urlparse, unquote
from dotenv import load_dotenv

# Load environment variables from .env file if present
load_dotenv(override=True)


def _parse_mysql_url(url_str):
    """Parse optional mysql:// URL (common on cloud PaaS hosts) into connection parts."""
    if not url_str:
        return {}
    try:
        parsed = urlparse(url_str)
        if not parsed.scheme.startswith('mysql'):
            return {}
        return {
            'host': parsed.hostname,
            'port': parsed.port,
            'user': unquote(parsed.username) if parsed.username else None,
            'password': unquote(parsed.password) if parsed.password else None,
            'database': parsed.path.lstrip('/') if parsed.path else None,
        }
    except Exception:
        return {}


_URL_CFG = _parse_mysql_url(
    os.environ.get('MYSQL_URL') or os.environ.get('DATABASE_URL') or os.environ.get('JAWSDB_URL')
)
_ENV_SECRET_KEY = os.environ.get('SECRET_KEY')
_FLASK_DEBUG = os.environ.get('FLASK_DEBUG', 'False').lower() == 'true'

if not _ENV_SECRET_KEY and not _FLASK_DEBUG:
    print(
        "[Config Warning] SECRET_KEY environment variable is not set; using an ephemeral key. "
        "Set a fixed SECRET_KEY before running multiple production WSGI workers.",
        file=sys.stderr,
    )


class Config:
    """Base application configuration (supports local .env and remote cloud environments)."""
    SECRET_KEY = _ENV_SECRET_KEY or secrets.token_hex(32)
    FLASK_DEBUG = _FLASK_DEBUG
    USE_PROXY_FIX = os.environ.get('USE_PROXY_FIX', 'False').lower() == 'true'

    # Application Branding
    APP_NAME = "NexGen"
    APP_TAGLINE = "NexGen – Online Examination Platform"
    COLLEGE_NAME = "Diploma in Computer Science & Engineering"

    # MySQL Database Configuration (environment variables or MYSQL_URL/DATABASE_URL)
    MYSQL_HOST = os.environ.get('MYSQL_HOST') or _URL_CFG.get('host') or 'localhost'
    MYSQL_PORT = int(os.environ.get('MYSQL_PORT') or _URL_CFG.get('port') or 3306)
    MYSQL_USER = os.environ.get('MYSQL_USER') or _URL_CFG.get('user') or 'root'
    MYSQL_PASSWORD = (
        os.environ.get('MYSQL_PASSWORD')
        if os.environ.get('MYSQL_PASSWORD') is not None
        else (_URL_CFG.get('password') or '')
    )
    MYSQL_DB = os.environ.get('MYSQL_DB') or _URL_CFG.get('database') or 'online_examination_system'
    MYSQL_SSL_CA = os.environ.get('MYSQL_SSL_CA', '').strip() or None
    MYSQL_SSL_DISABLED = os.environ.get('MYSQL_SSL_DISABLED', 'False').lower() == 'true'
    MYSQL_POOL_SIZE = int(os.environ.get('MYSQL_POOL_SIZE', 5))

    # Session & Cookie Security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = os.environ.get('SESSION_COOKIE_SECURE', 'False').lower() == 'true'
    SESSION_COOKIE_SAMESITE = 'Lax'
    PERMANENT_SESSION_LIFETIME = timedelta(hours=4)

    # CSRF Protection (Flask-WTF)
    WTF_CSRF_ENABLED = True
    WTF_CSRF_METHODS = ['POST', 'PUT', 'PATCH', 'DELETE']
    WTF_CSRF_TIME_LIMIT = 3600 * 4  # Match 4-hour exam/session lifetime
    WTF_CSRF_HEADERS = ['X-CSRFToken', 'X-CSRF-Token']

    # Upload Limits
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB max limit
