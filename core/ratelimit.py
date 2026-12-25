# -*- coding: utf-8 -*-
"""Public-network security helpers: sliding-window rate limiter and SSRF URL validator."""

import ipaddress
import socket
import threading
import time
import urllib.parse
from typing import Any, Dict, List, Optional, Tuple


class RateLimiter:
    """Thread-safe in-memory sliding-window rate limiter with bounded memory."""

    def __init__(self, max_keys: int = 8000):
        self._lock = threading.Lock()
        self._buckets: Dict[str, List[float]] = {}
        self._max_keys = max_keys

    def check(self, key: str, limit: int, window_sec: int) -> Tuple[bool, int]:
        """Return (allowed, retry_after_sec)."""
        now = time.monotonic()
        cutoff = now - float(window_sec)
        with self._lock:
            if len(self._buckets) > self._max_keys:
                stale = [k for k, ts in self._buckets.items() if not ts or ts[-1] < cutoff]
                for k in stale[: self._max_keys // 2]:
                    self._buckets.pop(k, None)
            ts = [t for t in self._buckets.get(key, []) if t >= cutoff]
            if len(ts) >= limit:
                self._buckets[key] = ts
                retry = max(1, int(window_sec - (now - ts[0])) + 1)
                return False, retry
            ts.append(now)
            self._buckets[key] = ts
            return True, 0


def _is_forbidden_ip(ip_str: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return bool(
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def is_safe_public_url(raw_url: str) -> bool:
    """Validate that a remote HTTP(S) URL does not resolve to local, private, or metadata IPs (SSRF guard)."""
    u = (raw_url or "").strip()
    if not u:
        return False
    try:
        sp = urllib.parse.urlsplit(u)
    except Exception:
        return False
    if sp.scheme not in ("http", "https"):
        return False
    host = (sp.hostname or "").strip().lower()
    if not host or host in ("localhost", "localhost.localdomain") or host.endswith((".local", ".internal", ".localhost")):
        return False
    # Direct IP literal check (separate from domain names so DNS check always runs for hosts)
    try:
        ipaddress.ip_address(host)
        is_ip_literal = True
    except ValueError:
        is_ip_literal = False
    if is_ip_literal:
        return not _is_forbidden_ip(host)
    # DNS resolution check (all returned A/AAAA records must be public)
    try:
        infos = socket.getaddrinfo(host, sp.port or (443 if sp.scheme == "https" else 80), type=socket.SOCK_STREAM)
        if not infos:
            return False
        for info in infos:
            ip_str = info[4][0]
            if _is_forbidden_ip(ip_str):
                return False
        return True
    except Exception:
        # DNS lookup failure -> cannot be reached safely
        return False


def _origin_tuple(url: str) -> Tuple[str, str]:
    sp = urllib.parse.urlsplit(url)
    return (sp.scheme.lower(), sp.netloc.lower())


def safe_fetch_with_redirects(
    session: Any,
    method: str,
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    auth: Any = None,
    data: Any = None,
    json_body: Any = None,
    timeout: Any = (5.0, 15.0),
    verify: bool = True,
    max_redirects: int = 5,
    stream: bool = False,
) -> Any:
    """Perform HTTP request validating every hop with is_safe_public_url and stripping credentials cross-origin."""
    current_url = (url or "").strip()
    start_origin = _origin_tuple(current_url)
    cur_method = (method or "GET").upper()
    cur_headers = dict(headers) if headers else {}
    cur_auth = auth
    cur_data = data
    cur_json = json_body

    for hop in range(max_redirects + 1):
        if not is_safe_public_url(current_url):
            raise ValueError("URL заблокирован политикой безопасности (локальный или приватный адрес)")

        if _origin_tuple(current_url) != start_origin:
            cur_auth = None
            for hk in list(cur_headers.keys()):
                if hk.lower() in ("authorization", "cookie", "api-key", "x-api-key", "client-id", "x-admin-token"):
                    cur_headers.pop(hk, None)

        req_kwargs: Dict[str, Any] = {
            "headers": cur_headers,
            "timeout": timeout,
            "verify": verify,
            "allow_redirects": False,
            "stream": stream,
        }
        if cur_auth is not None:
            req_kwargs["auth"] = cur_auth
        if cur_data is not None:
            req_kwargs["data"] = cur_data
        if cur_json is not None:
            req_kwargs["json"] = cur_json

        resp = session.request(cur_method, current_url, **req_kwargs)
        if resp.status_code in (301, 302, 303, 307, 308):
            loc = (resp.headers.get("Location") or "").strip()
            if not loc:
                return resp
            if hop >= max_redirects:
                if stream:
                    resp.close()
                raise ValueError("Превышено допустимое число HTTP-редиректов")
            next_url = urllib.parse.urljoin(current_url, loc)
            if stream:
                resp.close()
            if resp.status_code in (301, 302, 303) and cur_method not in ("GET", "HEAD"):
                cur_method = "GET"
                cur_data = None
                cur_json = None
            current_url = next_url
            continue
        return resp
    raise ValueError("Превышено допустимое число HTTP-редиректов")
