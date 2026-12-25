# -*- coding: utf-8 -*-
"""
Build GitHub Pages static bundle (docs/) and sanitized catalog snapshot (docs/snapshot.json).

Modes:
  python tools/build_pages.py            -> builds docs/ from static/ + top items from local data/radar.db
  python tools/build_pages.py --scrape   -> runs live RF scrapers (used in GitHub Actions) and builds docs/

Security guarantee:
  NEVER exports user accounts, password hashes, sessions, private B2B API keys, alerts, or local paths.
"""

import argparse
import json
import os
import shutil
import sys
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.config import APP_VERSION, DB_PATH, STATIC_DIR
from core.storage import RadarStorage
from scraper.logistics import BUILTIN_SETTLEMENTS_RAW
from scraper.suppliers_db import SUPPLIERS, SUPPLIERS_MAP

DOCS_DIR = os.path.join(ROOT, "docs")
PUBLIC_SOURCE_FIELDS = (
    "id",
    "name",
    "url",
    "city",
    "type",
    "category",
    "rating",
    "payment_score",
    "card_payment",
    "sbp",
    "vat_20",
    "edo",
    "deferral_days",
    "delivery_hours",
    "min_order_rub",
    "integration_mode",
    "gateway_status_label",
    "status",
    "items_count",
    "last_sync",
    "http_code",
    "response_ms",
)
PUBLIC_ITEM_FIELDS = (
    "id",
    "title",
    "oem_part",
    "sku",
    "brand",
    "category",
    "subcategory",
    "origin_type",
    "origin_label",
    "price_rub",
    "prev_price_rub",
    "price_change_pct",
    "stock_qty",
    "stock_status",
    "warehouse_city",
    "product_url",
    "external_image_url",
    "compatibility",
    "specs",
    "warranty",
    "updated_at",
)


def _sanitize_item(it: Dict[str, Any]) -> Dict[str, Any]:
    out = {}
    for k in PUBLIC_ITEM_FIELDS:
        val = it.get(k)
        if val not in (None, "", [], {}):
            out[k] = val
    sup = it.get("supplier") or {}
    out["supplier_id"] = str(sup.get("id") or it.get("supplier_id") or "")
    out.setdefault("price_rub", 0.0)
    out.setdefault("stock_qty", 0)
    out.setdefault("stock_status", "Под заказ")
    return out


def _select_balanced_items(items: List[Dict[str, Any]], max_items: int) -> List[Dict[str, Any]]:
    """Pick a diverse, balanced, high-value subset across all suppliers & categories for fast GitHub Pages load."""
    if len(items) <= max_items:
        return items

    by_sup: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for it in items:
        sid = (it.get("supplier") or {}).get("id") or it.get("supplier_id") or "other"
        by_sup[sid].append(it)

    for sid, lst in by_sup.items():
        lst.sort(
            key=lambda x: (
                0 if int(x.get("stock_qty") or 0) > 0 else 1,
                0 if (x.get("external_image_url") or "").startswith("http") else 1,
                0 if x.get("oem_part") else 1,
                float(x.get("price_rub") or 0),
            )
        )

    # Round-robin across all suppliers so every active source is well represented
    selected: List[Dict[str, Any]] = []
    seen_ids = set()
    sup_keys = sorted(by_sup.keys(), key=lambda k: -len(by_sup[k]))
    idx = 0
    while len(selected) < max_items:
        added_round = False
        for sid in sup_keys:
            lst = by_sup[sid]
            if idx < len(lst):
                cand = lst[idx]
                cid = cand.get("id")
                if cid and cid not in seen_ids:
                    selected.append(cand)
                    seen_ids.add(cid)
                    added_round = True
                    if len(selected) >= max_items:
                        break
        if not added_round:
            break
        idx += 1

    return selected


