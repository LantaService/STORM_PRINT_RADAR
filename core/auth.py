# -*- coding: utf-8 -*-
"""
User Authentication, Buyer Profiles, Watchlist, Price Alerts, Saved Specs & Presets.
Uses stdlib PBKDF2-HMAC-SHA256 + secure random session tokens stored in SQLite.
Supports seamless local guest mode AND full multi-user account workflows ready for public hosting.
"""

import hashlib
import hmac
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from core.config import SESSION_TTL_DAYS
from core.storage import RadarStorage, utc_now_iso

SESSION_COOKIE_NAME = "storm_radar_sid"


def _hash_password(password: str, salt: Optional[bytes] = None) -> str:
    salt_b = salt or os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_b, 120_000)
    return f"pbkdf2_sha256$120000${salt_b.hex()}${dk.hex()}"


def _verify_password(password: str, stored_hash: str) -> bool:
    try:
        alg, iters_s, salt_hex, dk_hex = stored_hash.split("$", 3)
        if alg != "pbkdf2_sha256":
            return False
        salt_b = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_b, int(iters_s))
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


class ProfileManager:
    """Manages user registration, login, sessions, favorites, price alerts, specs, and presets."""

    def __init__(self, storage: RadarStorage):
        self.storage = storage

    def _public_user(self, row: Any) -> Dict[str, Any]:
        return {
            "id": int(row["id"]),
            "email": row["email"],
            "username": row["username"],
            "role": row["role"],
            "company_name": row["company_name"],
            "company_inn": row["company_inn"],
            "default_city": row["default_city"],
            "preferred_theme": row["preferred_theme"],
            "vat_only": bool(row["vat_only"]),
            "created_at": row["created_at"],
            "last_login_at": row["last_login_at"],
        }

    def register(
        self,
        email: str,
        password: str,
        username: str = "",
        company_name: str = "",
        company_inn: str = "",
        default_city: str = "Москва",
    ) -> Tuple[bool, Dict[str, Any], Optional[str]]:
        email_clean = (email or "").strip().lower()
        if not email_clean or "@" not in email_clean or len(email_clean) < 5:
            return False, {"ok": False, "message": "Укажите корректный email"}, None
        if not password or len(password) < 6:
            return False, {"ok": False, "message": "Пароль должен содержать минимум 6 символов"}, None
        uname = (username or email_clean.split("@")[0]).strip()[:60]
        pw_hash = _hash_password(password)
        now = utc_now_iso()

        with self.storage._write_lock:
            conn = self.storage._connect()
            try:
                exists = conn.execute("SELECT id FROM users WHERE email = ?", (email_clean,)).fetchone()
                if exists:
                    return False, {"ok": False, "message": "Пользователь с таким email уже зарегистрирован"}, None
                user_count = int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])
                assigned_role = "admin" if user_count == 0 else "buyer"
                cur = conn.execute(
                    """INSERT INTO users (email, username, password_hash, role, company_name, company_inn, default_city, preferred_theme, vat_only, created_at, last_login_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, 'LANTA', 0, ?, ?)""",
                    (email_clean, uname, pw_hash, assigned_role, (company_name or "").strip()[:120], (company_inn or "").strip()[:20], (default_city or "Москва").strip()[:80], now, now),
                )
                uid = cur.lastrowid
                token = secrets.token_urlsafe(32)
                exp = (datetime.now(timezone.utc) + timedelta(days=SESSION_TTL_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
                conn.execute(
                    "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                    (token, uid, now, exp),
                )
                conn.commit()
                row = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
                return True, {"ok": True, "user": self._public_user(row)}, token
            finally:
                conn.close()

    def login(self, email: str, password: str) -> Tuple[bool, Dict[str, Any], Optional[str]]:
        email_clean = (email or "").strip().lower()
        conn = self.storage._connect()
        try:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (email_clean,)).fetchone()
        finally:
            conn.close()

        if not row or not _verify_password(password or "", row["password_hash"]):
            return False, {"ok": False, "message": "Неверный email или пароль"}, None

        now = utc_now_iso()
        token = secrets.token_urlsafe(32)
        exp = (datetime.now(timezone.utc) + timedelta(days=SESSION_TTL_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self.storage._write_lock:
            conn = self.storage._connect()
            try:
                conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now, row["id"]))
                conn.execute(
                    "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                    (token, row["id"], now, exp),
                )
                conn.commit()
                updated = conn.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone()
                return True, {"ok": True, "user": self._public_user(updated)}, token
            finally:
                conn.close()

    def logout(self, token: Optional[str]):
        if not token:
            return
        with self.storage._write_lock:
            conn = self.storage._connect()
            try:
                conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
                conn.commit()
            finally:
                conn.close()

    def get_user_by_token(self, token: Optional[str]) -> Optional[Dict[str, Any]]:
        if not token:
            return None
        now = utc_now_iso()
        conn = self.storage._connect()
        try:
            row = conn.execute(
                """SELECT u.* FROM sessions s
                   JOIN users u ON u.id = s.user_id
                   WHERE s.token = ? AND s.expires_at > ?""",
                (token, now),
            ).fetchone()
            return self._public_user(row) if row else None
        finally:
            conn.close()

    def update_profile(self, user_id: int, data: Dict[str, Any]) -> Dict[str, Any]:
        allowed = {
            "username": str(data.get("username") or "").strip()[:60],
            "company_name": str(data.get("company_name") or "").strip()[:120],
            "company_inn": str(data.get("company_inn") or "").strip()[:20],
            "default_city": str(data.get("default_city") or "Москва").strip()[:80],
            "preferred_theme": str(data.get("preferred_theme") or "LANTA").strip()[:30],
            "vat_only": 1 if data.get("vat_only") else 0,
        }
        with self.storage._write_lock:
            conn = self.storage._connect()
            try:
                conn.execute(
                    """UPDATE users SET username=?, company_name=?, company_inn=?,
                       default_city=?, preferred_theme=?, vat_only=? WHERE id=?""",
                    (
                        allowed["username"] or "Закупщик",
                        allowed["company_name"],
                        allowed["company_inn"],
                        allowed["default_city"],
                        allowed["preferred_theme"],
                        allowed["vat_only"],
                        user_id,
                    ),
                )
                conn.commit()
                row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
                return {"ok": True, "user": self._public_user(row)}
            finally:
                conn.close()

    # ---- Favorites (user_id=0 supported for local single-user workspace!) ----
    def list_favorites(self, user_id: int) -> List[str]:
        conn = self.storage._connect()
        try:
            rows = conn.execute(
                "SELECT item_id FROM user_favorites WHERE user_id = ? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()
            return [r["item_id"] for r in rows]
        finally:
            conn.close()

    def toggle_favorite(self, user_id: int, item_id: str) -> Dict[str, Any]:
        item_id = (item_id or "").strip()
        if not item_id:
            return {"ok": False, "message": "Пустой item_id"}
        with self.storage._write_lock:
            conn = self.storage._connect()
            try:
                ex = conn.execute(
                    "SELECT 1 FROM user_favorites WHERE user_id = ? AND item_id = ?",
                    (user_id, item_id),
                ).fetchone()
                if ex:
                    conn.execute(
                        "DELETE FROM user_favorites WHERE user_id = ? AND item_id = ?",
                        (user_id, item_id),
                    )
                    active = False
                else:
                    conn.execute(
                        "INSERT INTO user_favorites (user_id, item_id, created_at) VALUES (?, ?, ?)",
                        (user_id, item_id, utc_now_iso()),
                    )
                    active = True
                conn.commit()
            finally:
                conn.close()
        return {"ok": True, "item_id": item_id, "favorited": active, "favorites": self.list_favorites(user_id)}

    # ---- Price Alerts ----
    def list_alerts(self, user_id: int, current_items_by_id: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        conn = self.storage._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM user_alerts WHERE user_id = ? ORDER BY id DESC",
                (user_id,),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                if current_items_by_id and d["item_id"] in current_items_by_id:
                    cur_p = float(current_items_by_id[d["item_id"]].get("price_rub") or 0)
                    d["last_seen_price"] = cur_p
                    d["triggered"] = 1 if (cur_p > 0 and cur_p <= float(d["target_price_rub"])) else 0
                d["triggered"] = bool(d["triggered"])
                out.append(d)
            return out
        finally:
            conn.close()

    def create_alert(self, user_id: int, item_id: str, oem_part: str, title: str, target_price: float, current_price: float = 0.0) -> Dict[str, Any]:
        if target_price <= 0:
            return {"ok": False, "message": "Укажите целевую цену больше 0"}
        trig = 1 if (current_price > 0 and current_price <= target_price) else 0
        with self.storage._write_lock:
            conn = self.storage._connect()
            try:
                cur = conn.execute(
                    """INSERT INTO user_alerts (user_id, item_id, oem_part, title, target_price_rub, triggered, last_seen_price, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (user_id, item_id, oem_part, title[:200], round(target_price, 2), trig, round(current_price, 2), utc_now_iso()),
                )
                conn.commit()
                return {"ok": True, "id": cur.lastrowid, "triggered": bool(trig)}
            finally:
                conn.close()

    def delete_alert(self, user_id: int, alert_id: int) -> Dict[str, Any]:
        with self.storage._write_lock:
            conn = self.storage._connect()
            try:
                conn.execute("DELETE FROM user_alerts WHERE id = ? AND user_id = ?", (alert_id, user_id))
                conn.commit()
                return {"ok": True}
            finally:
                conn.close()

    # ---- Saved Specifications (BOMs) ----
    def list_specs(self, user_id: int) -> List[Dict[str, Any]]:
        conn = self.storage._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM user_specs WHERE user_id = ? ORDER BY updated_at DESC LIMIT 50",
                (user_id,),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                try:
                    d["items"] = json.loads(d.pop("items_json") or "[]")
                except Exception:
                    d["items"] = []
                out.append(d)
            return out
        finally:
            conn.close()

    def save_spec(self, user_id: int, name: str, items: List[Dict[str, Any]], dest_city: str = "", deadline_date: str = "") -> Dict[str, Any]:
        clean_name = (name or "Спецификация").strip()[:100]
        total = round(sum(float(i.get("price_rub") or 0) * int(i.get("qty") or 1) + float(i.get("shipping_rub") or 0) for i in items), 2)
        now = utc_now_iso()
        with self.storage._write_lock:
            conn = self.storage._connect()
            try:
                cur = conn.execute(
                    """INSERT INTO user_specs (user_id, name, dest_city, deadline_date, items_json, total_rub, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (user_id, clean_name, dest_city[:80], deadline_date[:20], json.dumps(items, ensure_ascii=False), total, now, now),
                )
                conn.commit()
                return {"ok": True, "id": cur.lastrowid, "name": clean_name, "total_rub": total}
            finally:
                conn.close()

    def delete_spec(self, user_id: int, spec_id: int) -> Dict[str, Any]:
        with self.storage._write_lock:
            conn = self.storage._connect()
            try:
                conn.execute("DELETE FROM user_specs WHERE id = ? AND user_id = ?", (spec_id, user_id))
                conn.commit()
                return {"ok": True}
            finally:
                conn.close()

    # ---- Filter Presets ----
    def list_presets(self, user_id: int) -> List[Dict[str, Any]]:
        conn = self.storage._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM user_presets WHERE user_id = ? ORDER BY id DESC LIMIT 30",
                (user_id,),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                try:
                    d["filters"] = json.loads(d.pop("filters_json") or "{}")
                except Exception:
                    d["filters"] = {}
                out.append(d)
            return out
        finally:
            conn.close()

    def save_preset(self, user_id: int, name: str, filters: Dict[str, Any]) -> Dict[str, Any]:
        clean_name = (name or "Фильтр").strip()[:80]
        with self.storage._write_lock:
            conn = self.storage._connect()
            try:
                cur = conn.execute(
                    "INSERT INTO user_presets (user_id, name, filters_json, created_at) VALUES (?, ?, ?, ?)",
                    (user_id, clean_name, json.dumps(filters, ensure_ascii=False), utc_now_iso()),
                )
                conn.commit()
                return {"ok": True, "id": cur.lastrowid, "name": clean_name}
            finally:
                conn.close()

    def delete_preset(self, user_id: int, preset_id: int) -> Dict[str, Any]:
        with self.storage._write_lock:
            conn = self.storage._connect()
            try:
                conn.execute("DELETE FROM user_presets WHERE id = ? AND user_id = ?", (preset_id, user_id))
                conn.commit()
                return {"ok": True}
            finally:
                conn.close()
