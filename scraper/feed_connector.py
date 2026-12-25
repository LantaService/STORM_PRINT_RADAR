# -*- coding: utf-8 -*-
"""
Official Sanctioned B2B Feed & Partner API Connector for STORM PRINT RADAR.
Supports documented corporate integrations without bypassing access controls:
  - Yandex Market Language (YML / XML <yml_catalog><shop><offers><offer>)
  - Corporate B2B Price Lists (.csv, .tsv, .json)
  - Official Partner REST/Feed URLs with authorized headers (Ozon Seller/Partner API,
    Yandex Market Partner API, Merlion B2B, VTT, Ramis, Komus, etc.)
"""

import csv
import io
import json
import os
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any, Dict, List, Optional
import requests
from core.config import DATA_DIR, FEEDS_REGISTRY_PATH, INCOMING_PRICES_DIR

FEEDS_CONFIG_FILE = FEEDS_REGISTRY_PATH

_GENUINE_PLACEHOLDER_BASENAMES = (
    "nophoto", "no-photo", "no_photo", "noimage", "no-image", "no_image",
    "wait-load-img", "placeholder", "stub_", "net-foto", "net_foto", "nofoto"
)


def normalize_image_url(raw_url: str) -> str:
    """Normalize CDN mirrors (e.g. InSales Russia), encode Cyrillic paths, and reject true placeholders."""
    u = (raw_url or "").strip()
    if not u or not u.startswith(("http://", "https://")):
        return ""
    u = u.replace("://cdn.insales-shop.ru/", "://static.insales.ru/")
    u = u.replace("://static-eu.insales.ru/", "://static.insales.ru/")
    try:
        sp = urllib.parse.urlsplit(u)
        basename = os.path.basename(urllib.parse.unquote(sp.path)).lower()
        if not basename or any(tok in basename for tok in _GENUINE_PLACEHOLDER_BASENAMES):
            return ""
        clean_path = urllib.parse.quote(urllib.parse.unquote(sp.path), safe="/:@!$&'()*+,;=-._~")
        return urllib.parse.urlunsplit((sp.scheme, sp.netloc, clean_path, sp.query, sp.fragment))
    except Exception:
        return u


def parse_ru_float(val: Any) -> float:
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return round(float(val), 2)
    s = str(val).strip().replace("\xa0", "").replace(" ", "").replace(",", ".")
    s = re.sub(r"[^0-9\.]", "", s)
    if not s:
        return 0.0
    try:
        return round(float(s), 2)
    except Exception:
        return 0.0


def classify_item_category(title: str) -> tuple:
    from core.taxonomy import normalize_category_and_sub
    return normalize_category_and_sub("", "", title)



