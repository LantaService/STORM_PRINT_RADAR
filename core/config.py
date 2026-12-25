# -*- coding: utf-8 -*-
"""Centralized configuration for STORM PRINT RADAR (Local & External Network)."""

import os
from typing import List


def _load_dotenv(env_path: str) -> None:
    """Load optional KEY=VALUE pairs from .env without overwriting existing environment vars."""
    if not os.path.isfile(env_path):
        return
    try:
        with open(env_path, "r", encoding="utf-8", errors="ignore") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                key = k.strip()
                val = v.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = val
    except Exception:
        pass


APP_NAME = "STORM PRINT RADAR"
APP_VERSION = "2.4.0"

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_load_dotenv(os.path.join(BASE_DIR, ".env"))

DATA_DIR = os.path.abspath(os.environ.get("RADAR_DATA_DIR") or os.path.join(BASE_DIR, "data"))
STATIC_DIR = os.path.join(BASE_DIR, "static")
INCOMING_PRICES_DIR = os.path.join(DATA_DIR, "incoming_prices")
LEGACY_CACHE_PATH = os.path.join(DATA_DIR, "catalog_cache.json")
DB_PATH = os.path.join(DATA_DIR, "radar.db")
FEEDS_REGISTRY_PATH = os.path.join(DATA_DIR, "b2b_feeds.json")

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(INCOMING_PRICES_DIR, exist_ok=True)

HOST = os.environ.get("RADAR_HOST", "0.0.0.0")
# Honor standard cloud PaaS PORT (Render, Railway, Fly.io) first, then RADAR_PORT
PORT = int(os.environ.get("PORT") or os.environ.get("RADAR_PORT", "8765"))

# Public / External Network Settings
PUBLIC_URL = os.environ.get("RADAR_PUBLIC_URL", "").strip().rstrip("/")
_raw_cors = os.environ.get("RADAR_CORS_ORIGINS", "*").strip()
CORS_ORIGINS: List[str] = [x.strip().rstrip("/") for x in _raw_cors.split(",") if x.strip()] or ["*"]
TRUST_PROXY = os.environ.get("RADAR_TRUST_PROXY", "1").strip().lower() not in ("0", "false", "no")
SECURE_COOKIES = os.environ.get("RADAR_SECURE_COOKIES", "auto").strip().lower()
ALLOW_REGISTER = os.environ.get("RADAR_ALLOW_REGISTER", "1").strip().lower() not in ("0", "false", "no")
ADMIN_TOKEN = os.environ.get("RADAR_ADMIN_TOKEN", "").strip()
REQUIRE_AUTH_PUBLIC = os.environ.get("RADAR_REQUIRE_AUTH_PUBLIC", "1").strip().lower() not in ("0", "false", "no")
VERIFY_SSL = os.environ.get("RADAR_VERIFY_SSL", "1").strip().lower() not in ("0", "false", "no")
SCRAPER_SSL_FALLBACK = os.environ.get("RADAR_SCRAPER_SSL_FALLBACK", "1").strip().lower() not in ("0", "false", "no")

# Rate limits for public deployment (per client IP)
RATE_LIMIT_AUTH_MAX = max(5, int(os.environ.get("RADAR_RATE_LIMIT_AUTH", "25")))
RATE_LIMIT_AUTH_WINDOW_SEC = 300
RATE_LIMIT_EXPENSIVE_MAX = max(5, int(os.environ.get("RADAR_RATE_LIMIT_EXPENSIVE", "30")))
RATE_LIMIT_EXPENSIVE_WINDOW_SEC = 60

# Low-CPU background operation defaults (<= 25% host threads)
REFRESH_INTERVAL_SEC = int(os.environ.get("RADAR_REFRESH_SEC", "300"))
SCRAPER_MAX_WORKERS = min(6, max(2, int(os.environ.get("RADAR_WORKERS", "4"))))
HTTP_CONNECT_TIMEOUT = 4.0
HTTP_READ_TIMEOUT = 7.0
SESSION_TTL_DAYS = 30
