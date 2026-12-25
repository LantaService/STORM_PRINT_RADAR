# -*- coding: utf-8 -*-
"""
STORM PRINT RADAR 2.4.0 - Modular HTTP Application & REST/SSE API Server
Local & Public Network Ready | SQLite WAL | 109 RF Sources | Multi-User Profiles | SSRF & Rate-Limit Hardened
"""

import gzip
import hmac
import http.cookies
import ipaddress
import json
import mimetypes
import os
import re
import socket
import sys
import threading
import time
import urllib.parse
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# Low-CPU Priority Mandate
try:
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00004000)
    elif hasattr(os, "nice"):
        os.nice(10)
except Exception:
    pass

import requests
from requests.adapters import HTTPAdapter

from core.auth import ProfileManager, SESSION_COOKIE_NAME
from core.config import (
    ADMIN_TOKEN,
    ALLOW_REGISTER,
    APP_NAME,
    APP_VERSION,
    CORS_ORIGINS,
    HOST,
    PORT,
    PUBLIC_URL,
    RATE_LIMIT_AUTH_MAX,
    RATE_LIMIT_AUTH_WINDOW_SEC,
    RATE_LIMIT_EXPENSIVE_MAX,
    RATE_LIMIT_EXPENSIVE_WINDOW_SEC,
    REFRESH_INTERVAL_SEC,
    REQUIRE_AUTH_PUBLIC,
    SECURE_COOKIES,
    SESSION_TTL_DAYS,
    STATIC_DIR,
    TRUST_PROXY,
    VERIFY_SSL,
)
from core.ratelimit import RateLimiter, is_safe_public_url, safe_fetch_with_redirects
from core.svg_thumb import generate_svg_thumb
from core.xlsx_export import build_bom_csv_bytes, build_bom_xlsx_bytes
from scraper import RadarEngine
from scraper.feed_connector import load_registered_feeds, mask_registered_feeds, normalize_image_url
from scraper.logistics import resolve_settlement, search_settlements

IMAGE_CACHE_MAX_ENTRIES = 2000
IMAGE_CACHE_MAX_BYTES = 64 * 1024 * 1024
IMAGE_MAX_SINGLE_BYTES = 5 * 1024 * 1024
DEAD_URL_MAX_ENTRIES = 5000
IMAGE_CACHE: "OrderedDict[str, Any]" = OrderedDict()
IMAGE_CACHE_BYTES = 0
DEAD_URL_SET: "OrderedDict[str, None]" = OrderedDict()
IMAGE_CACHE_LOCK = threading.Lock()

IMG_SESSION = requests.Session()
IMG_SESSION.trust_env = False
_img_adapter = HTTPAdapter(pool_connections=20, pool_maxsize=40)
IMG_SESSION.mount("https://", _img_adapter)
IMG_SESSION.mount("http://", _img_adapter)

engine = RadarEngine(refresh_interval_sec=REFRESH_INTERVAL_SEC)
profiles = ProfileManager(engine.storage)
rate_limiter = RateLimiter()


class IPv6OnlyRadarServer(ThreadingHTTPServer):
    """Dedicated IPv6-only server for localhost (::1), avoiding Windows dual-stack Winsock resets."""
    daemon_threads = True
    allow_reuse_address = False
    request_queue_size = 128
    address_family = socket.AF_INET6

    def server_bind(self):
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        except Exception:
            pass
        super().server_bind()

    def handle_error(self, request, client_address):
        err = sys.exc_info()[1]
        if isinstance(err, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError, TimeoutError)):
            return
        super().handle_error(request, client_address)


class RadarServer(ThreadingHTTPServer):
    """Native IPv4 ThreadingHTTPServer (reliable on Windows for 127.0.0.1 and LAN IP)."""
    daemon_threads = True
    allow_reuse_address = (os.name != "nt")
    request_queue_size = 128

    def handle_error(self, request, client_address):
        err = sys.exc_info()[1]
        if isinstance(err, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError, TimeoutError)):
            return
        super().handle_error(request, client_address)


class RadarRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 20.0

    def setup(self):
        self.timeout = 20.0
        super().setup()

    def log_message(self, format, *args):
        pass

    def _peer_ip_obj(self) -> Optional[Any]:
        raw = (self.client_address[0] if self.client_address else "").strip()
        if not raw:
            return None
        try:
            addr = ipaddress.ip_address(raw)
            if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
                return addr.ipv4_mapped
            return addr
        except ValueError:
            return None

    def _is_peer_trusted_proxy(self) -> bool:
        addr = self._peer_ip_obj()
        return bool(addr is not None and (addr.is_loopback or addr.is_private))

    def _is_local_direct_request(self) -> bool:
        addr = self._peer_ip_obj()
        if addr is None or not addr.is_loopback:
            return False
        if self.headers:
            for hdr in ("X-Forwarded-For", "X-Real-IP", "CF-Connecting-IP"):
                if (self.headers.get(hdr) or "").strip():
                    return False
        return True

    def _client_ip(self) -> str:
        if TRUST_PROXY and self._is_peer_trusted_proxy() and self.headers:
            xff = (self.headers.get("X-Forwarded-For") or "").strip()
            if xff:
                return xff.split(",")[0].strip()
            xri = (self.headers.get("X-Real-IP") or "").strip()
            if xri:
                return xri
        return (self.client_address[0] if self.client_address else "0.0.0.0")

    def _is_https_request(self) -> bool:
        if SECURE_COOKIES == "1" or SECURE_COOKIES == "true":
            return True
        if SECURE_COOKIES == "0" or SECURE_COOKIES == "false":
            return False
        if PUBLIC_URL.startswith("https://"):
            return True
        if TRUST_PROXY and self._is_peer_trusted_proxy() and self.headers:
            proto = (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
            if proto == "https":
                return True
        return False

    def _make_session_cookie(self, token: str, max_age: int) -> str:
        parts = [
            f"{SESSION_COOKIE_NAME}={token}",
            "Path=/",
            "HttpOnly",
            "SameSite=Lax",
            f"Max-Age={max_age}",
        ]
        if self._is_https_request():
            parts.append("Secure")
        return "; ".join(parts)

    def _check_rate_limit(self, bucket: str, limit: int, window_sec: int) -> bool:
        allowed, retry = rate_limiter.check(f"{bucket}:{self._client_ip()}", limit, window_sec)
        if not allowed:
            self.send_json_response(
                {
                    "ok": False,
                    "message": f"Слишком много запросов. Повторите через {retry} сек.",
                    "retry_after_sec": retry,
                },
                429,
            )
            return False
        return True

    def send_cors_headers(self):
        origin = (self.headers.get("Origin") or "").strip().rstrip("/") if self.headers else ""
        explicit_origins = {o for o in CORS_ORIGINS if o and o != "*"}
        if origin and origin in explicit_origins:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Credentials", "true")
            self.send_header("Vary", "Origin")
        elif "*" in CORS_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Session-Token, X-Admin-Token")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        if getattr(self, "close_connection", False):
            self.send_header("Connection", "close")

    def _get_session_token(self) -> Optional[str]:
        if self.headers:
            auth = self.headers.get("Authorization") or ""
            if auth and auth.lower().startswith("bearer "):
                tok = auth[7:].strip()
                if tok:
                    return tok
            x_tok = (self.headers.get("X-Session-Token") or "").strip()
            if x_tok:
                return x_tok
            raw_cookie = self.headers.get("Cookie") or ""
            if raw_cookie:
                c = http.cookies.SimpleCookie()
                try:
                    c.load(raw_cookie)
                    if SESSION_COOKIE_NAME in c:
                        return c[SESSION_COOKIE_NAME].value
                except Exception:
                    pass
        return None

    def _get_current_user(self) -> Optional[Dict[str, Any]]:
        return profiles.get_user_by_token(self._get_session_token())

    def _get_effective_uid(self) -> int:
        user = self._get_current_user()
        return int(user["id"]) if user else 0

    def _is_admin_authorized(self) -> bool:
        user = self._get_current_user()
        if user and user.get("role") == "admin":
            return True
        if ADMIN_TOKEN:
            if self.headers:
                hdr_tok = (self.headers.get("X-Admin-Token") or "").strip()
                if hdr_tok and hmac.compare_digest(hdr_tok, ADMIN_TOKEN):
                    return True
                auth = self.headers.get("Authorization") or ""
                if auth.lower().startswith("bearer "):
                    btok = auth[7:].strip()
                    if btok and hmac.compare_digest(btok, ADMIN_TOKEN):
                        return True
            return False
        return self._is_local_direct_request()

    def _require_admin(self) -> bool:
        if self._is_admin_authorized():
            return True
        self.send_json_response(
            {"ok": False, "message": "Требуются права администратора или локальный доступ"},
            403,
        )
        return False

    def _require_workspace_user(self) -> Optional[int]:
        user = self._get_current_user()
        if user:
            return int(user["id"])
        if self._is_local_direct_request() or not REQUIRE_AUTH_PUBLIC:
            return 0
        self.send_json_response(
            {"ok": False, "message": "Войдите в аккаунт для сохранения данных"},
            401,
        )
        return None

    def _read_json_body(self) -> Optional[Dict[str, Any]]:
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length > 25 * 1024 * 1024:
                return None
            raw = self.rfile.read(length).decode("utf-8", errors="replace") if length > 0 else "{}"
            data = json.loads(raw)
            return data if isinstance(data, dict) else {}
        except Exception:
            return None

    def send_json_response(self, data: Any, status_code: int = 200, set_cookie: Optional[str] = None):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        accept_enc = self.headers.get("Accept-Encoding", "") if self.headers else ""
        use_gzip = ("gzip" in accept_enc and len(body) > 1024)
        if use_gzip:
            body = gzip.compress(body)
        try:
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            if use_gzip:
                self.send_header("Content-Encoding", "gzip")
            if set_cookie is not None:
                self.send_header("Set-Cookie", set_cookie)
            self.send_header("Content-Length", str(len(body)))
            self.send_cors_headers()
            self.end_headers()
            self.wfile.write(body)
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass

    def _send_binary(self, payload: bytes, content_type: str, filename: str = "", cache_control: str = ""):
        try:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            if cache_control:
                self.send_header("Cache-Control", cache_control)
            self.send_header("Content-Length", str(len(payload)))
            self.send_cors_headers()
            self.end_headers()
            self.wfile.write(payload)
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_cors_headers()
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        # 0. Health Check (<1ms, non-blocking)
        if path == "/api/health":
            self.send_json_response({
                "ok": True,
                "app": APP_NAME,
                "version": APP_VERSION,
                "pid": os.getpid(),
                "sources": len(engine.sources),
                "live_sources_ok": len([s for s in engine.sources if s.get("status") == "live_ok"]),
                "items": len(engine.items),
                "is_syncing": engine.is_syncing,
                "sync_progress": engine.sync_progress,
                "next_refresh_in_sec": engine.next_refresh_in_sec,
                "allow_register": ALLOW_REGISTER,
                "public_url": PUBLIC_URL,
                "https": self._is_https_request(),
            })
            return

        # 0a. Current Profile / Guest Workspace State
        if path == "/api/auth/me":
            user = self._get_current_user()
            uid = int(user["id"]) if user else 0
            alerts = profiles.list_alerts(uid, engine.items_by_id)
            self.send_json_response({
                "ok": True,
                "authenticated": user is not None,
                "allow_register": ALLOW_REGISTER,
                "user": user,
                "favorites": profiles.list_favorites(uid),
                "alerts": alerts,
                "triggered_alerts_count": sum(1 for a in alerts if a.get("triggered")),
                "specs": profiles.list_specs(uid),
                "presets": profiles.list_presets(uid),
            })
            return

        # 0b. Price History for Sparkline & Analytics
        if path == "/api/price-history":
            item_id = query.get("id", [""])[0].strip()
            oem = query.get("oem", [""])[0].strip()
            hist = engine.get_price_history(item_id, oem)
            self.send_json_response({"ok": True, "item_id": item_id, "oem": oem, "history": hist})
            return

        # 0c. Logistics Settlements Autocomplete & Resolver
        if path == "/api/logistics/settlements":
            q_s = query.get("q", [""])[0].strip()
            lim = int(query.get("limit", ["35"])[0]) if query.get("limit", ["35"])[0].isdigit() else 35
            self.send_json_response({"ok": True, "settlements": search_settlements(q_s, limit=min(lim, 80))})
            return

        if path == "/api/logistics/resolve":
            q_s = query.get("q", [""])[0].strip()
            rec = resolve_settlement(q_s)
            if rec:
                self.send_json_response({"ok": True, "settlement": rec})
            else:
                self.send_json_response({"ok": False, "message": "Населенный пункт не найден в справочнике РФ"}, 404)
            return

        # 1. Server-Side Faceted Catalog
        if path == "/api/catalog":
            page = int(query.get("page", ["1"])[0]) if query.get("page", ["1"])[0].isdigit() else 1
            per_page = int(query.get("per_page", ["60"])[0]) if query.get("per_page", ["60"])[0].isdigit() else 60
            min_p_raw = query.get("min_price", [""])[0]
            max_p_raw = query.get("max_price", [""])[0]
            min_price = float(min_p_raw) if min_p_raw and min_p_raw.replace(".", "", 1).isdigit() else None
            max_price = float(max_p_raw) if max_p_raw and max_p_raw.replace(".", "", 1).isdigit() else None

            favorites_only = query.get("favorites_only", ["0"])[0] in ("1", "true")
            fav_ids = set(profiles.list_favorites(self._get_effective_uid())) if favorites_only else None

            resp = engine.filter_catalog(
                page=page,
                per_page=per_page,
                cat=query.get("cat", ["all"])[0],
                sub=query.get("sub", ["all"])[0],
                brand=query.get("brand", ["all"])[0],
                supplier=query.get("supplier", ["all"])[0],
                q=query.get("q", [""])[0],
                bulk_oems=query.get("bulk_oems", [""])[0],
                min_price=min_price,
                max_price=max_price,
                in_stock=query.get("in_stock", ["0"])[0] in ("1", "true"),
                card_pay=query.get("card_pay", ["0"])[0] in ("1", "true"),
                vat_edo=query.get("vat_edo", ["0"])[0] in ("1", "true"),
                deferral=query.get("deferral", ["0"])[0] in ("1", "true"),
                fast_delivery=query.get("fast_delivery", ["0"])[0] in ("1", "true"),
                oem_only=query.get("oem_only", ["0"])[0] in ("1", "true"),
                compat_only=query.get("compat_only", ["0"])[0] in ("1", "true"),
                live_only=query.get("live_only", ["0"])[0] in ("1", "true"),
                favorites_only=favorites_only,
                favorite_ids=fav_ids,
                price_drop_only=query.get("price_drop", ["0"])[0] in ("1", "true"),
                sort=query.get("sort", ["b2b_best"])[0],
                dest_city=query.get("dest", [""])[0].strip(),
                deadline_date=query.get("deadline", [""])[0].strip(),
                allow_express=query.get("allow_express", ["0"])[0] in ("1", "true"),
            )
            self.send_json_response(resp)
            return

        # 1b. OEM Cross-Supplier Comparison
        if path == "/api/compare":
            cmp_res = engine.compare_item(
                query.get("oem", [""])[0].strip(),
                query.get("id", [""])[0].strip(),
                dest_city=query.get("dest", [""])[0].strip(),
                deadline_date=query.get("deadline", [""])[0].strip(),
                allow_express=query.get("allow_express", ["0"])[0] in ("1", "true"),
            )
            self.send_json_response(cmp_res)
            return

        # 2. Multi-Source Live Web Search
        if path == "/api/live-search":
            if not self._check_rate_limit("live_search", RATE_LIMIT_EXPENSIVE_MAX, RATE_LIMIT_EXPENSIVE_WINDOW_SEC):
                return
            q = query.get("q", [""])[0].strip()
            results = engine.live_search(q)
            self.send_json_response({
                "ok": True,
                "query": q,
                "live_found": len(results),
                "items": results,
            })
            return

        # 3. Registered B2B Feeds, Supplier Accounts & Sources Directory
        if path == "/api/feeds":
            if not self._require_admin():
                return
            self.send_json_response({"ok": True, "feeds": mask_registered_feeds(load_registered_feeds())})
            return

        if path == "/api/supplier-accounts":
            data = engine.list_supplier_accounts()
            if not self._is_admin_authorized() and isinstance(data, dict):
                accts = data.get("accounts")
                if isinstance(accts, dict):
                    scrubbed = {}
                    for k, v in accts.items():
                        if isinstance(v, dict):
                            item_copy = dict(v)
                            item_copy.pop("login_hint", None)
                            scrubbed[k] = item_copy
                        else:
                            scrubbed[k] = v
                    data = dict(data, accounts=scrubbed)
                elif isinstance(accts, list):
                    scrubbed_list = []
                    for v in accts:
                        if isinstance(v, dict):
                            item_copy = dict(v)
                            item_copy.pop("login_hint", None)
                            scrubbed_list.append(item_copy)
                        else:
                            scrubbed_list.append(v)
                    data = dict(data, accounts=scrubbed_list)
            self.send_json_response(data)
            return

        if path == "/api/sources":
            self.send_json_response({
                "ok": True,
                "total": len(engine.sources),
                "is_syncing": engine.is_syncing,
                "sync_progress": engine.sync_progress,
                "sources": engine.sources,
            })
            return

        # 4. SVG Technical Fallback Thumbnail
        if path == "/api/svg-thumb":
            svg_str = generate_svg_thumb(
                query.get("cat", [""])[0],
                query.get("sub", [""])[0],
                query.get("brand", [""])[0],
                query.get("code", [""])[0],
            )
            self._send_binary(svg_str.encode("utf-8"), "image/svg+xml; charset=utf-8", cache_control="public, max-age=86400")
            return

        # 5. Image Proxy with OEM Cross-Store Resolver
        if path == "/api/image-proxy":
            self._handle_image_proxy(query)
            return

        # 6. Server-Sent Events (SSE)
        if path in ("/api/stream", "/api/events"):
            self._handle_sse()
            return

        # 7. Hardened Static File Serving
        self._serve_static(path)

    def _cache_get_image(self, key: str):
        with IMAGE_CACHE_LOCK:
            entry = IMAGE_CACHE.get(key)
            if entry is not None:
                IMAGE_CACHE.move_to_end(key)
                return entry[0], entry[1]
        return None

    def _cache_put_image(self, keys, ct: str, payload: bytes):
        global IMAGE_CACHE_BYTES
        size = len(payload)
        with IMAGE_CACHE_LOCK:
            for key in keys:
                if key in IMAGE_CACHE:
                    old = IMAGE_CACHE.pop(key)
                    if not old[2]:
                        IMAGE_CACHE_BYTES -= len(old[1])
            # Store payload byte cost once across alias keys sharing the same bytes object
            for idx, key in enumerate(keys):
                is_alias = (idx > 0)
                IMAGE_CACHE[key] = (ct, payload, is_alias)
                IMAGE_CACHE.move_to_end(key)
                if not is_alias:
                    IMAGE_CACHE_BYTES += size
            while (len(IMAGE_CACHE) > IMAGE_CACHE_MAX_ENTRIES or IMAGE_CACHE_BYTES > IMAGE_CACHE_MAX_BYTES) and IMAGE_CACHE:
                _, evicted = IMAGE_CACHE.popitem(last=False)
                if not evicted[2]:
                    IMAGE_CACHE_BYTES -= len(evicted[1])
            if IMAGE_CACHE_BYTES < 0:
                IMAGE_CACHE_BYTES = 0

    def _handle_image_proxy(self, query: Dict[str, Any]):
        raw_url = query.get("url", [""])[0]
        cat = query.get("cat", [""])[0]
        sub = query.get("sub", [""])[0]
        brand = query.get("brand", [""])[0]
        code = query.get("code", [""])[0]
        title_q = query.get("title", [""])[0]

        norm_u = normalize_image_url(raw_url)
        cache_key = norm_u or f"oem:{cat}:{sub}:{brand}:{code}:{title_q[:40]}"

        cached = self._cache_get_image(cache_key)
        if cached is not None:
            ct, cbody = cached
            self._send_binary(cbody, ct, cache_control="public, max-age=86400")
            return

        with IMAGE_CACHE_LOCK:
            dead_snapshot = set(DEAD_URL_SET.keys())

        candidate_urls = []
        if norm_u and norm_u not in dead_snapshot:
            if "rm-company.ru/upload/resize_cache/iblock/" in norm_u:
                orig_rm = re.sub(r"/upload/resize_cache/iblock/([^/]+)/[^/]+/", r"/upload/iblock/\1/", norm_u)
                if orig_rm not in dead_snapshot:
                    candidate_urls.append(orig_rm)
            candidate_urls.append(norm_u)
            if "://static.insales.ru/" in norm_u:
                candidate_urls.append(norm_u.replace("://static.insales.ru/", "://static.insales-cdn.com/"))
            elif "://static.insales-cdn.com/" in norm_u:
                candidate_urls.append(norm_u.replace("://static.insales-cdn.com/", "://static.insales.ru/"))

        if hasattr(engine, "lookup_real_photo"):
            alt_real = engine.lookup_real_photo(code=code, brand=brand, title=title_q, cat=cat, sub=sub, exclude_url=norm_u)
            if alt_real and alt_real not in dead_snapshot and alt_real not in candidate_urls:
                candidate_urls.append(alt_real)

        bad_tokens = ("nophoto", "no-photo", "no_photo", "noimage", "no-image", "no_image", "wait-load-img", "placeholder", "stub_", "net-foto", "nofoto")
        for cand_u in candidate_urls:
            cached_cand = self._cache_get_image(cand_u)
            if cached_cand is not None:
                ct, cbody = cached_cand
                self._cache_put_image([cache_key], ct, cbody)
                self._send_binary(cbody, ct, cache_control="public, max-age=86400")
                return
            if not is_safe_public_url(cand_u):
                continue
            r = None
            try:
                sp = urllib.parse.urlsplit(cand_u)
                hdrs = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
                    "Accept": "image/avif,image/webp,image/*,*/*;q=0.8",
                    "Referer": f"{sp.scheme}://{sp.netloc}/",
                }
                r = safe_fetch_with_redirects(
                    IMG_SESSION,
                    "GET",
                    cand_u,
                    headers=hdrs,
                    timeout=(3.0, 5.0),
                    verify=VERIFY_SSL,
                    stream=True,
                )
                if r.status_code == 404:
                    with IMAGE_CACHE_LOCK:
                        DEAD_URL_SET[cand_u] = None
                        DEAD_URL_SET.move_to_end(cand_u)
                        while len(DEAD_URL_SET) > DEAD_URL_MAX_ENTRIES:
                            DEAD_URL_SET.popitem(last=False)
                    continue
                cl_raw = (r.headers.get("Content-Length") or "").strip()
                if cl_raw.isdigit() and int(cl_raw) > IMAGE_MAX_SINGLE_BYTES:
                    continue
                ct = (r.headers.get("Content-Type") or "").lower()
                final_base = os.path.basename(urllib.parse.urlsplit(r.url).path).lower()
                if r.status_code != 200 or not ct.startswith("image/") or any(t in final_base for t in bad_tokens):
                    continue
                buf = bytearray()
                too_large = False
                for chunk in r.iter_content(chunk_size=65536):
                    if not chunk:
                        continue
                    buf.extend(chunk)
                    if len(buf) > IMAGE_MAX_SINGLE_BYTES:
                        too_large = True
                        break
                if too_large or len(buf) < 450:
                    continue
                payload = bytes(buf)
                store_keys = [cand_u] if cache_key == cand_u else [cand_u, cache_key]
                self._cache_put_image(store_keys, ct, payload)
                self._send_binary(payload, ct, cache_control="public, max-age=86400")
                return
            except Exception:
                continue
            finally:
                if r is not None:
                    try:
                        r.close()
                    except Exception:
                        pass

        svg_str = generate_svg_thumb(cat, sub, brand, code)
        self._send_binary(svg_str.encode("utf-8"), "image/svg+xml; charset=utf-8", cache_control="public, max-age=300")

    def _handle_sse(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.send_cors_headers()
        self.end_headers()

        listener_queue = engine.add_listener()
        hello = json.dumps({
            "message": f"{APP_NAME} {APP_VERSION} SSE Active",
            "next_refresh_in_sec": engine.next_refresh_in_sec,
            "is_syncing": engine.is_syncing,
            "sync_progress": engine.sync_progress,
        }, ensure_ascii=False)
        try:
            self.wfile.write(f"event: connected\ndata: {hello}\n\n".encode("utf-8"))
            self.wfile.flush()
            while True:
                msg = listener_queue.get()
                self.wfile.write(msg.encode("utf-8"))
                self.wfile.flush()
        except Exception:
            pass
        finally:
            engine.remove_listener(listener_queue)

    def _serve_static(self, path: str):
        target = "/index.html" if path in ("", "/") else path
        rel = target[8:] if target.startswith("/static/") else target.lstrip("/")
        disk_file = os.path.abspath(os.path.join(STATIC_DIR, rel))
        # Path traversal guard
        if os.path.commonpath([STATIC_DIR, disk_file]) != STATIC_DIR or not os.path.isfile(disk_file):
            self.send_json_response({"ok": False, "message": "Not Found"}, 404)
            return

        mime_type, _ = mimetypes.guess_type(disk_file)
        if not mime_type:
            mime_type = "application/octet-stream"
        if mime_type.startswith("text/") or mime_type in ("application/javascript", "application/json", "image/svg+xml"):
            mime_type += "; charset=utf-8"

        try:
            with open(disk_file, "rb") as f:
                content = f.read()
            self._send_binary(content, mime_type, cache_control="no-cache" if rel.endswith((".html", ".js", ".css")) else "public, max-age=86400")
        except Exception:
            self.send_json_response({"ok": False, "message": "Read Error"}, 500)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        # 1. Manual Sync (All Sources or Single Source)
        if path == "/api/refresh":
            if not self._require_admin():
                return
            if not self._check_rate_limit("refresh", RATE_LIMIT_EXPENSIVE_MAX, RATE_LIMIT_EXPENSIVE_WINDOW_SEC):
                return
            payload = self._read_json_body() or {}
            force_probe = bool(payload.get("probe_all", False))
            engine.trigger_sync(force_probe_all=force_probe)
            self.send_json_response({
                "ok": True,
                "message": "Фоновая синхронизация всех источников РФ запущена",
                "is_syncing": True,
                "next_refresh_in_sec": engine.next_refresh_in_sec,
            })
            return

        if path == "/api/sources/refresh":
            if not self._require_admin():
                return
            if not self._check_rate_limit("refresh", RATE_LIMIT_EXPENSIVE_MAX, RATE_LIMIT_EXPENSIVE_WINDOW_SEC):
                return
            payload = self._read_json_body()
            if payload is None:
                self.send_json_response({"ok": False, "message": "Некорректный JSON"}, 400)
                return
            sid = str(payload.get("supplier_id") or "").strip()
            if not sid or sid == "all":
                engine.trigger_sync(force_probe_all=True)
                self.send_json_response({"ok": True, "message": "Запущена полная проверка и обновление всех 109 источников"})
                return
            res = engine.refresh_single_source(sid)
            self.send_json_response(res, 200 if res.get("ok") else 404)
            return

        # 2. B2B Feeds / Price-List Import
        if path == "/api/feeds/import":
            if not self._require_admin():
                return
            if not self._check_rate_limit("feeds_import", RATE_LIMIT_EXPENSIVE_MAX, RATE_LIMIT_EXPENSIVE_WINDOW_SEC):
                return
            payload = self._read_json_body()
            if payload is None:
                self.send_json_response({"ok": False, "message": "Некорректный JSON"}, 400)
                return
            res = engine.import_official_feed(
                supplier_id=str(payload.get("supplier_id") or "custom_b2b"),
                content=str(payload.get("content") or ""),
                filename=str(payload.get("filename") or ""),
                feed_url=str(payload.get("feed_url") or ""),
                api_key=str(payload.get("api_key") or ""),
                client_id=str(payload.get("client_id") or ""),
            )
            self.send_json_response(res, 200 if res.get("ok") else 400)
            return

        # 2b. Encrypted Supplier B2B Account / API Login Endpoints
        if path == "/api/supplier-accounts/connect":
            if not self._require_admin():
                return
            if not self._check_rate_limit("auth_login", RATE_LIMIT_AUTH_MAX, RATE_LIMIT_AUTH_WINDOW_SEC):
                return
            payload = self._read_json_body()
            if payload is None:
                self.send_json_response({"ok": False, "message": "Некорректный JSON"}, 400)
                return
            res = engine.connect_supplier_account(
                supplier_id=str(payload.get("supplier_id") or "").strip(),
                auth_type=str(payload.get("auth_type") or "").strip(),
                login=str(payload.get("login") or ""),
                password=str(payload.get("password") or ""),
                api_key=str(payload.get("api_key") or ""),
                client_id=str(payload.get("client_id") or ""),
                feed_url=str(payload.get("feed_url") or ""),
            )
            self.send_json_response(res, 200 if res.get("ok") else 400)
            return

        if path == "/api/supplier-accounts/disconnect":
            if not self._require_admin():
                return
            if not self._check_rate_limit("auth_login", RATE_LIMIT_AUTH_MAX, RATE_LIMIT_AUTH_WINDOW_SEC):
                return
            payload = self._read_json_body() or {}
            res = engine.disconnect_supplier_account(str(payload.get("supplier_id") or "").strip())
            self.send_json_response(res)
            return

        if path == "/api/supplier-accounts/sync":
            if not self._require_admin():
                return
            if not self._check_rate_limit("refresh", RATE_LIMIT_EXPENSIVE_MAX, RATE_LIMIT_EXPENSIVE_WINDOW_SEC):
                return
            payload = self._read_json_body() or {}
            sid = str(payload.get("supplier_id") or "").strip()
            res = engine.refresh_single_source(sid)
            self.send_json_response(res, 200 if res.get("ok") else 404)
            return

        # 3. BOM Exports (XLSX & CSV)
        if path == "/api/export-xlsx":
            payload = self._read_json_body()
            if payload is None:
                self.send_json_response({"ok": False, "message": "Некорректный JSON"}, 400)
                return
            user = self._get_current_user() or {}
            xlsx_bytes = build_bom_xlsx_bytes(
                payload.get("items") or [],
                dest_city=str(payload.get("dest_city") or ""),
                deadline_date=str(payload.get("deadline_date") or ""),
                company_name=str(payload.get("company_name") or user.get("company_name") or ""),
                company_inn=str(payload.get("company_inn") or user.get("company_inn") or ""),
            )
            self._send_binary(
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                filename="STORM_PRINT_RADAR_BOM.xlsx",
            )
            return

        if path == "/api/export-csv":
            payload = self._read_json_body()
            if payload is None:
                self.send_json_response({"ok": False, "message": "Некорректный JSON"}, 400)
                return
            csv_bytes = build_bom_csv_bytes(payload.get("items") or [])
            self._send_binary(csv_bytes, "text/csv; charset=utf-8", filename="STORM_PRINT_RADAR_BOM.csv")
            return

        # 4. User Auth & Procurement Profiles
        if path == "/api/auth/register":
            if not ALLOW_REGISTER:
                self.send_json_response({"ok": False, "message": "Регистрация новых пользователей отключена администратором"}, 403)
                return
            if not self._check_rate_limit("auth_reg", RATE_LIMIT_AUTH_MAX, RATE_LIMIT_AUTH_WINDOW_SEC):
                return
            payload = self._read_json_body()
            if payload is None:
                self.send_json_response({"ok": False, "message": "Некорректный JSON"}, 400)
                return
            ok, data, token = profiles.register(
                email=str(payload.get("email") or ""),
                password=str(payload.get("password") or ""),
                username=str(payload.get("username") or ""),
                company_name=str(payload.get("company_name") or ""),
                company_inn=str(payload.get("company_inn") or ""),
                default_city=str(payload.get("default_city") or "Москва"),
            )
            if ok and token:
                data = dict(data)
                data["token"] = token
            cookie = self._make_session_cookie(token, SESSION_TTL_DAYS * 86400) if (ok and token) else None
            self.send_json_response(data, 200 if ok else 400, set_cookie=cookie)
            return

        if path == "/api/auth/login":
            if not self._check_rate_limit("auth_login", RATE_LIMIT_AUTH_MAX, RATE_LIMIT_AUTH_WINDOW_SEC):
                return
            payload = self._read_json_body()
            if payload is None:
                self.send_json_response({"ok": False, "message": "Некорректный JSON"}, 400)
                return
            ok, data, token = profiles.login(str(payload.get("email") or ""), str(payload.get("password") or ""))
            if ok and token:
                data = dict(data)
                data["token"] = token
            cookie = self._make_session_cookie(token, SESSION_TTL_DAYS * 86400) if (ok and token) else None
            self.send_json_response(data, 200 if ok else 401, set_cookie=cookie)
            return

        if path == "/api/auth/logout":
            profiles.logout(self._get_session_token())
            self.send_json_response({"ok": True}, 200, set_cookie=self._make_session_cookie("", 0))
            return

        if path == "/api/profile/update":
            user = self._get_current_user()
            if not user:
                self.send_json_response({"ok": False, "message": "Войдите в профиль для сохранения настроек"}, 401)
                return
            payload = self._read_json_body() or {}
            self.send_json_response(profiles.update_profile(int(user["id"]), payload))
            return

        # 5. Favorites, Price Alerts, Saved BOM Specs, Filter Presets (local guest uid=0 or signed-in user on public hosts)
        if path == "/api/favorites/toggle":
            uid = self._require_workspace_user()
            if uid is None:
                return
            payload = self._read_json_body() or {}
            self.send_json_response(profiles.toggle_favorite(uid, str(payload.get("item_id") or "")))
            return

        if path == "/api/alerts/create":
            uid = self._require_workspace_user()
            if uid is None:
                return
            payload = self._read_json_body() or {}
            res = profiles.create_alert(
                user_id=uid,
                item_id=str(payload.get("item_id") or ""),
                oem_part=str(payload.get("oem_part") or ""),
                title=str(payload.get("title") or ""),
                target_price=float(payload.get("target_price_rub") or 0),
                current_price=float(payload.get("current_price_rub") or 0),
            )
            self.send_json_response(res, 200 if res.get("ok") else 400)
            return

        if path == "/api/alerts/delete":
            uid = self._require_workspace_user()
            if uid is None:
                return
            payload = self._read_json_body() or {}
            self.send_json_response(profiles.delete_alert(uid, int(payload.get("id") or 0)))
            return

        if path == "/api/specs/save":
            uid = self._require_workspace_user()
            if uid is None:
                return
            payload = self._read_json_body() or {}
            res = profiles.save_spec(
                user_id=uid,
                name=str(payload.get("name") or "Спецификация"),
                items=payload.get("items") or [],
                dest_city=str(payload.get("dest_city") or ""),
                deadline_date=str(payload.get("deadline_date") or ""),
            )
            self.send_json_response(res)
            return

        if path == "/api/specs/delete":
            uid = self._require_workspace_user()
            if uid is None:
                return
            payload = self._read_json_body() or {}
            self.send_json_response(profiles.delete_spec(uid, int(payload.get("id") or 0)))
            return

        if path == "/api/presets/save":
            uid = self._require_workspace_user()
            if uid is None:
                return
            payload = self._read_json_body() or {}
            res = profiles.save_preset(
                user_id=uid,
                name=str(payload.get("name") or "Набор фильтров"),
                filters=payload.get("filters") or {},
            )
            self.send_json_response(res)
            return

        if path == "/api/presets/delete":
            uid = self._require_workspace_user()
            if uid is None:
                return
            payload = self._read_json_body() or {}
            self.send_json_response(profiles.delete_preset(uid, int(payload.get("id") or 0)))
            return

        self.send_json_response({"ok": False, "message": "Not Found"}, 404)


def run_server():
    import threading
    httpd_v4 = None
    httpd_v6 = None
    for attempt in range(6):
        try:
            httpd_v4 = RadarServer((HOST, PORT), RadarRequestHandler)
            break
        except OSError as bind_err:
            if attempt == 5:
                raise bind_err
            time.sleep(1.5)

    try:
        httpd_v6 = IPv6OnlyRadarServer(("::", PORT), RadarRequestHandler)
        threading.Thread(target=httpd_v6.serve_forever, kwargs={"poll_interval": 0.5}, daemon=True, name="RadarIPv6").start()
    except Exception:
        httpd_v6 = None

    print(f"[{APP_NAME} {APP_VERSION}] Server active on http://127.0.0.1:{PORT} (PID {os.getpid()})")
    print(f"[{APP_NAME} {APP_VERSION}] {len(engine.sources)} RF Sources | {len(engine.items)} Normalized Items (SQLite WAL)")
    try:
        while True:
            try:
                httpd_v4.serve_forever(poll_interval=0.5)
                break
            except (KeyboardInterrupt, SystemExit):
                raise
            except Exception as srv_err:
                print(f"[{APP_NAME}] Transient socket recovery: {srv_err}")
                time.sleep(0.5)
    except (KeyboardInterrupt, SystemExit):
        print(f"\n[{APP_NAME}] Server stopped.")
    finally:
        if hasattr(engine, "executor"):
            try:
                engine.executor.shutdown(wait=False, cancel_futures=True)
            except Exception:
                pass
        if httpd_v6 is not None:
            try:
                httpd_v6.server_close()
            except Exception:
                pass
        if httpd_v4 is not None:
            httpd_v4.server_close()


if __name__ == "__main__":
    run_server()