def parse_feed_payload(
    content: str,
    supplier_obj: Dict[str, Any],
    filename_hint: str = "",
) -> List[Dict[str, Any]]:
    """Parse YML/XML, CSV/TSV, or JSON official supplier feed into normalized catalog items."""
    text = (content or "").strip()
    if not text:
        return []

    sup_id = supplier_obj.get("id", "b2b_feed")
    items: List[Dict[str, Any]] = []

    # 1. XML / YML (<yml_catalog> or <offers><offer>)
    if text.startswith("<") or filename_hint.lower().endswith((".xml", ".yml")):
        try:
            root = ET.fromstring(text)
            offers = root.findall(".//offer") or root.findall(".//item")
            for idx, off in enumerate(offers):
                oid = off.get("id") or off.findtext("id") or str(idx + 1)
                avail_attr = off.get("available", "true").lower()
                title = (
                    off.findtext("name")
                    or off.findtext("model")
                    or off.findtext("title")
                    or ""
                ).strip()
                price = parse_ru_float(off.findtext("price"))
                if not title or price <= 0:
                    continue
                old_price = parse_ru_float(off.findtext("oldprice")) or price
                vendor = (off.findtext("vendor") or "OEM").strip()
                vcode = (off.findtext("vendorCode") or off.findtext("sku") or off.findtext("article") or f"{sup_id.upper()}-{oid}").strip()
                url = (off.findtext("url") or supplier_obj.get("website") or "").strip()
                pic = (off.findtext("picture") or "").strip()
                desc = (off.findtext("description") or title).strip()
                qty_raw = off.findtext("count") or off.findtext("stock") or off.findtext("outlet/instock")
                qty = int(parse_ru_float(qty_raw)) if qty_raw is not None else (15 if avail_attr != "false" else 0)

                specs = {"Бренд": vendor, "Код OEM / Артикул": vcode}
                compat = [f"Техника {vendor}", vcode]
                for param in off.findall("param"):
                    pname = (param.get("name") or "").strip()
                    pval = (param.text or "").strip()
                    if pname and pval:
                        specs[pname] = pval[:140]
                        if "совмест" in pname.lower() or "модел" in pname.lower():
                            compat.extend([m.strip() for m in re.split(r"[,;/]+", pval) if m.strip()][:8])

                cat, cat_label, sub = classify_item_category(title)
                items.append({
                    "id": f"feed-{sup_id}-{oid}",
                    "title": title[:180],
                    "category": cat,
                    "category_label": cat_label,
                    "subcategory": sub,
                    "brand": vendor,
                    "oem_part": vcode[:36],
                    "sku": f"{sup_id.upper()}-{oid}",
                    "origin_type": "compatible" if "совместим" in sub.lower() else "oem",
                    "origin_label": "Официальный прайс B2B",
                    "compatibility": list(dict.fromkeys(compat)),
                    "specs": specs,
                    "description": desc[:300],
                    "price_rub": price,
                    "prev_price_rub": old_price,
                    "wholesale_price_rub": round(price * 0.94, 2),
                    "wholesale_min_qty": 3,
                    "vat_included": True,
                    "vat_label": supplier_obj.get("vat_label", "В т.ч. НДС 20%"),
                    "stock_qty": qty,
                    "stock_status": "В наличии" if qty > 0 else "Под заказ",
                    "stock_label": f"В наличии: {qty} шт." if qty > 0 else "Под заказ",
                    "warehouse_city": supplier_obj.get("city", "Москва"),
                    "delivery_hours": supplier_obj.get("delivery_hours", 24),
                    "delivery_label": supplier_obj.get("delivery_label", "1-2 дня"),
                    "payment_score": supplier_obj.get("payment_score", 9.5),
                    "payment_methods": supplier_obj.get("payment_methods", ["Счёт с НДС 20%", "ЭДО"]),
                    "has_edo": True,
                    "has_postpay": supplier_obj.get("has_postpay", True),
                    "image_url": f"/api/image-proxy?url={urllib.parse.quote(pic)}&cat={cat}&sub={urllib.parse.quote(sub)}&brand={urllib.parse.quote(vendor)}&code={urllib.parse.quote(vcode)}" if pic else f"/api/svg-thumb?cat={cat}&sub={urllib.parse.quote(sub)}&brand={urllib.parse.quote(vendor)}&code={urllib.parse.quote(vcode)}",
                    "external_image_url": pic,
                    "product_url": url,
                    "is_live_scraped": True,
                    "updated_at": datetime.utcnow().isoformat() + "Z",
                    "supplier": supplier_obj,
                })
            return items
        except Exception:
            pass

    # 2. JSON array or {"items": [...]} / {"result": {"items": [...]}}
    if text.startswith(("{", "[")) or filename_hint.lower().endswith(".json"):
        try:
            data = json.loads(text)
            rows = data if isinstance(data, list) else (
                data.get("items") or data.get("offers") or data.get("products") or (data.get("result") or {}).get("items") or []
            )
            for idx, r in enumerate(rows):
                if not isinstance(r, dict):
                    continue
                title = str(r.get("title") or r.get("name") or r.get("model") or "").strip()
                price = parse_ru_float(r.get("price_rub") or r.get("price") or r.get("min_price"))
                if not title or price <= 0:
                    continue
                oid = str(r.get("id") or r.get("offer_id") or r.get("sku") or (idx + 1))
                vendor = str(r.get("brand") or r.get("vendor") or "OEM").strip()
                oem = str(r.get("oem_part") or r.get("vendorCode") or r.get("article") or r.get("offer_id") or oid).strip()
                qty = int(parse_ru_float(r.get("stock_qty") if r.get("stock_qty") is not None else r.get("stock", 10)))
                url = str(r.get("product_url") or r.get("url") or supplier_obj.get("website") or "").strip()
                pic = str(r.get("external_image_url") or r.get("picture") or r.get("image") or "").strip()
                cat, cat_label, sub = classify_item_category(title)
                items.append({
                    "id": f"feed-{sup_id}-{oid}",
                    "title": title[:180],
                    "category": cat,
                    "category_label": cat_label,
                    "subcategory": sub,
                    "brand": vendor,
                    "oem_part": oem[:36],
                    "sku": str(r.get("sku") or f"{sup_id.upper()}-{oid}"),
                    "origin_type": "compatible" if "совместим" in sub.lower() else "oem",
                    "origin_label": "Официальный API / Фид",
                    "compatibility": r.get("compatibility") if isinstance(r.get("compatibility"), list) else [f"Техника {vendor}", oem],
                    "specs": r.get("specs") if isinstance(r.get("specs"), dict) else {"Бренд": vendor, "OEM / Артикул": oem},
                    "description": title,
                    "price_rub": price,
                    "prev_price_rub": price,
                    "wholesale_price_rub": round(price * 0.94, 2),
                    "wholesale_min_qty": 3,
                    "vat_included": True,
                    "vat_label": supplier_obj.get("vat_label", "В т.ч. НДС 20%"),
                    "stock_qty": qty,
                    "stock_status": "В наличии" if qty > 0 else "Под заказ",
                    "stock_label": f"В наличии: {qty} шт." if qty > 0 else "Под заказ",
                    "warehouse_city": supplier_obj.get("city", "Москва"),
                    "delivery_hours": supplier_obj.get("delivery_hours", 24),
                    "delivery_label": supplier_obj.get("delivery_label", "1-2 дня"),
                    "payment_score": supplier_obj.get("payment_score", 9.5),
                    "payment_methods": supplier_obj.get("payment_methods", ["Счёт с НДС 20%", "ЭДО"]),
                    "has_edo": True,
                    "has_postpay": supplier_obj.get("has_postpay", True),
                    "image_url": f"/api/image-proxy?url={urllib.parse.quote(pic)}&cat={cat}&sub={urllib.parse.quote(sub)}&brand={urllib.parse.quote(vendor)}&code={urllib.parse.quote(oem)}" if pic else f"/api/svg-thumb?cat={cat}&sub={urllib.parse.quote(sub)}&brand={urllib.parse.quote(vendor)}&code={urllib.parse.quote(oem)}",
                    "external_image_url": pic,
                    "product_url": url,
                    "is_live_scraped": True,
                    "updated_at": datetime.utcnow().isoformat() + "Z",
                    "supplier": supplier_obj,
                })
            return items
        except Exception:
            pass

    # 3. CSV / TSV Price-List (semicolon, comma, or tab delimited)
    try:
        sample = text[:4096]
        delim = ";" if sample.count(";") >= sample.count(",") else ("," if sample.count(",") >= sample.count("\t") else "\t")
        reader = csv.DictReader(io.StringIO(text), delimiter=delim)
        for idx, row in enumerate(reader):
            norm = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            title = (
                norm.get("наименование") or norm.get("название") or norm.get("товар")
                or norm.get("title") or norm.get("name") or ""
            )
            price = parse_ru_float(
                norm.get("цена") or norm.get("цена с ндс") or norm.get("цена_с_ндс_руб")
                or norm.get("стоимость") or norm.get("price") or norm.get("price_rub")
            )
            if not title or price <= 0:
                continue
            oem = (
                norm.get("oem") or norm.get("артикул") or norm.get("код")
                or norm.get("part") or norm.get("sku") or norm.get("vendorcode") or f"{idx + 1}"
            )
            brand = norm.get("бренд") or norm.get("производитель") or norm.get("brand") or norm.get("vendor") or "OEM"
            qty_str = norm.get("остаток") or norm.get("количество") or norm.get("наличие") or norm.get("stock") or "10"
            qty = int(parse_ru_float(qty_str)) if any(ch.isdigit() for ch in qty_str) else 10
            url = norm.get("url") or norm.get("ссылка") or norm.get("ссылка_на_позицию") or supplier_obj.get("website", "")
            pic = normalize_image_url(
                norm.get("изображение") or norm.get("фото") or norm.get("картинка")
                or norm.get("image") or norm.get("picture") or norm.get("external_image_url") or ""
            )
            compat_raw = norm.get("совместимость") or norm.get("compatibility") or ""
            compat = [m.strip() for m in re.split(r"[,;/]+", compat_raw) if m.strip()] or [f"Техника {brand}", oem]
            cat, cat_label, sub = classify_item_category(title)
            oid = re.sub(r"[^A-Za-z0-9\-_]", "", oem)[:24] or str(idx + 1)
            items.append({
                "id": f"feed-{sup_id}-{oid}-{idx}",
                "title": title[:180],
                "category": cat,
                "category_label": cat_label,
                "subcategory": sub,
                "brand": brand,
                "oem_part": oem[:36],
                "sku": f"{sup_id.upper()}-{oid}",
                "origin_type": "compatible" if "совместим" in sub.lower() else "oem",
                "origin_label": "Прайс-лист B2B",
                "compatibility": compat,
                "specs": {"Бренд": brand, "Артикул / OEM": oem},
                "description": title,
                "price_rub": price,
                "prev_price_rub": price,
                "wholesale_price_rub": round(price * 0.94, 2),
                "wholesale_min_qty": 3,
                "vat_included": True,
                "vat_label": supplier_obj.get("vat_label", "В т.ч. НДС 20%"),
                "stock_qty": qty,
                "stock_status": "В наличии" if qty > 0 else "Под заказ",
                "stock_label": f"В наличии: {qty} шт." if qty > 0 else "Под заказ",
                "warehouse_city": supplier_obj.get("city", "Москва"),
                "delivery_hours": supplier_obj.get("delivery_hours", 24),
                "delivery_label": supplier_obj.get("delivery_label", "1-2 дня"),
                "payment_score": supplier_obj.get("payment_score", 9.5),
                "payment_methods": supplier_obj.get("payment_methods", ["Счёт с НДС 20%", "ЭДО"]),
                "has_edo": True,
                "has_postpay": supplier_obj.get("has_postpay", True),
                "image_url": f"/api/image-proxy?url={urllib.parse.quote(pic)}&cat={cat}&sub={urllib.parse.quote(sub)}&brand={urllib.parse.quote(brand)}&code={urllib.parse.quote(oem)}" if pic else f"/api/svg-thumb?cat={cat}&sub={urllib.parse.quote(sub)}&brand={urllib.parse.quote(brand)}&code={urllib.parse.quote(oem)}",
                "external_image_url": pic,
                "product_url": url,
                "is_live_scraped": True,
                "updated_at": datetime.utcnow().isoformat() + "Z",
                "supplier": supplier_obj,
            })
    except Exception:
        pass

    return items


