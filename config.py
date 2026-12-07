"""Application configuration with server-locked pricing, Render/PostgreSQL, and SMTP OTP support."""

import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _normalize_database_url(raw_url: str) -> str:
    """Normalize Render/Heroku 'postgres://' URLs for SQLAlchemy 2.0 + psycopg2."""
    if raw_url.startswith("postgres://"):
        return raw_url.replace("postgres://", "postgresql+psycopg2://", 1)
    if raw_url.startswith("postgresql://") and "+psycopg2" not in raw_url:
        return raw_url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return raw_url


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY") or os.urandom(32).hex()

    # Database: SQLite by default for dev, PostgreSQL via DATABASE_URL on Render
    _default_db = f"sqlite:///{BASE_DIR / 'data' / 'advanced_itt.db'}"
    SQLALCHEMY_DATABASE_URI = _normalize_database_url(os.environ.get("DATABASE_URL") or _default_db)
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # Server-locked pricing & payment constants (NEVER overridable from client input)
    FIXED_SUBSCRIPTION_PRICE_INR = 29
    ORIGINAL_SUBSCRIPTION_PRICE_INR = 49
    CURRENCY_CODE = "INR"
    FREE_TRIAL_LIMIT = 5
    UPI_ID = os.environ.get("UPI_ID", "panchalvivek1005-1@okaxis")
    UPI_PAYEE_NAME = os.environ.get("UPI_PAYEE_NAME", "Vivek Panchal")
    WHATSAPP_NUMBER = os.environ.get("WHATSAPP_NUMBER", "918830049935")

    # Private upload storage (outside static/ so screenshots are never publicly browsable)
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER") or str(BASE_DIR / "uploads" / "payment_screenshots")
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB max upload
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

    # Session & Cookie Security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=12)
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600

    # Google OAuth 2.0
    GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
    GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
    GOOGLE_DISCOVERY_URL = "https://accounts.google.com/.well-known/openid-configuration"

    # SMTP Email & OTP Verification
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", "587"))
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")
    MAIL_FROM = os.environ.get("MAIL_FROM", "") or os.environ.get("MAIL_USERNAME", "noreply@example.com")
    OTP_EXPIRY_MINUTES = 10

    # Rate Limiting
    RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")

    # ICAI Scraper
    ICAI_SCRAPE_TIMEOUT = 10
    ICAI_CACHE_TTL_SECONDS = 1800  # 30 minutes


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
    SESSION_COOKIE_SECURE = False
    MAIL_SERVER = ""