def _scrape_live_items() -> tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """Run live RF scrapers directly (used by GitHub Actions scheduled snapshot refresh)."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from scraper.live_extractors import LIVE_SITE_CONFIGS, sync_configured_site
    from scraper.http_client import probe_source_health
    from core.taxonomy import normalize_category_and_sub

    collected: List[Dict[str, Any]] = []
    telemetry: Dict[str, Dict[str, Any]] = {}

    def _run_site(sid: str):
        sup = SUPPLIERS_MAP.get(sid)
        if not sup:
            return sid, [], {"status": "error", "items_count": 0}
        try:
            rows, tel = sync_configured_site(sup)
            norm_rows = []
            for r in rows or []:
                cat, cat_lbl, sub = normalize_category_and_sub(
                    r.get("category", ""),
                    r.get("subcategory", ""),
                    r.get("title", ""),
                    r.get("origin_type", ""),
                )
                r["category"] = cat
                r["category_label"] = cat_lbl
                r["subcategory"] = sub
                norm_rows.append(r)
            out_tel = dict(tel or {})
            out_tel["status"] = "live_ok" if norm_rows else (out_tel.get("status") or "empty")
            out_tel["items_count"] = len(norm_rows)
            if out_tel.get("latency_ms") and not out_tel.get("response_ms"):
                out_tel["response_ms"] = int(out_tel["latency_ms"])
            if out_tel.get("last_sync_at") and not out_tel.get("last_sync"):
                out_tel["last_sync"] = out_tel["last_sync_at"]
            return sid, norm_rows, out_tel
        except Exception as exc:
            return sid, [], {"status": "error", "items_count": 0, "error": str(exc)[:120]}

    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = [pool.submit(_run_site, sid) for sid in LIVE_SITE_CONFIGS.keys()]
        for fut in as_completed(futs):
            sid, rows, tel = fut.result()
            collected.extend(rows)
            telemetry[sid] = tel

    # Quick health probe on remaining major sources
    for s in SUPPLIERS:
        sid = s["id"]
        if sid not in telemetry:
            try:
                pr = probe_source_health(s.get("website") or "")
                err_str = str(pr.get("error") or "")
                st_val = "reachable" if pr.get("ok") else ("waf" if "WAF" in err_str else "b2b_ready")
                telemetry[sid] = {
                    "status": st_val,
                    "http_code": int(pr.get("http_code") or 0),
                    "response_ms": int(pr.get("latency_ms") or 0),
                    "items_count": 0,
                }
            except Exception:
                telemetry[sid] = {"status": "b2b_ready", "items_count": 0}

    return collected, telemetry


def _copy_static_to_docs() -> None:
    os.makedirs(DOCS_DIR, exist_ok=True)
    for root, dirs, files in os.walk(STATIC_DIR):
        rel_dir = os.path.relpath(root, STATIC_DIR)
        target_dir = DOCS_DIR if rel_dir == "." else os.path.join(DOCS_DIR, rel_dir)
        os.makedirs(target_dir, exist_ok=True)
        for fn in files:
            src = os.path.join(root, fn)
            dst = os.path.join(target_dir, fn)
            shutil.copy2(src, dst)
    # Prevent GitHub Jekyll from ignoring dot/underscore assets
    with open(os.path.join(DOCS_DIR, ".nojekyll"), "w", encoding="utf-8") as f:
        f.write("")


def build_pages(scrape: bool = False, max_items: int = 2400) -> Dict[str, Any]:
    _copy_static_to_docs()

    items: List[Dict[str, Any]] = []
    telemetry: Dict[str, Dict[str, Any]] = {}
    total_full = 0

    if scrape:
        items, telemetry = _scrape_live_items()
        total_full = len(items)
        # Preserve existing snapshot items & healthy telemetry if scrape yielded too few (e.g., geo-blocked runner IP)
        existing_snap = os.path.join(DOCS_DIR, "snapshot.json")
        if len(items) < 200 and os.path.isfile(existing_snap):
            try:
                prev = json.loads(open(existing_snap, "r", encoding="utf-8").read())
                prev_items = prev.get("items") or []
                if len(prev_items) > len(items):
                    print(f"[build_pages] Live runner fetched {len(items)} items (<200); preserving {len(prev_items)} previous snapshot items.")
                    seen = {x.get("id") for x in items}
                    for pi in prev_items:
                        if pi.get("id") not in seen:
                            items.append(pi)
                    prev_total = int(prev.get("total_full_catalog") or 0)
                    if prev_total > total_full:
                        total_full = prev_total
                    for ps in (prev.get("sources") or []):
                        psid = ps.get("id")
                        pst = ps.get("status")
                        cur_t = telemetry.get(psid) or {}
                        if psid and pst and pst != "error" and int(cur_t.get("items_count") or 0) == 0:
                            telemetry[psid] = {
                                "status": pst,
                                "items_count": int(ps.get("items_count") or 0),
                                "last_sync": ps.get("last_sync") or "",
                                "http_code": int(ps.get("http_code") or 0),
                                "response_ms": int(ps.get("response_ms") or 0),
                            }
            except Exception:
                pass
    elif os.path.isfile(DB_PATH):
        storage = RadarStorage(DB_PATH)
        items = storage.load_all_items(SUPPLIERS_MAP)
        telemetry = storage.load_source_statuses()
        total_full = len(items)

    balanced = _select_balanced_items(items, max_items=max_items)
    sanitized_items = [_sanitize_item(it) for it in balanced]

    sup_counts: Dict[str, int] = defaultdict(int)
    for it in sanitized_items:
        sup_counts[it["supplier_id"]] += 1

    sanitized_sources: List[Dict[str, Any]] = []
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for s in SUPPLIERS:
        sid = s["id"]
        tel = telemetry.get(sid) or {}
        merged = dict(s)
        merged["status"] = tel.get("status") or ("live_ok" if sup_counts.get(sid, 0) > 0 else "b2b_ready")
        merged["items_count"] = sup_counts.get(sid, 0)
        merged["last_sync"] = tel.get("last_sync") or now_iso
        if tel.get("http_code"):
            merged["http_code"] = tel.get("http_code")
        if tel.get("response_ms"):
            merged["response_ms"] = tel.get("response_ms")
        clean_s = {k: merged[k] for k in PUBLIC_SOURCE_FIELDS if k in merged and merged[k] is not None}
        sanitized_sources.append(clean_s)

    settlements = [
        {
            "id": row[0],
            "name": row[1],
            "region": row[2],
            "federal_district": row[3],
            "fd": row[3],
            "lat": row[4],
            "lon": row[5],
            "tier": row[6],
            "has_tk_terminal": row[6] in ("macro", "regional", "city", "air"),
            "has_cdek_pvz": row[6] in ("macro", "regional", "city", "town", "air"),
        }
        for row in BUILTIN_SETTLEMENTS_RAW
    ]

    snapshot = {
        "app": "STORM PRINT RADAR",
        "version": APP_VERSION,
        "generated_at": now_iso,
        "total_full_catalog": total_full or len(sanitized_items),
        "snapshot_items_count": len(sanitized_items),
        "sources": sanitized_sources,
        "settlements": settlements,
        "items": sanitized_items,
    }

    snap_path = os.path.join(DOCS_DIR, "snapshot.json")
    with open(snap_path, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, ensure_ascii=False, separators=(",", ":"))

    size_kb = os.path.getsize(snap_path) / 1024.0
    summary = {
        "docs_dir": DOCS_DIR,
        "snapshot_path": snap_path,
        "items_exported": len(sanitized_items),
        "sources_exported": len(sanitized_sources),
        "settlements_exported": len(settlements),
        "snapshot_kb": round(size_kb, 1),
    }
    print(f"[build_pages] Ready: {summary['items_exported']} items, {summary['sources_exported']} sources, {summary['snapshot_kb']} KB")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build STORM PRINT RADAR GitHub Pages bundle")
    parser.add_argument("--scrape", action="store_true", help="Run live RF scrapers instead of reading local SQLite DB")
    parser.add_argument("--max-items", type=int, default=2400, help="Max catalog items to embed in snapshot.json")
    args = parser.parse_args()
    build_pages(scrape=args.scrape, max_items=args.max_items)