_INCOMING_MTIMES: Dict[str, float] = {}


def scan_incoming_prices_folder(sources_map: Dict[str, Dict[str, Any]], force: bool = False) -> List[Dict[str, Any]]:
    """Auto-watch `data/incoming_prices/` for corporate B2B price lists (.xml, .yml, .csv, .tsv, .json)."""
    os.makedirs(INCOMING_PRICES_DIR, exist_ok=True)
    readme_p = os.path.join(INCOMING_PRICES_DIR, "README_IMPORT.txt")
    if not os.path.exists(readme_p):
        try:
            with open(readme_p, "w", encoding="utf-8") as rf:
                rf.write(
                    "STORM PRINT RADAR - Папка автоимпорта прайс-листов B2B\n"
                    "Поместите сюда выгрузки .xml, .yml, .csv, .tsv или .json (из 1С, Merlion, OCS, Treolan, Marvel, Комус, Ozon, WB).\n"
                    "Имя файла может начинаться с ID поставщика (например: merlion_price.xml, komus_b2b.csv).\n"
                    "Система автоматически подхватывает новые и обновлённые файлы каждые 5 минут!\n"
                )
        except Exception:
            pass

    imported: List[Dict[str, Any]] = []
    for fname in os.listdir(INCOMING_PRICES_DIR):
        if not fname.lower().endswith((".xml", ".yml", ".csv", ".tsv", ".json")):
            continue
        fpath = os.path.join(INCOMING_PRICES_DIR, fname)
        if not os.path.isfile(fpath):
            continue
        try:
            mtime = os.path.getmtime(fpath)
            if not force and _INCOMING_MTIMES.get(fpath) == mtime:
                continue
            _INCOMING_MTIMES[fpath] = mtime
            stem = os.path.splitext(fname)[0].lower()
            matched_sup = None
            for sid, sobj in sources_map.items():
                if stem == sid or stem.startswith(sid + "_") or stem.startswith(sid + "-"):
                    matched_sup = sobj
                    break
            if not matched_sup:
                matched_sup = {
                    "id": f"folder_{re.sub(r'[^a-z0-9_]', '_', stem)[:20]}",
                    "name": f"Прайс-лист ({stem.upper()})",
                    "city": "Москва",
                    "edo": "Диадок, СБИС",
                    "vat_label": "В т.ч. НДС 20%",
                    "delivery_hours": 24,
                    "delivery_label": "1-2 дня",
                    "payment_score": 9.6,
                }
            raw_bytes = open(fpath, "rb").read()
            try:
                content = raw_bytes.decode("utf-8-sig")
            except UnicodeDecodeError:
                content = raw_bytes.decode("cp1251", errors="replace")
            imported.extend(parse_feed_payload(content, matched_sup, fname))
        except Exception as e:
            print(f"[FeedConnector] Incoming file error ({fname}): {e}")
    return imported


