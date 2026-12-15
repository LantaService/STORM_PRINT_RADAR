# -*- coding: utf-8 -*-
"""
Zero-dependency local encrypted vault for supplier B2B credentials.
Uses Encrypt-then-MAC (HMAC-SHA256 derived CTR stream + HMAC-SHA256 tag) with a per-server
32-byte master key stored in DATA_DIR/.vault.key (or RADAR_VAULT_KEY env var).
Credentials NEVER leave the local server and NEVER enter Git or docs/snapshot.json.
"""

import base64
import hashlib
import hmac
import os
import secrets
from typing import Optional

from core.config import DATA_DIR

VAULT_KEY_PATH = os.path.join(DATA_DIR, ".vault.key")


def _load_master_key(key_path: Optional[str] = None) -> bytes:
    env_key = (os.environ.get("RADAR_VAULT_KEY") or "").strip()
    if env_key:
        return hashlib.sha256(env_key.encode("utf-8")).digest()

    path = key_path or VAULT_KEY_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.isfile(path):
        try:
            with open(path, "rb") as f:
                raw = f.read()
            if len(raw) >= 32:
                return hashlib.sha256(raw).digest()
        except Exception:
            pass

    new_key = secrets.token_hex(32).encode("ascii")
    try:
        with open(path, "wb") as f:
            f.write(new_key)
        try:
            os.chmod(path, 0o600)
        except Exception:
            pass
    except Exception:
        pass
    return hashlib.sha256(new_key).digest()


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        blk = hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "big")).digest()
        out.extend(blk)
        counter += 1
    return bytes(out[:length])


def encrypt_secret(plaintext: str, key_path: Optional[str] = None) -> str:
    """Encrypt a UTF-8 secret into an authenticated 'v1:...' base64 token."""
    text = str(plaintext or "")
    if not text:
        return ""
    master = _load_master_key(key_path)
    nonce = secrets.token_bytes(16)
    enc_key = hmac.new(master, nonce + b"enc", hashlib.sha256).digest()
    mac_key = hmac.new(master, nonce + b"mac", hashlib.sha256).digest()
    pt = text.encode("utf-8")
    ks = _keystream(enc_key, nonce, len(pt))
    ct = bytes(a ^ b for a, b in zip(pt, ks))
    tag = hmac.new(mac_key, nonce + ct, hashlib.sha256).digest()
    return "v1:" + base64.urlsafe_b64encode(nonce + ct + tag).decode("ascii")


def decrypt_secret(token: str, key_path: Optional[str] = None) -> str:
    """Verify MAC and decrypt a 'v1:...' token. Returns '' on tamper or empty input."""
    tok = str(token or "").strip()
    if not tok:
        return ""
    if not tok.startswith("v1:"):
        return ""
    try:
        blob = base64.urlsafe_b64decode(tok[3:].encode("ascii"))
        if len(blob) < 48:
            return ""
        nonce = blob[:16]
        tag = blob[-32:]
        ct = blob[16:-32]
        master = _load_master_key(key_path)
        enc_key = hmac.new(master, nonce + b"enc", hashlib.sha256).digest()
        mac_key = hmac.new(master, nonce + b"mac", hashlib.sha256).digest()
        expected = hmac.new(mac_key, nonce + ct, hashlib.sha256).digest()
        if not hmac.compare_digest(tag, expected):
            return ""
        ks = _keystream(enc_key, nonce, len(ct))
        pt = bytes(a ^ b for a, b in zip(ct, ks))
        return pt.decode("utf-8", errors="replace")
    except Exception:
        return ""


def mask_hint(value: str) -> str:
    """Return a non-sensitive UI hint (e.g. 'bu***@company.ru' or 'sk***9f')."""
    s = str(value or "").strip()
    if not s:
        return ""
    if "@" in s:
        local, dom = s.split("@", 1)
        head = local[:2] if len(local) >= 2 else local[:1]
        return f"{head}***@{dom}"
    if len(s) <= 4:
        return "***"
    return f"{s[:2]}***{s[-2:]}"
