"""Environment-driven settings."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(os.environ.get("STATIC_DIR", BASE_DIR.parent / "web" / "static"))
DATA_FILE = Path(os.environ.get("DATA_FILE", BASE_DIR / "data" / "db.json"))

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
USE_POSTGRES = bool(DATABASE_URL)

# Render sets RENDER=true. Treat that, or ENV=production, as production.
IS_PRODUCTION = (
    os.environ.get("RENDER", "").lower() == "true"
    or os.environ.get("ENV", "").lower() == "production"
)

MIN_SECRET_LENGTH = 32
_jwt_secret = os.environ.get("JWT_SECRET", "").strip()
if not _jwt_secret:
    if IS_PRODUCTION:
        raise RuntimeError("JWT_SECRET must be set in production.")
    # Dev only: random per-process secret, so there is no guessable default.
    _jwt_secret = secrets.token_hex(32)
elif IS_PRODUCTION and len(_jwt_secret) < MIN_SECRET_LENGTH:
    # HS256 keys shorter than 32 bytes are weak. Render's generateValue is longer.
    raise RuntimeError(f"JWT_SECRET must be at least {MIN_SECRET_LENGTH} characters in production.")
JWT_SECRET = _jwt_secret

COOKIE_NAME = "fm_token"
TOKEN_TTL_SECONDS = 30 * 24 * 60 * 60
COOKIE_SECURE = IS_PRODUCTION

# Staff feed protection. If unset in production the feed is disabled (403).
STORE_STAFF_KEY = os.environ.get("STORE_STAFF_KEY", "").strip()
PORT = int(os.environ.get("PORT", "4000"))

# Optional: the store's WhatsApp number. When set (and valid) the shop shows a chat button.
WHATSAPP_NUMBER = os.environ.get("WHATSAPP_NUMBER", "").strip()
# One-time first owner (used only when no owner exists yet; remove these once the owner has signed in).
FIRST_OWNER_NAME = os.environ.get("FIRST_OWNER_NAME", "").strip()
FIRST_OWNER_EMAIL = os.environ.get("FIRST_OWNER_EMAIL", "").strip()
FIRST_OWNER_PHONE = os.environ.get("FIRST_OWNER_PHONE", "").strip()
FIRST_OWNER_PASSWORD = os.environ.get("FIRST_OWNER_PASSWORD", "")

# Hosted Postgres needs SSL. Set PGSSLMODE=disable only for a local, non-SSL database.
PG_SSL = False if os.environ.get("PGSSLMODE", "").lower() == "disable" else "require"

# ---- Monnify (dynamic bank transfer for "pay before delivery") -------------------
# Credentials come from the backend environment only. Nothing here is ever sent to a browser.
MONNIFY_API_KEY = os.environ.get("MONNIFY_API_KEY", "").strip()
MONNIFY_SECRET_KEY = os.environ.get("MONNIFY_SECRET_KEY", "").strip()
MONNIFY_CONTRACT_CODE = os.environ.get("MONNIFY_CONTRACT_CODE", "").strip()
MONNIFY_BASE_URL = os.environ.get("MONNIFY_BASE_URL", "").strip().rstrip("/")

MONNIFY_SANDBOX_URL = "https://sandbox.monnify.com"
# Deliberately one-way: a production URL stays inert until someone sets this switch on purpose.
MONNIFY_ALLOW_PRODUCTION = os.environ.get("MONNIFY_ALLOW_PRODUCTION", "").strip().lower() == "true"
MONNIFY_IS_SANDBOX = MONNIFY_BASE_URL == MONNIFY_SANDBOX_URL

MONNIFY_CONFIGURED = bool(
    MONNIFY_API_KEY and MONNIFY_SECRET_KEY and MONNIFY_CONTRACT_CODE and MONNIFY_BASE_URL
)
# Why Monnify is switched off, in words a human can act on. Empty when it is usable.
MONNIFY_DISABLED_REASON = ""
if not MONNIFY_CONFIGURED:
    MONNIFY_DISABLED_REASON = "Monnify is not configured on this server."
elif not MONNIFY_IS_SANDBOX and not MONNIFY_ALLOW_PRODUCTION:
    MONNIFY_DISABLED_REASON = (
        "Monnify is pointed at a non-sandbox host and production payments are not enabled."
    )
MONNIFY_READY = MONNIFY_CONFIGURED and not MONNIFY_DISABLED_REASON

# Delivery is free while the goods subtotal is at or below this amount. Strictly above it the
# customer's area fee applies. Compared on the goods, never on the final total.
FREE_DELIVERY_UP_TO = 15_000

# Dynamic accounts are short-lived (Monnify allows at most 2400 seconds). We treat an account
# as spent a little early so a customer never transfers into one that dies mid-transfer.
MONNIFY_ACCOUNT_SECONDS = 2400
MONNIFY_EXPIRY_MARGIN_SECONDS = 30