def load_registered_feeds() -> List[Dict[str, Any]]:
    if not os.path.exists(FEEDS_CONFIG_FILE):
        return []
    try:
        with open(FEEDS_CONFIG_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, list) else d.get("feeds", [])
    except Exception:
        return []


def mask_registered_feeds(feeds: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Return feed list without exposing raw api_key or client_id secrets."""
    from core.vault import mask_hint
    masked: List[Dict[str, Any]] = []
    for f in feeds or []:
        if not isinstance(f, dict):
            continue
        item = dict(f)
        api_key = str(item.pop("api_key", "") or "")
        client_id = str(item.pop("client_id", "") or "")
        item["has_api_key"] = bool(api_key)
        item["api_key_hint"] = mask_hint(api_key) if api_key else ""
        item["has_client_id"] = bool(client_id)
        item["client_id_hint"] = mask_hint(client_id) if client_id else ""
        masked.append(item)
    return masked


def save_registered_feeds(feeds: List[Dict[str, Any]]):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(FEEDS_CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump({"feeds": feeds}, f, ensure_ascii=False, indent=2)


def fetch_remote_feed(feed_cfg: Dict[str, Any], supplier_obj: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Fetch an official supplier YML/XML/CSV/JSON feed or REST API endpoint with authorized headers (WB, Ozon, Yandex Market, B2B)."""
    url = (feed_cfg.get("url") or "").strip()
    api_key = (feed_cfg.get("api_key") or "").strip()
    client_id = (feed_cfg.get("client_id") or "").strip()
    sid = supplier_obj.get("id", "")

    if not url and api_key:
        if "wildberries" in sid:
            url = "https://discounts-prices-api.wildberries.ru/api/v2/list/goods/filter?limit=500"
        elif "ozon" in sid:
            url = "https://api-seller.ozon.ru/v4/product/info/prices"

    if not url.startswith(("http://", "https://")):
        return []
    from core.config import VERIFY_SSL
    from core.ratelimit import safe_fetch_with_redirects
    from scraper.http_client import decode_response_text, SHARED_SESSION

    headers = {"User-Agent": "STORM-PRINT-RADAR-B2B-Client/2.4.0", "Accept": "application/json, application/xml, text/xml, */*"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}" if not api_key.lower().startswith(("bearer ", "basic ")) else api_key
        headers["Api-Key"] = api_key
    if client_id:
        headers["Client-Id"] = client_id

    if "api-seller.ozon.ru" in url:
        headers["Content-Type"] = "application/json"
        r = safe_fetch_with_redirects(
            SHARED_SESSION,
            "POST",
            url,
            headers=headers,
            json_body={"filter": {"visibility": "ALL"}, "last_id": "", "limit": 500},
            timeout=(5.0, 12.0),
            verify=VERIFY_SSL,
        )
        r.raise_for_status()
        d = r.json()
        oz_items = (d.get("result") or {}).get("items") or d.get("items") or []
        norm_rows = []
        for it in oz_items:
            pr_obj = it.get("price") or {}
            p_val = pr_obj.get("price") or pr_obj.get("marketing_seller_price") or it.get("price") or 0
            pid = it.get("product_id") or it.get("offer_id") or ""
            oid = it.get("offer_id") or str(pid)
            norm_rows.append({
                "id": str(pid or oid),
                "title": it.get("name") or f"Позиция Ozon Seller {oid}",
                "oem_part": str(oid),
                "sku": f"OZON-{pid or oid}",
                "price_rub": p_val,
                "product_url": f"https://www.ozon.ru/search/?text={urllib.parse.quote(str(oid))}",
            })
        return parse_feed_payload(json.dumps(norm_rows, ensure_ascii=False), supplier_obj, "ozon.json")

    if "wildberries.ru" in url and "list/goods/filter" in url:
        headers["Authorization"] = api_key
        r = safe_fetch_with_redirects(
            SHARED_SESSION,
            "GET",
            url,
            headers=headers,
            timeout=(5.0, 12.0),
            verify=VERIFY_SSL,
        )
        r.raise_for_status()
        d = r.json()
        wb_goods = ((d.get("data") or {}).get("listGoods")) or []
        norm_rows = []
        for g in wb_goods:
            nm_id = g.get("nmID")
            vcode = g.get("vendorCode") or str(nm_id)
            sizes = g.get("sizes") or [{}]
            p_val = sizes[0].get("discountedPrice") or sizes[0].get("price") or 0
            norm_rows.append({
                "id": str(nm_id),
                "title": f"Артикул WB {nm_id} ({vcode})",
                "oem_part": str(vcode),
                "sku": f"WB-{nm_id}",
                "price_rub": p_val,
                "product_url": f"https://www.wildberries.ru/catalog/{nm_id}/detail.aspx" if nm_id else f"https://www.wildberries.ru/catalog/0/search.aspx?search={urllib.parse.quote(str(vcode))}",
            })
        return parse_feed_payload(json.dumps(norm_rows, ensure_ascii=False), supplier_obj, "wb.json")

    r = safe_fetch_with_redirects(
        SHARED_SESSION,
        "GET",
        url,
        headers=headers,
        timeout=(5.0, 14.0),
        verify=VERIFY_SSL,
    )
    r.raise_for_status()
    return parse_feed_payload(decode_response_text(r), supplier_obj, url)
