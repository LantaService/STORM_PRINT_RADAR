# -*- coding: utf-8 -*-
"""Public-network security helpers: sliding-window rate limiter and SSRF URL validator."""

import ipaddress
import socket
import threading
import time
import urllib.parse
from typing import Dict, List, Tuple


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
    # Direct IP literal check
    try:
        return not _is_forbidden_ip(host)
    except Exception:
        pass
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
