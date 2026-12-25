# -*- coding: utf-8 -*-
"""
SQLite WAL Storage Engine for STORM PRINT RADAR 2.4.0.
Replaces the monolithic 105MB catalog_cache.json with normalized relational storage:
- catalog_items (stores supplier_id instead of duplicating 1KB supplier dicts 32,000x)
- price_history (tracks price changes across sync cycles)
- source_status (honest per-source sync telemetry, latency, HTTP status & errors)
- users, sessions, user_favorites, user_alerts, user_specs, user_presets
- Automatic one-time migration from legacy data/catalog_cache.json
"""

import json
import os
import sqlite3
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from core.config import DATA_DIR, DB_PATH, LEGACY_CACHE_PATH
from core.taxonomy import normalize_category_and_sub


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;
PRAGMA temp_store=MEMORY;
PRAGMA cache_size=-16000;

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS catalog_items (
    id TEXT PRIMARY KEY,
    supplier_id TEXT NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    category_label TEXT NOT NULL,
    subcategory TEXT NOT NULL,
    brand TEXT NOT NULL DEFAULT '',
    oem_part TEXT NOT NULL DEFAULT '',
    sku TEXT NOT NULL DEFAULT '',
    origin_type TEXT NOT NULL DEFAULT 'oem',
    origin_label TEXT NOT NULL DEFAULT 'Оригинал OEM',
    compatibility TEXT NOT NULL DEFAULT '',
    specs TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    price_rub REAL NOT NULL DEFAULT 0,
    prev_price_rub REAL NOT NULL DEFAULT 0,
    wholesale_price_rub REAL NOT NULL DEFAULT 0,
    wholesale_min_qty INTEGER NOT NULL DEFAULT 5,
    vat_included INTEGER NOT NULL DEFAULT 1,
    vat_label TEXT NOT NULL DEFAULT 'с НДС 20%',
    stock_qty INTEGER NOT NULL DEFAULT 0,
    stock_exact INTEGER NOT NULL DEFAULT 0,
    in_stock INTEGER NOT NULL DEFAULT 1,
    stock_status TEXT NOT NULL DEFAULT 'in_stock',
    stock_label TEXT NOT NULL DEFAULT 'В наличии',
    warehouse_city TEXT NOT NULL DEFAULT 'Москва',
    delivery_hours INTEGER NOT NULL DEFAULT 24,
    delivery_label TEXT NOT NULL DEFAULT '1-2 дн.',
    payment_score REAL NOT NULL DEFAULT 9.0,
    payment_methods_json TEXT NOT NULL DEFAULT '[]',
    has_edo INTEGER NOT NULL DEFAULT 1,
    has_card_payment INTEGER NOT NULL DEFAULT 1,
    has_postpay INTEGER NOT NULL DEFAULT 0,
    image_url TEXT NOT NULL DEFAULT '',
    external_image_url TEXT NOT NULL DEFAULT '',
    product_url TEXT NOT NULL DEFAULT '',
    is_live_scraped INTEGER NOT NULL DEFAULT 0,
    img_verified INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_items_supplier ON catalog_items(supplier_id);
CREATE INDEX IF NOT EXISTS idx_items_cat_sub ON catalog_items(category, subcategory);
CREATE INDEX IF NOT EXISTS idx_items_oem ON catalog_items(oem_part);
CREATE INDEX IF NOT EXISTS idx_items_price ON catalog_items(price_rub);

CREATE TABLE IF NOT EXISTS price_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id TEXT NOT NULL,
    supplier_id TEXT NOT NULL,
    oem_part TEXT NOT NULL DEFAULT '',
    price_rub REAL NOT NULL,
    recorded_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ph_item ON price_history(item_id, recorded_at);
CREATE INDEX IF NOT EXISTS idx_ph_oem ON price_history(oem_part, recorded_at);

CREATE TABLE IF NOT EXISTS source_status (
    supplier_id TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending',
    mode TEXT NOT NULL DEFAULT 'vpn_or_feed',
    http_code INTEGER NOT NULL DEFAULT 0,
    latency_ms INTEGER NOT NULL DEFAULT 0,
    live_fetched INTEGER NOT NULL DEFAULT 0,
    items_count INTEGER NOT NULL DEFAULT 0,
    last_sync_at TEXT NOT NULL DEFAULT '',
    last_success_at TEXT NOT NULL DEFAULT '',
    error_message TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    username TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'buyer',
    company_name TEXT NOT NULL DEFAULT '',
    company_inn TEXT NOT NULL DEFAULT '',
    default_city TEXT NOT NULL DEFAULT 'Москва',
    preferred_theme TEXT NOT NULL DEFAULT 'LANTA',
    vat_only INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    last_login_at TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS user_favorites (
    user_id INTEGER NOT NULL,
    item_id TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    PRIMARY KEY(user_id, item_id)
);

CREATE TABLE IF NOT EXISTS user_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    item_id TEXT NOT NULL DEFAULT '',
    oem_part TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    target_price_rub REAL NOT NULL,
    triggered INTEGER NOT NULL DEFAULT 0,
    last_seen_price REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_specs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    dest_city TEXT NOT NULL DEFAULT '',
    deadline_date TEXT NOT NULL DEFAULT '',
    items_json TEXT NOT NULL DEFAULT '[]',
    total_rub REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_presets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    filters_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS supplier_credentials (
    supplier_id TEXT PRIMARY KEY,
    auth_type TEXT NOT NULL DEFAULT 'login_password',
    login_enc TEXT NOT NULL DEFAULT '',
    password_enc TEXT NOT NULL DEFAULT '',
    api_key_enc TEXT NOT NULL DEFAULT '',
    client_id_enc TEXT NOT NULL DEFAULT '',
    feed_url TEXT NOT NULL DEFAULT '',
    extra_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'connected',
    last_sync_at TEXT NOT NULL DEFAULT '',
    last_items_count INTEGER NOT NULL DEFAULT 0,
    last_error TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT ''
);
"""


class RadarStorage:
    """Thread-safe SQLite WAL repository for catalog, telemetry, and user profiles."""

    def __init__(self, db_path: str = DB_PATH):
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.db_path = db_path
        self._write_lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=20.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=15000")
        conn.execute("PRAGMA temp_store=MEMORY")
        conn.execute("PRAGMA cache_size=-16000")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def _init_schema(self):
        with self._write_lock:
            conn = self._connect()
            try:
                conn.executescript(SCHEMA_SQL)
                conn.commit()
            finally:
                conn.close()

    def count_items(self) -> int:
        conn = self._connect()
        try:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM catalog_items").fetchone()
            return int(row["cnt"]) if row else 0
        finally:
            conn.close()

    def load_all_items(self, suppliers_map: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Ultra-fast tuple-unpacked load of normalized items from SQLite (<0.5s for 30k+ rows)."""
        conn = sqlite3.connect(self.db_path, timeout=20.0, check_same_thread=False)
        try:
            cur = conn.execute(
                """SELECT id, supplier_id, title, category, category_label, subcategory,
                          brand, oem_part, sku, origin_type, origin_label, compatibility, specs, description,
                          price_rub, prev_price_rub, wholesale_price_rub, wholesale_min_qty,
                          vat_included, vat_label, stock_qty, stock_exact, in_stock, stock_status, stock_label,
                          warehouse_city, delivery_hours, delivery_label, payment_score, payment_methods_json,
                          has_edo, has_card_payment, has_postpay, image_url, external_image_url, product_url,
                          is_live_scraped, img_verified, updated_at
                   FROM catalog_items"""
            )
            pm_cache: Dict[str, Any] = {}
            items: List[Dict[str, Any]] = []
            append = items.append
            for (
                iid, sid, title, cat, cat_lbl, sub,
                brand, oem, sku, orig_t, orig_l, compat_s, specs_s, desc,
                price, prev_p, wh_p, wh_min,
                vat_inc, vat_lbl, st_qty, st_ex, in_st, st_stat, st_lbl,
                wh_city, del_h, del_lbl, pay_sc, pm_json,
                has_edo, has_card, has_post, img_u, ext_img, prod_u,
                is_live, img_ver, upd_at,
            ) in cur:
                sup = suppliers_map.get(sid)
                if sup is None:
                    continue
                pm = pm_cache.get(pm_json)
                if pm is None:
                    try:
                        pm = json.loads(pm_json) if pm_json else sup.get("payment_methods", [])
                    except Exception:
                        pm = sup.get("payment_methods", [])
                    pm_cache[pm_json] = pm
                compat_val = []
                if compat_s:
                    if compat_s[0] == "[":
                        try:
                            compat_val = json.loads(compat_s)
                        except Exception:
                            compat_val = [compat_s]
                    else:
                        compat_val = [compat_s]
                specs_val = {}
                if specs_s and specs_s[0] == "{":
                    try:
                        specs_val = json.loads(specs_s)
                    except Exception:
                        specs_val = {"Бренд": brand, "OEM": oem}
                else:
                    specs_val = {"Бренд": brand, "OEM": oem}

                ps = float(pay_sc or 9.0)
                if ps > 10.0:
                    ps = round(ps / 10.0, 1)

                append({
                    "id": iid,
                    "title": title,
                    "category": cat,
                    "category_label": cat_lbl,
                    "subcategory": sub,
                    "brand": brand,
                    "oem_part": oem,
                    "sku": sku,
                    "origin_type": orig_t,
                    "origin_label": orig_l,
                    "compatibility": compat_val,
                    "specs": specs_val,
                    "description": desc,
                    "price_rub": float(price),
                    "prev_price_rub": float(prev_p),
                    "wholesale_price_rub": float(wh_p),
                    "wholesale_min_qty": int(wh_min),
                    "vat_included": bool(vat_inc),
                    "vat_label": vat_lbl,
                    "stock_qty": int(st_qty),
                    "stock_exact": bool(st_ex),
                    "in_stock": bool(in_st),
                    "stock_status": st_stat,
                    "stock_label": st_lbl,
                    "warehouse_city": wh_city,
                    "delivery_hours": int(del_h),
                    "delivery_label": del_lbl,
                    "payment_score": ps,
                    "payment_methods": pm,
                    "has_edo": bool(has_edo),
                    "has_card_payment": bool(has_card),
                    "has_postpay": bool(has_post),
                    "image_url": img_u,
                    "external_image_url": ext_img,
                    "product_url": prod_u,
                    "is_live_scraped": bool(is_live),
                    "img_verified": bool(img_ver),
                    "updated_at": upd_at,
                    "supplier": sup,
                })
            return items
        finally:
            conn.close()

    def upsert_items(self, items: List[Dict[str, Any]], record_price_history: bool = True) -> int:
        """Batch-upserts catalog items into SQLite and records price deltas."""
        if not items:
            return 0
        now = utc_now_iso()
        rows_to_upsert = []
        price_points = []
        for it in items:
            sup = it.get("supplier") or {}
            sid = str(sup.get("id") or it.get("supplier_id") or "")
            if not sid:
                continue
            item_id = str(it.get("id") or "")
            if not item_id:
                continue
            price = round(float(it.get("price_rub") or 0), 2)
            prev_price = round(float(it.get("prev_price_rub") or price), 2)
            pm = it.get("payment_methods") or sup.get("payment_methods") or []
            compat_raw = it.get("compatibility")
            compat_json = json.dumps(compat_raw, ensure_ascii=False)[:400] if isinstance(compat_raw, list) else str(compat_raw or "")[:300]
            specs_raw = it.get("specs")
            specs_json = json.dumps(specs_raw, ensure_ascii=False)[:600] if isinstance(specs_raw, dict) else str(specs_raw or "")[:400]
            rows_to_upsert.append((
                item_id,
                sid,
                str(it.get("title") or "")[:300],
                str(it.get("category") or "parts_zip"),
                str(it.get("category_label") or "ЗИП печати и оргтехники"),
                str(it.get("subcategory") or "Сервисные узлы и ЗИП оргтехники"),
                str(it.get("brand") or ""),
                str(it.get("oem_part") or ""),
                str(it.get("sku") or ""),
                str(it.get("origin_type") or "oem"),
                str(it.get("origin_label") or "Оригинал OEM"),
                compat_json,
                specs_json,
                str(it.get("description") or "")[:500],
                price,
                prev_price,
                round(float(it.get("wholesale_price_rub") or round(price * 0.94, 2)), 2),
                int(it.get("wholesale_min_qty") or 5),
                1 if it.get("vat_included", True) else 0,
                str(it.get("vat_label") or "с НДС 20%"),
                int(it.get("stock_qty") or 0),
                1 if it.get("stock_exact", False) else 0,
                1 if it.get("in_stock", True) else 0,
                str(it.get("stock_status") or "in_stock"),
                str(it.get("stock_label") or "В наличии"),
                str(it.get("warehouse_city") or sup.get("city") or "Москва"),
                int(it.get("delivery_hours") or sup.get("delivery_hours") or 24),
                str(it.get("delivery_label") or "1-2 дн."),
                round(float(it.get("payment_score") or sup.get("payment_score") or 9.0), 1),
                json.dumps(pm, ensure_ascii=False),
                1 if it.get("has_edo", True) else 0,
                1 if it.get("has_card_payment", True) else 0,
                1 if it.get("has_postpay", False) else 0,
                str(it.get("image_url") or ""),
                str(it.get("external_image_url") or ""),
                str(it.get("product_url") or ""),
                1 if it.get("is_live_scraped", False) else 0,
                1 if it.get("img_verified", False) else 0,
                str(it.get("updated_at") or now),
            ))
            if record_price_history and price > 0:
                price_points.append((item_id, sid, str(it.get("oem_part") or ""), price, now))

        sql = """
        INSERT INTO catalog_items (
            id, supplier_id, title, category, category_label, subcategory,
            brand, oem_part, sku, origin_type, origin_label, compatibility, specs, description,
            price_rub, prev_price_rub, wholesale_price_rub, wholesale_min_qty,
            vat_included, vat_label, stock_qty, stock_exact, in_stock, stock_status, stock_label,
            warehouse_city, delivery_hours, delivery_label, payment_score, payment_methods_json,
            has_edo, has_card_payment, has_postpay, image_url, external_image_url, product_url,
            is_live_scraped, img_verified, updated_at
        ) VALUES (
            ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
        )
        ON CONFLICT(id) DO UPDATE SET
            title=excluded.title,
            category=excluded.category,
            category_label=excluded.category_label,
            subcategory=excluded.subcategory,
            brand=excluded.brand,
            oem_part=excluded.oem_part,
            sku=excluded.sku,
            origin_type=excluded.origin_type,
            origin_label=excluded.origin_label,
            compatibility=excluded.compatibility,
            specs=excluded.specs,
            description=excluded.description,
            prev_price_rub=CASE
                WHEN abs(catalog_items.price_rub - excluded.price_rub) >= 1.0 THEN catalog_items.price_rub
                ELSE catalog_items.prev_price_rub
            END,
            price_rub=excluded.price_rub,
            wholesale_price_rub=excluded.wholesale_price_rub,
            stock_qty=excluded.stock_qty,
            stock_exact=excluded.stock_exact,
            in_stock=excluded.in_stock,
            stock_status=excluded.stock_status,
            stock_label=excluded.stock_label,
            warehouse_city=excluded.warehouse_city,
            delivery_hours=excluded.delivery_hours,
            delivery_label=excluded.delivery_label,
            image_url=CASE WHEN excluded.image_url != '' THEN excluded.image_url ELSE catalog_items.image_url END,
            external_image_url=CASE WHEN excluded.external_image_url != '' THEN excluded.external_image_url ELSE catalog_items.external_image_url END,
            product_url=excluded.product_url,
            is_live_scraped=excluded.is_live_scraped,
            img_verified=excluded.img_verified,
            updated_at=excluded.updated_at
        """

        with self._write_lock:
            conn = self._connect()
            try:
                # Check existing prices only for incoming IDs so price_history logs changes or first snapshot
                existing_prices = {}
                if price_points:
                    ids_to_check = [p[0] for p in price_points]
                    for i in range(0, len(ids_to_check), 500):
                        chunk = ids_to_check[i:i + 500]
                        ph = ",".join("?" for _ in chunk)
                        for r in conn.execute(f"SELECT id, price_rub FROM catalog_items WHERE id IN ({ph})", chunk):
                            existing_prices[r["id"]] = float(r["price_rub"])
                conn.executemany(sql, rows_to_upsert)
                if price_points:
                    filtered_ph = [
                        p for p in price_points
                        if (p[0] not in existing_prices) or abs(existing_prices[p[0]] - p[3]) >= 1.0
                    ]
                    if filtered_ph:
                        conn.executemany(
                            "INSERT INTO price_history (item_id, supplier_id, oem_part, price_rub, recorded_at) VALUES (?,?,?,?,?)",
                            filtered_ph,
                        )
                conn.execute(
                    "INSERT INTO meta(key, value) VALUES ('last_updated_at', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (now,),
                )
                conn.commit()
                return len(rows_to_upsert)
            finally:
                conn.close()

    def get_price_history(self, item_id: str, oem_part: str = "", limit: int = 30) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT price_rub, recorded_at, supplier_id FROM price_history WHERE item_id = ? ORDER BY recorded_at DESC LIMIT ?",
                (item_id, limit),
            ).fetchall()
            if not rows and oem_part:
                rows = conn.execute(
                    "SELECT price_rub, recorded_at, supplier_id FROM price_history WHERE oem_part = ? ORDER BY recorded_at DESC LIMIT ?",
                    (oem_part, limit),
                ).fetchall()
            return [
                {"price_rub": float(r["price_rub"]), "recorded_at": r["recorded_at"], "supplier_id": r["supplier_id"]}
                for r in reversed(rows)
            ]
        finally:
            conn.close()

    def save_source_statuses(self, statuses: List[Dict[str, Any]]):
        if not statuses:
            return
        sql = """
        INSERT INTO source_status (
            supplier_id, status, mode, http_code, latency_ms, live_fetched,
            items_count, last_sync_at, last_success_at, error_message
        ) VALUES (?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(supplier_id) DO UPDATE SET
            status=excluded.status,
            mode=excluded.mode,
            http_code=excluded.http_code,
            latency_ms=excluded.latency_ms,
            live_fetched=excluded.live_fetched,
            items_count=excluded.items_count,
            last_sync_at=excluded.last_sync_at,
            last_success_at=CASE WHEN excluded.last_success_at != '' THEN excluded.last_success_at ELSE source_status.last_success_at END,
            error_message=excluded.error_message
        """
        rows = [
            (
                s["supplier_id"],
                s.get("status", "pending"),
                s.get("mode", "vpn_or_feed"),
                int(s.get("http_code") or 0),
                int(s.get("latency_ms") or 0),
                int(s.get("live_fetched") or 0),
                int(s.get("items_count") or 0),
                s.get("last_sync_at", ""),
                s.get("last_success_at", ""),
                str(s.get("error_message") or "")[:240],
            )
            for s in statuses
        ]
        with self._write_lock:
            conn = self._connect()
            try:
                conn.executemany(sql, rows)
                conn.commit()
            finally:
                conn.close()

    def load_source_statuses(self) -> Dict[str, Dict[str, Any]]:
        conn = self._connect()
        try:
            out = {}
            for r in conn.execute("SELECT * FROM source_status"):
                out[r["supplier_id"]] = dict(r)
            return out
        finally:
            conn.close()

    def migrate_legacy_cache_if_needed(self, suppliers_map: Dict[str, Dict[str, Any]]) -> int:
        """One-time migration from legacy 105MB catalog_cache.json into normalized SQLite."""
        if self.count_items() > 0:
            return 0
        if not os.path.exists(LEGACY_CACHE_PATH):
            return 0
        try:
            t0 = time.time()
            with open(LEGACY_CACHE_PATH, "r", encoding="utf-8", errors="replace") as f:
                data = json.load(f)
            raw_items = data.get("items", []) if isinstance(data, dict) else []
            if not raw_items:
                return 0

            # Normalize taxonomy + deduplicate cleanly before inserting
            seen_keys = set()
            clean_items = []
            for it in raw_items:
                if not isinstance(it, dict):
                    continue
                sup = it.get("supplier") or {}
                sid = str(sup.get("id") or it.get("supplier_id") or "")
                if sid not in suppliers_map:
                    continue
                price = float(it.get("price_rub") or 0)
                if price <= 0:
                    continue
                title = " ".join(str(it.get("title") or "").split())
                if len(title) < 4:
                    continue
                purl = str(it.get("product_url") or "").strip()
                # Smart dedup: (supplier, url) or (supplier, normalized title)
                k_url = (sid, purl.lower()) if purl else None
                k_title = (sid, title.lower()[:110])
                if (k_url and k_url in seen_keys) or k_title in seen_keys:
                    continue
                if k_url:
                    seen_keys.add(k_url)
                seen_keys.add(k_title)

                c_cat, c_lbl, c_sub = normalize_category_and_sub(
                    it.get("category", ""),
                    it.get("subcategory", ""),
                    title,
                    it.get("origin_type", ""),
                )
                it["category"] = c_cat
                it["category_label"] = c_lbl
                it["subcategory"] = c_sub
                it["title"] = title
                it["supplier"] = suppliers_map[sid]
                clean_items.append(it)

            count = self.upsert_items(clean_items, record_price_history=True)
            dt = round(time.time() - t0, 2)
            print(f"[STORM PRINT RADAR] Migrated {count} normalized items from legacy JSON to SQLite in {dt}s")
            return count
        except Exception as e:
            print(f"[STORM PRINT RADAR] Legacy cache migration warning: {e}")
            return 0

    def cleanup_archived_sources(self, active_ids: set) -> int:
        """Remove dead/archived supplier entries from source_status so registry stays clean."""
        if not active_ids:
            return 0
        with self._write_lock:
            conn = self._connect()
            try:
                rows = [r[0] for r in conn.execute("SELECT supplier_id FROM source_status").fetchall()]
                dead = [sid for sid in rows if sid not in active_ids]
                if dead:
                    conn.executemany("DELETE FROM source_status WHERE supplier_id = ?", [(d,) for d in dead])
                    conn.commit()
                return len(dead)
            finally:
                conn.close()

    # ------------------------------------------------------------------
    # Encrypted Supplier B2B Account / API Credentials (local DB only)
    # ------------------------------------------------------------------

    def save_supplier_credentials(
        self,
        supplier_id: str,
        auth_type: str = "login_password",
        login: str = "",
        password: str = "",
        api_key: str = "",
        client_id: str = "",
        feed_url: str = "",
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        from core.vault import encrypt_secret

        sid = str(supplier_id or "").strip()
        if not sid:
            return
        now = utc_now_iso()
        with self._write_lock:
            conn = self._connect()
            try:
                cur = conn.execute(
                    "SELECT login_enc, password_enc, api_key_enc, client_id_enc, feed_url FROM supplier_credentials WHERE supplier_id = ?",
                    (sid,),
                ).fetchone()
                login_enc = encrypt_secret(login) if login else (cur["login_enc"] if cur else "")
                password_enc = encrypt_secret(password) if password else (cur["password_enc"] if cur else "")
                api_key_enc = encrypt_secret(api_key) if api_key else (cur["api_key_enc"] if cur else "")
                client_id_enc = encrypt_secret(client_id) if client_id else (cur["client_id_enc"] if cur else "")
                clean_feed = (feed_url or "").strip() if feed_url is not None else (cur["feed_url"] if cur else "")

                conn.execute(
                    """
                    INSERT INTO supplier_credentials (
                        supplier_id, auth_type, login_enc, password_enc, api_key_enc, client_id_enc,
                        feed_url, extra_json, status, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'connected', ?)
                    ON CONFLICT(supplier_id) DO UPDATE SET
                        auth_type = excluded.auth_type,
                        login_enc = excluded.login_enc,
                        password_enc = excluded.password_enc,
                        api_key_enc = excluded.api_key_enc,
                        client_id_enc = excluded.client_id_enc,
                        feed_url = excluded.feed_url,
                        extra_json = excluded.extra_json,
                        updated_at = excluded.updated_at
                    """,
                    (
                        sid, auth_type or "login_password", login_enc, password_enc,
                        api_key_enc, client_id_enc, clean_feed,
                        json.dumps(extra or {}, ensure_ascii=False), now,
                    ),
                )
                conn.commit()
            finally:
                conn.close()

    def get_supplier_credentials(self, supplier_id: str) -> Optional[Dict[str, Any]]:
        """Return decrypted B2B credentials for server-side scraping ONLY (never return to API clients)."""
        from core.vault import decrypt_secret

        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM supplier_credentials WHERE supplier_id = ?",
                (str(supplier_id or "").strip(),),
            ).fetchone()
            if not row:
                return None
            return {
                "supplier_id": row["supplier_id"],
                "auth_type": row["auth_type"],
                "login": decrypt_secret(row["login_enc"]),
                "password": decrypt_secret(row["password_enc"]),
                "api_key": decrypt_secret(row["api_key_enc"]),
                "client_id": decrypt_secret(row["client_id_enc"]),
                "feed_url": row["feed_url"],
                "extra": json.loads(row["extra_json"] or "{}"),
                "status": row["status"],
                "last_sync_at": row["last_sync_at"],
                "last_items_count": int(row["last_items_count"] or 0),
                "last_error": row["last_error"],
            }
        finally:
            conn.close()

    def list_supplier_credentials_masked(self) -> Dict[str, Dict[str, Any]]:
        """Return safe non-secret account metadata for UI display."""
        from core.vault import decrypt_secret, mask_hint

        conn = self._connect()
        try:
            rows = conn.execute("SELECT * FROM supplier_credentials").fetchall()
            out: Dict[str, Dict[str, Any]] = {}
            for r in rows:
                dec_login = decrypt_secret(r["login_enc"])
                dec_cid = decrypt_secret(r["client_id_enc"])
                out[r["supplier_id"]] = {
                    "supplier_id": r["supplier_id"],
                    "auth_type": r["auth_type"],
                    "login_hint": mask_hint(dec_login),
                    "client_id_hint": mask_hint(dec_cid),
                    "has_login": bool(r["login_enc"]),
                    "has_password": bool(r["password_enc"]),
                    "has_api_key": bool(r["api_key_enc"]),
                    "has_client_id": bool(r["client_id_enc"]),
                    "feed_url": r["feed_url"],
                    "status": r["status"],
                    "last_sync_at": r["last_sync_at"],
                    "last_items_count": int(r["last_items_count"] or 0),
                    "last_error": r["last_error"],
                    "updated_at": r["updated_at"],
                }
            return out
        finally:
            conn.close()

    def update_supplier_credentials_result(
        self, supplier_id: str, status: str, items_count: int, error_msg: str = ""
    ) -> None:
        now = utc_now_iso()
        with self._write_lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    UPDATE supplier_credentials
                    SET status = ?, last_sync_at = ?, last_items_count = ?, last_error = ?, updated_at = ?
                    WHERE supplier_id = ?
                    """,
                    (status, now, int(items_count or 0), str(error_msg or "")[:300], now, supplier_id),
                )
                conn.commit()
            finally:
                conn.close()

    def delete_supplier_credentials(self, supplier_id: str) -> bool:
        with self._write_lock:
            conn = self._connect()
            try:
                cur = conn.execute(
                    "DELETE FROM supplier_credentials WHERE supplier_id = ?",
                    (str(supplier_id or "").strip(),),
                )
                conn.commit()
                return cur.rowcount > 0
            finally:
                conn.close()
