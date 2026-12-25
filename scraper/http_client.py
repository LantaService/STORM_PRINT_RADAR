# -*- coding: utf-8 -*-
"""
Resilient Low-CPU HTTP Client for Russian supplier scraping & feed fetching.
- Disables broken OS/corporate proxy inheritance (trust_env=False)
- Proper UTF-8 / Windows-1251 charset detection (never corrupts Cyrillic via ISO-8859-1)
- Connection pooling, fast retry on transient errors, and per-request latency metrics
"""

import re
import time
from typing import Dict, Optional, Tuple
import requests
from requests.adapters import HTTPAdapter
import urllib3

from core.config import HTTP_CONNECT_TIMEOUT, HTTP_READ_TIMEOUT, SCRAPER_SSL_FALLBACK, VERIFY_SSL

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

DEFAULT_HEADERS: Dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.7,en;q=0.5",
    "Cache-Control": "no-cache",
}


def create_session(pool_size: int = 16) -> requests.Session:
    sess = requests.Session()
    sess.trust_env = False
    adapter = HTTPAdapter(pool_connections=pool_size, pool_maxsize=pool_size, max_retries=0)
    sess.mount("https://", adapter)
    sess.mount("http://", adapter)
    sess.headers.update(DEFAULT_HEADERS)
    return sess


SHARED_SESSION = create_session(pool_size=24)


def decode_response_text(resp: requests.Response) -> str:
    """Accurately decodes Russian HTML/XML/CSV (UTF-8 vs Windows-1251) without mojibake."""
    raw = resp.content
    if not raw:
        return ""
    ct = (resp.headers.get("Content-Type") or "").lower()
    if "windows-1251" in ct or "cp1251" in ct:
        return raw.decode("cp1251", errors="replace")
    if "utf-8" in ct or "utf8" in ct:
        return raw.decode("utf-8", errors="replace")

    head = raw[:2048].lower()
    if b"windows-1251" in head or b"cp1251" in head:
        return raw.decode("cp1251", errors="replace")
    if b"utf-8" in head or b"utf8" in head or raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig", errors="replace")

    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1251", errors="replace")


def detect_waf(status_code: int, text: str) -> str:
    """Detects real anti-bot/WAF challenge pages (avoids false positives on form recaptcha)."""
    if status_code in (401, 403, 429, 498, 503):
        sample = (text or "")[:3000].lower()
        if any(k in sample for k in ("cloudflare", "just a moment", "ddos-guard", "qrator", "smartcaptcha", "killbot", "checking your browser")):
            return f"WAF ({status_code})"
        return f"HTTP {status_code}"
    if status_code == 200 and len(text or "") < 25000:
        sample = (text or "")[:3000].lower()
        if any(k in sample for k in ("just a moment...", "cf-browser-verification", "ddos-guard", "killbot user verification", "вы не робот", "smartcaptcha")):
            return "WAF / Captcha"
    return ""


def fetch_url(
    url: str,
    timeout: Tuple[float, float] = (HTTP_CONNECT_TIMEOUT, HTTP_READ_TIMEOUT),
    retries: int = 1,
    headers: Optional[Dict[str, str]] = None,
    session: Optional[requests.Session] = None,
    verify: Optional[bool] = None,
) -> Tuple[Optional[requests.Response], str, int, int, str]:
    """
    Returns (response_or_None, decoded_text, http_code, latency_ms, error_msg).
    Never raises; cleanly classifies timeout, SSL, WAF, or HTTP errors.
    """
    sess = session or SHARED_SESSION
    req_headers = dict(DEFAULT_HEADERS)
    if headers:
        req_headers.update(headers)
    eff_verify = VERIFY_SSL if verify is None else bool(verify)
    ssl_fallback_used = False

    t0 = time.time()
    last_err = ""
    for attempt in range(retries + 1):
        try:
            r = sess.get(url, headers=req_headers, timeout=timeout, allow_redirects=True, verify=eff_verify)
            ms = int((time.time() - t0) * 1000)
            txt = decode_response_text(r)
            waf = detect_waf(r.status_code, txt)
            if r.status_code == 200 and not waf:
                return r, txt, 200, ms, ""
            if waf:
                return r, txt, r.status_code, ms, waf
            last_err = f"HTTP {r.status_code}"
            if r.status_code < 500:
                return r, txt, r.status_code, ms, last_err
        except requests.exceptions.SSLError:
            if eff_verify and SCRAPER_SSL_FALLBACK and not ssl_fallback_used:
                ssl_fallback_used = True
                try:
                    r = sess.get(url, headers=req_headers, timeout=timeout, allow_redirects=True, verify=False)
                    ms = int((time.time() - t0) * 1000)
                    txt = decode_response_text(r)
                    waf = detect_waf(r.status_code, txt)
                    if r.status_code == 200 and not waf:
                        return r, txt, 200, ms, ""
                    if waf:
                        return r, txt, r.status_code, ms, waf
                    last_err = f"HTTP {r.status_code}"
                    if r.status_code < 500:
                        return r, txt, r.status_code, ms, last_err
                except Exception:
                    last_err = "Ошибка SSL сертификата"
            else:
                last_err = "Ошибка SSL сертификата"
        except requests.exceptions.Timeout:
            last_err = "Таймаут соединения"
        except requests.exceptions.ConnectionError:
            last_err = "Ошибка сети / DNS"
        except Exception as exc:
            last_err = type(exc).__name__
        if attempt < retries:
            time.sleep(min(2.0, 0.4 * (2 ** attempt)))

    ms = int((time.time() - t0) * 1000)
    return None, "", 0, ms, last_err


SLOW_PROBE_DOMAINS = ("printer-plotter.ru", "zip-m.ru", "fortdialog.ru", "bulat-group.ru", "allart-service.ru")


def probe_source_health(url: str, timeout: float = 6.0) -> Dict[str, object]:
    """Fast reachability check for any supplier website/portal (with extended timeout for slow RF hosts)."""
    eff_timeout = max(timeout, 13.0) if any(d in (url or "").lower() for d in SLOW_PROBE_DOMAINS) else timeout
    r, txt, code, ms, err = fetch_url(url, timeout=(4.5, eff_timeout), retries=1 if eff_timeout > 10.0 else 0)
    return {
        "ok": bool(code == 200 and not err),
        "http_code": code,
        "latency_ms": ms,
        "error": err,
        "final_url": r.url if r is not None else url,
    }
