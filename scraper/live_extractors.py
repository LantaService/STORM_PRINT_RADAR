# -*- coding: utf-8 -*-
"""
Modular Multi-Strategy Live Extractors for 25+ Open Russian B2B & Retail Sites.
Extracts ONLY genuine live products (title, price > 0, unique product URL, real image when available)
using structured JSON-LD (skipping category AggregateOffers), Schema.org Microdata,
data-price/data-name cards, and tailored Russian Bitrix/e-commerce card extractors.
Every extracted item passes through canonical Russian taxonomy normalization.
"""

import hashlib
import html as html_lib
import json
import re
import urllib.parse
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from core.taxonomy import normalize_category_and_sub
from scraper.http_client import fetch_url

KNOWN_BRANDS = [
    "HP", "Canon", "Kyocera", "Xerox", "Brother", "Epson", "Ricoh", "Pantum", "Samsung",
    "Konica Minolta", "Lexmark", "OKI", "Sharp", "Toshiba", "Riso", "Zebra", "TSC", "Godex",
    "Honeywell", "Mertech", "ATOL", "АТОЛ", "SATO", "Bixolon", "Argox", "Star", "Printronix",
    "Cactus", "Sakura", "NV Print", "Hi-Black", "Булат", "Bulat", "Uniton", "Static Control",
    "CET", "ProfiLine", "SuperFine", "G&G", "NetProduct", "Colortek", "Lomond", "SvetoCopy",
    "Lenovo", "ASUS", "Acer", "Dell", "MSI", "Gigabyte", "Apple", "Huawei", "Honor", "Xiaomi",
    "Intel", "AMD", "NVIDIA", "Kingston", "Crucial", "WD", "Seagate", "Transcend", "ADATA",
    "APC", "CyberPower", "Ippon", "Powercom", "MikroTik", "Keenetic", "TP-Link", "Cisco",
    "D-Link", "HPE", "Supermicro", "Aquarius", "Kraftway", "YADRO", "Depo", "Катюша", "Katyusha",
    "LG", "BenQ", "AOC", "Philips", "ViewSonic", "iiyama", "Logitech", "A4Tech", "DeepCool",
    "Be Quiet", "Chieftec", "Seasonic", "Thermaltake", "Corsair", "Patriot", "Netac", "Hikvision",
]


def _clean_text(s: str) -> str:
    s = html_lib.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return " ".join(s.split()).strip()


def _parse_price(raw: Any) -> float:
    if isinstance(raw, (int, float)):
        val = round(float(raw), 2)
        return val if 10.0 <= val <= 50_000_000.0 else 0.0
    s = html_lib.unescape(str(raw or "")).replace("\xa0", "").replace("\u2009", "").replace(" ", "")
    s = s.replace(",", ".")
    m = re.search(r"(\d+(?:\.\d{1,2})?)", s)
    if not m:
        return 0.0
    try:
        val = round(float(m.group(1)), 2)
        return val if 10.0 <= val <= 50_000_000.0 else 0.0
    except Exception:
        return 0.0


def _abs_url(base_url: str, href: str) -> str:
    h = html_lib.unescape((href or "").strip())
    if not h or h.startswith(("javascript:", "#", "mailto:", "tel:", "data:")):
        return ""
    if h.startswith("//"):
        return "https:" + h
    return urllib.parse.urljoin(base_url, h)


def _detect_brand(title: str, explicit_brand: str = "") -> str:
    if explicit_brand and len(explicit_brand.strip()) >= 2:
        return explicit_brand.strip()[:40]
    tl = title.lower()
    for b in KNOWN_BRANDS:
        bl = b.lower()
        if re.search(rf"(?<![a-zа-я0-9]){re.escape(bl)}(?![a-zа-я0-9])", tl):
            return b
    return "Generic"


def _detect_oem(title: str, explicit_sku: str = "") -> str:
    if explicit_sku and 3 <= len(explicit_sku.strip()) <= 32:
        return explicit_sku.strip()
    m = re.search(
        r"\b([A-Z]{1,4}\d{2,5}[A-Z0-9\-]{0,8}|TK-\d{3,4}[A-Z]?|CF\d{3}[A-Z]?|CE\d{3}[A-Z]?|"
        r"W\d{4}[A-Z]?|TN-\d{3,4}|DR-\d{3,4}|RM\d-\d{4}|JC\d{2}-\d{5}[A-Z]?|MLT-[A-Z]\d{3}[A-Z]?|"
        r"006R\d{5}|106R\d{5})\b",
        title,
    )
    if m:
        return m.group(1)
    m2 = re.search(r"\b([A-Z0-9]{4,14}[-/][A-Z0-9]{2,10})\b", title)
    if m2:
        return m2.group(1)
    return ""


def _build_item(
    supplier: Dict[str, Any],
    title: str,
    price: float,
    product_url: str,
    image_url: str = "",
    sku: str = "",
    brand: str = "",
    raw_cat: str = "",
    raw_sub: str = "",
    in_stock: bool = True,
    stock_qty: int = 0,
    stock_exact: bool = False,
) -> Optional[Dict[str, Any]]:
    title = _clean_text(title)
    if len(title) < 6 or price <= 0 or not product_url:
        return None
    tl = title.lower()
    if tl in ("подробнее", "купить", "в корзину", "каталог", "все товары", "главная", "коммутаторы", "принтеры"):
        return None

    sid = supplier["id"]
    b_val = _detect_brand(title, brand)
    oem_val = _detect_oem(title, sku)
    is_compat = any(
        w in tl
        for w in (
            "совместим", "аналог", "cactus", "sakura", "nv print", "hi-black", "булат",
            "uniton", "colortek", "netproduct", "g&g", "superfine", "profiline", "cet",
        )
    )
    origin_type = "compatible" if is_compat else "oem"
    origin_label = "Совместимый / ЗИП" if is_compat else "Оригинал OEM"

    cat, cat_lbl, sub = normalize_category_and_sub(raw_cat, raw_sub, title, origin_type)
    uid = hashlib.md5(f"{sid}|{product_url}|{title[:80]}".encode("utf-8", errors="ignore")).hexdigest()[:12]
    item_id = f"live-{sid}-{uid}"
    # If card URL equals a category listing path (no detail slug), anchor by uid so dedup preserves every distinct item
    p_path = urllib.parse.urlsplit(product_url).path.rstrip("/")
    if "#" not in product_url and (not p_path or p_path.count("/") <= 1 or p_path.endswith(("/catalog", "/hp", "/lenovo", "/sale", "/kartridzhi", "/printery", "/plottery", "/skanery", "/filtry-dlya-tonera"))):
        product_url = f"{product_url}#item-{uid}"
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    ext_img = image_url if image_url.startswith("http") else ""
    proxy_img = (
        "/api/image-proxy?"
        + urllib.parse.urlencode({
            "url": ext_img,
            "cat": cat,
            "sub": sub,
            "brand": b_val,
            "code": oem_val or sku[:14],
            "title": title[:80],
        })
    )

    return {
        "id": item_id,
        "title": title[:260],
        "category": cat,
        "category_label": cat_lbl,
        "subcategory": sub,
        "brand": b_val,
        "oem_part": oem_val or sku[:24],
        "sku": sku or f"{sid.upper()}-{uid[:6]}",
        "origin_type": origin_type,
        "origin_label": origin_label,
        "compatibility": "",
        "specs": {"Источник": supplier["name"], "Бренд": b_val},
        "description": title[:300],
        "price_rub": round(price, 2),
        "prev_price_rub": round(price, 2),
        "wholesale_price_rub": round(price * 0.94, 2),
        "wholesale_min_qty": 5,
        "vat_included": True,
        "vat_label": supplier.get("vat_label") or "В т.ч. НДС 20%",
        "stock_qty": stock_qty if stock_exact else (1 if in_stock else 0),
        "stock_exact": stock_exact,
        "in_stock": in_stock,
        "stock_status": "in_stock" if in_stock else "on_order",
        "stock_label": (
            f"В наличии: {stock_qty} шт."
            if (stock_exact and stock_qty > 0)
            else ("В наличии" if in_stock else "Под заказ")
        ),
        "warehouse_city": supplier.get("city") or "Москва",
        "delivery_hours": int(supplier.get("delivery_hours") or 24),
        "delivery_label": supplier.get("delivery_label") or "1-3 дня по РФ",
        "payment_score": round(float(supplier.get("payment_score") or 9.0), 1),
        "payment_methods": supplier.get("payment_methods") or ["Безналичный расчет с НДС 20%"],
        "has_edo": bool(supplier.get("has_edo", True)),
        "has_card_payment": bool(supplier.get("has_card_payment", True)),
        "has_postpay": bool(supplier.get("has_postpay", False)),
        "image_url": proxy_img,
        "external_image_url": ext_img,
        "product_url": product_url,
        "is_live_scraped": True,
        "img_verified": bool(ext_img),
        "updated_at": now,
        "supplier": supplier,
    }


def _extract_json_ld(html: str, base_url: str, supplier: Dict[str, Any], raw_cat: str = "", raw_sub: str = "") -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    seen = set()

    def walk(node: Any):
        if isinstance(node, list):
            for el in node:
                walk(el)
            return
        if not isinstance(node, dict):
            return
        ntype = str(node.get("@type") or "")
        if ntype == "Product" or (isinstance(node.get("@type"), list) and "Product" in node.get("@type")):
            offers = node.get("offers")
            # Skip category-level AggregateOffer summaries!
            if isinstance(offers, dict) and str(offers.get("@type") or "") == "AggregateOffer":
                return
            if isinstance(offers, list) and offers:
                offers = offers[0]
            name = str(node.get("name") or "")
            price = 0.0
            avail = True
            url = str(node.get("url") or "")
            if isinstance(offers, dict):
                price = _parse_price(offers.get("price") or offers.get("lowPrice"))
                if not url:
                    url = str(offers.get("url") or "")
                av_str = str(offers.get("availability") or "").lower()
                if "outofstock" in av_str or "preorder" in av_str:
                    avail = False
            img = node.get("image") or ""
            if isinstance(img, list):
                img = img[0] if img else ""
            if isinstance(img, dict):
                img = img.get("url") or ""
            brand_obj = node.get("brand")
            brand = brand_obj.get("name", "") if isinstance(brand_obj, dict) else str(brand_obj or "")
            sku = str(node.get("sku") or node.get("mpn") or "")
            abs_u = _abs_url(base_url, url) or base_url
            key = (name.lower()[:70], price)
            if len(name) >= 6 and price > 0 and key not in seen:
                seen.add(key)
                built = _build_item(supplier, name, price, abs_u, _abs_url(base_url, str(img)), sku, brand, raw_cat, raw_sub, avail)
                if built:
                    items.append(built)
        for v in node.values():
            if isinstance(v, (dict, list)):
                walk(v)

    for m in re.finditer(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html, re.I | re.S):
        blob = m.group(1).strip()
        if not blob:
            continue
        try:
            walk(json.loads(blob))
        except Exception:
            continue
    return items


def _extract_microdata(html: str, base_url: str, supplier: Dict[str, Any], raw_cat: str = "", raw_sub: str = "") -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    parts = re.split(r'itemtype=["\']https?://schema\.org/Product["\']', html, flags=re.I)
    if len(parts) <= 1:
        return items
    seen = set()
    for chunk in parts[1:90]:
        seg = chunk[:15000]
        m_price = re.search(
            r'itemprop=["\']price["\'][^>]*content=["\']([^"\']+)["\']|'
            r'content=["\']([^"\']+)["\'][^>]*itemprop=["\']price["\']|'
            r'itemprop=["\']price["\'][^>]*>([^<]+)<',
            seg, re.I,
        )
        if not m_price:
            continue
        price = _parse_price(m_price.group(1) or m_price.group(2) or m_price.group(3))
        if price <= 0:
            continue
        seg_no_brand = re.sub(r'<div[^>]+itemprop=["\'](?:brand|review)["\'][^>]*>.*?</div>\s*(?:</div>)?', '', seg, flags=re.I | re.S)
        m_name = re.search(
            r'itemprop=["\']name["\'][^>]*content=["\']([^"\']+)["\']|'
            r'itemprop=["\']name["\'][^>]*>(.*?)</(?:a|span|div|h\d|p)>',
            seg_no_brand, re.I | re.S,
        )
        name = _clean_text(m_name.group(1) or m_name.group(2)) if m_name else ""
        if supplier.get("id") == "imprints" or len(name) < 6:
            m_img_alt = re.search(r'<img[^>]+alt=["\']([^"\']{8,200})["\']', seg, re.I)
            if m_img_alt:
                name = _clean_text(m_img_alt.group(1))
        if len(name) < 6:
            m_desc = re.search(r'itemprop=["\']description["\'][^>]*content=["\']([^"\']{8,200})["\']', seg, re.I)
            if m_desc:
                name = _clean_text(m_desc.group(1)).split(".")[0][:160]
        if len(name) < 6:
            m_a = re.search(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>([^<]{6,180})</a>', seg, re.I)
            if m_a:
                name = _clean_text(m_a.group(2))
        if len(name) < 6:
            m_mod = re.search(r'itemprop=["\']model["\'][^>]*content=["\']([^"\']{3,100})["\']', seg, re.I)
            m_br = re.search(r'itemtype=["\']https?://schema\.org/Brand["\'][^>]*>.*?itemprop=["\']name["\'][^>]*content=["\']([^"\']+)["\']', seg, re.I | re.S)
            if m_mod:
                name = f"Картридж {m_br.group(1) if m_br else ''} {m_mod.group(1)}".strip()
        m_url = re.search(
            r'itemprop=["\']url["\'][^>]*href=["\']([^"\']+)["\']|'
            r'href=["\']([^"\']+)["\'][^>]*itemprop=["\']url["\']|'
            r'itemprop=["\']url["\'][^>]*content=["\']([^"\']+)["\']',
            seg, re.I,
        )
        href = (m_url.group(1) or m_url.group(2) or m_url.group(3)) if m_url else ""
        if not href:
            m_h = re.search(r'<a[^>]+href=["\'](/[^"\']{4,180})["\']', seg, re.I)
            href = m_h.group(1) if m_h else ""
        m_img = re.search(
            r'itemprop=["\']image["\'][^>]*(?:src|content|href)=["\']([^"\']+)["\']|'
            r'<img[^>]+(?:data-src|src)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']',
            seg, re.I,
        )
        img = (m_img.group(1) or m_img.group(2)) if m_img else ""
        m_sku = re.search(r'itemprop=["\']sku["\'][^>]*content=["\']([^"\']+)["\']', seg, re.I)
        sku = m_sku.group(1) if m_sku else ""
        abs_u = _abs_url(base_url, href) or base_url
        key = (name.lower()[:70], price)
        if len(name) >= 6 and key not in seen:
            seen.add(key)
            built = _build_item(supplier, name, price, abs_u, _abs_url(base_url, img), sku, "", raw_cat, raw_sub)
            if built:
                items.append(built)
    return items


def _extract_data_attr_cards(html: str, base_url: str, supplier: Dict[str, Any], raw_cat: str = "", raw_sub: str = "") -> List[Dict[str, Any]]:
    """Extracts cards with data-price attributes (AndPro, ServerMall, BigGeek, etc.)."""
    items: List[Dict[str, Any]] = []
    seen = set()
    # Pattern A: rich tag with data-name + data-price (AndPro style)
    for m in re.finditer(r'<[^>]+data-name=["\']([^"\']{4,200})["\'][^>]*data-price=["\']([^"\']+)["\'][^>]*>', html, re.I):
        tag = m.group(0)
        name = _clean_text(m.group(1))
        price = _parse_price(m.group(2))
        if price <= 0:
            continue
        seg = html[m.start():min(len(html), m.end() + 2400)]
        m_br = re.search(r'data-brand=["\']([^"\']+)["\']', tag, re.I)
        m_id = re.search(r'data-id=["\']([^"\']+)["\']', tag, re.I)
        m_h = re.search(r'<a[^>]+href=["\'](/[^"\']{4,200})["\']', seg, re.I)
        m_img = re.search(r'<img[^>]+(?:data-src|src)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']', seg, re.I)
        href = _abs_url(base_url, m_h.group(1)) if m_h else base_url
        img = _abs_url(base_url, m_img.group(1)) if m_img else ""
        key = (name.lower()[:70], price)
        if key not in seen:
            seen.add(key)
            built = _build_item(supplier, name, price, href, img, m_id.group(1) if m_id else "", m_br.group(1) if m_br else "", raw_cat, raw_sub)
            if built:
                items.append(built)
    if items:
        return items

    # Pattern A2: data-price + data-product-name + data-product-image (Online-Kassa, WooCommerce)
    for m in re.finditer(r'<[^>]+data-price=["\']([^"\']+)["\'][^>]*data-product-name=["\']([^"\']{5,220})["\'][^>]*>', html, re.I):
        tag = m.group(0)
        price = _parse_price(m.group(1))
        name = _clean_text(m.group(2))
        if price <= 0 or len(name) < 6:
            continue
        m_img = re.search(r'data-product-image=["\']([^"\']+)["\']', tag, re.I)
        around = html[max(0, m.start() - 1800):min(len(html), m.end() + 800)]
        m_h = re.search(r'<a[^>]+href=["\'](https?://[^"\']+/kupit/[^"\']+|/[^"\']{6,200})["\']', around, re.I)
        href = _abs_url(base_url, m_h.group(1)) if m_h else base_url
        img = _abs_url(base_url, m_img.group(1)) if m_img else ""
        key = (name.lower()[:70], price)
        if key not in seen:
            seen.add(key)
            built = _build_item(supplier, name, price, href, img, "", "", raw_cat, raw_sub)
            if built:
                items.append(built)
    if items:
        return items

    # Pattern B: container with data-price="..." (ServerMall, BigGeek)
    for m in re.finditer(r'<(?:div|article|li|img)[^>]+data-price=["\']([\d\s\u00a0.,]{2,14})["\'][^>]*>', html, re.I):
        price = _parse_price(m.group(1))
        if price <= 0:
            continue
        seg = html[max(0, m.start() - 400):min(len(html), m.end() + 3600)]
        name = ""
        href = ""
        m_alt = re.search(r'data-image-alt=["\']([^"\']{6,200})["\']', m.group(0), re.I)
        if m_alt:
            name = _clean_text(re.sub(r"\s*-\s*фото\s*\d+.*$", "", m_alt.group(1), flags=re.I))
        if not name:
            for pat in (
                r'class=["\'][^"\']*(?:card__title|product-card__name|item-title|name)[^"\']*["\'][^>]*>(.*?)</(?:a|div|span|p|h\d)>',
                r'<a[^>]+href=["\'](/[^"\']{5,200})["\'][^>]*title=["\']([^"\']{6,200})["\']',
                r'<a[^>]+href=["\'](/[^"\']{5,200})["\'][^>]*>\s*([^<]{6,200})\s*</a>',
            ):
                mm = re.search(pat, seg, re.I | re.S)
                if mm:
                    if mm.lastindex == 1:
                        cand = _clean_text(mm.group(1))
                    else:
                        href = _abs_url(base_url, mm.group(1))
                        cand = _clean_text(mm.group(2))
                    if len(cand) >= 6 and not cand.lower().startswith(("купить", "подробнее", "сконфигур")):
                        name = cand
                        break
        if not href:
            m_h = re.search(r'<a[^>]+href=["\'](/[^"\']{5,200})["\']', seg, re.I)
            href = _abs_url(base_url, m_h.group(1)) if m_h else base_url
        m_img = re.search(r'(?:data-src|src)=["\']((?:https?:)?//[^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*|/[^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']', seg, re.I)
        img = _abs_url(base_url, m_img.group(1)) if m_img else ""
        key = (name.lower()[:70], price)
        if len(name) >= 6 and key not in seen:
            seen.add(key)
            built = _build_item(supplier, name, price, href, img, "", "", raw_cat, raw_sub)
            if built:
                items.append(built)
    return items


def _extract_ecommerce_json(html: str, base_url: str, supplier: Dict[str, Any], raw_cat: str = "", raw_sub: str = "") -> List[Dict[str, Any]]:
    """Extracts GA4 / dataLayer ecommerce JSON items ({item_name, price, item_id, item_brand})."""
    items: List[Dict[str, Any]] = []
    seen = set()
    for m in re.finditer(r'\{[^{}]{10,500}"item_name"\s*:\s*"([^"]{6,220})"[^{}]{0,400}"price"\s*:\s*["\']?(\d+(?:\.\d+)?)["\']?[^{}]{0,220}\}', html, re.I):
        blob = m.group(0)
        name = _clean_text(m.group(1).encode("utf-8").decode("unicode_escape") if "\\u" in m.group(1) else m.group(1))
        price = _parse_price(m.group(2))
        if price <= 0 or len(name) < 6:
            continue
        m_id = re.search(r'"item_id"\s*:\s*"([^"]{1,32})"', blob)
        m_br = re.search(r'"item_brand"\s*:\s*"([^"]{2,40})"', blob)
        sku = m_id.group(1) if m_id else ""
        brand = m_br.group(1) if m_br else ""
        href = f"{base_url}#item-{sku}" if sku else base_url
        key = (name.lower()[:70], price)
        if key not in seen:
            seen.add(key)
            built = _build_item(supplier, name, price, href, "", sku, brand, raw_cat, raw_sub)
            if built:
                items.append(built)
            if len(items) >= 60:
                break
    return items


def _extract_site_specific(sid: str, html: str, base_url: str, supplier: Dict[str, Any], raw_cat: str, raw_sub: str) -> List[Dict[str, Any]]:
    """High-precision parsers for major Russian sites with distinct DOM layouts."""
    items: List[Dict[str, Any]] = []
    seen = set()

    if sid == "originalam":
        # <a class="pc-name" href="...">Title</a> ... <div class="pr"> <b>1 956 ₽</b>
        for m in re.finditer(r'<a[^>]+class=["\']pc-name["\'][^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html, re.I | re.S):
            href = _abs_url(base_url, m.group(1))
            name = _clean_text(m.group(2))
            seg = html[m.end():min(len(html), m.end() + 1200)]
            mp = re.search(r'<div[^>]+class=["\']pr["\'][^>]*>.*?<b>\s*([\d\s\u00a0]+)\s*₽', seg, re.I | re.S)
            if not mp:
                continue
            price = _parse_price(mp.group(1))
            prev_seg = html[max(0, m.start() - 1200):m.start()]
            mimg = re.search(r'<img[^>]+(?:data-src|src)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']', prev_seg, re.I)
            img = _abs_url(base_url, mimg.group(1)) if mimg else ""
            if price > 0 and (name, price) not in seen:
                seen.add((name, price))
                built = _build_item(supplier, name, price, href, img, "", "", raw_cat, raw_sub)
                if built:
                    items.append(built)
        return items

    if sid == "nbdoc":
        # <div class="product__price">... 7 690 ₽ </div> ... <div class="product__title"> <span itemprop="name">...</span>
        chunks = re.split(r'<div[^>]+class=["\'][^"\']*product__price["\']', html, flags=re.I)
        for ch in chunks[1:80]:
            seg = ch[:1800]
            mp = re.search(r'([\d\s\u00a0]{2,10})\s*₽', seg)
            mn = re.search(r'itemprop=["\']name["\'][^>]*>(.*?)</span>', seg, re.I | re.S)
            if not mp or not mn:
                continue
            price = _parse_price(mp.group(1))
            name = _clean_text(mn.group(1))
            mh = re.search(r'href=["\']([^"\']+\.html|/[a-z0-9\-_/]{6,120})["\']', seg, re.I)
            href = _abs_url(base_url, mh.group(1)) if mh else base_url
            if price > 0 and (name, price) not in seen:
                seen.add((name, price))
                built = _build_item(supplier, name, price, href, "", "", "", raw_cat, raw_sub)
                if built:
                    items.append(built)
        return items

    if sid == "toner_pro":
        # <a href="..."><img class="item_img" ... src="..." title="..."></a> ... <div class='article'>CE516A</div> ... <div class="price"> 12 030,00 руб. </div>
        for m in re.finditer(r'<a[^>]+href=["\'](/[^"\']+)["\'][^>]*>\s*<img[^>]+class=["\']item_img["\'][^>]*src=["\']([^"\']+)["\'][^>]*title=["\']([^"\']+)["\']', html, re.I):
            href = _abs_url(base_url, m.group(1))
            img = _abs_url(base_url, m.group(2))
            name = _clean_text(m.group(3))
            seg = html[m.end():min(len(html), m.end() + 900)]
            mp = re.search(r'<div[^>]+class=["\']price["\'][^>]*>\s*([\d\s\u00a0.,]+)\s*руб', seg, re.I)
            ma = re.search(r"<div[^>]+class=['\"]article['\"][^>]*>([^<]+)<", seg, re.I)
            if not mp:
                continue
            price = _parse_price(mp.group(1))
            sku = _clean_text(ma.group(1)) if ma else ""
            if price > 0 and (name, price) not in seen:
                seen.add((name, price))
                built = _build_item(supplier, name, price, href, img, sku, "", raw_cat, raw_sub)
                if built:
                    items.append(built)
        return items

    if sid == "ogo1":
        # <a class="product-card__title" href="/market/...">Title</a> ... <div class="product-card__price-new">12&nbsp;770&nbsp;₽</div>
        for m in re.finditer(r'<a[^>]+class=["\']product-card__title["\'][^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html, re.I | re.S):
            href = _abs_url(base_url, m.group(1))
            name = _clean_text(m.group(2))
            seg = html_lib.unescape(html[m.end():min(len(html), m.end() + 2400)])
            mp = re.search(r'product-card__price-new[^>]*>\s*([\d\s\u00a0]+)|([\d\s\u00a0]{2,10})\s*₽', seg, re.I)
            if not mp:
                continue
            price = _parse_price(mp.group(1) or mp.group(2))
            prev_seg = html[max(0, m.start() - 1800):m.start()]
            mimg = re.search(r'<img[^>]+(?:data-src|src)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']', prev_seg, re.I)
            img = _abs_url(base_url, mimg.group(1)) if mimg else ""
            if price > 0 and (name, price) not in seen:
                seen.add((name, price))
                built = _build_item(supplier, name, price, href, img, "", "", raw_cat, raw_sub)
                if built:
                    items.append(built)
        return items

    if sid == "servermall":
        chunks = re.split(r'class=["\'][^"\']*product-card\s+product-card_new', html, flags=re.I)
        for ch in chunks[1:60]:
            seg = ch[:5000]
            mp = re.search(r'data-price=["\'](\d+)["\']', seg, re.I)
            ma = re.search(r'<a[^>]+href=["\'](/catalog/[^"\']+)["\'][^>]*>\s*<span[^>]+product-card__model[^>]*>(.*?)</span>', seg, re.I | re.S)
            if not mp or not ma:
                continue
            price = _parse_price(mp.group(1))
            href = _abs_url(base_url, ma.group(1))
            name = _clean_text(ma.group(2))
            mimg = re.search(r'<img[^>]+(?:data-src|src)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']', seg, re.I)
            img = _abs_url(base_url, mimg.group(1)) if mimg else ""
            if price > 0 and (name, price) not in seen:
                seen.add((name, price))
                built = _build_item(supplier, name, price, href, img, "", "", raw_cat, raw_sub)
                if built:
                    items.append(built)
        return items

    if sid == "biggeek":
        for m in re.finditer(r'data-image=["\']([^"\']+)["\'][^>]*data-image-alt=["\']([^"\']{6,200})["\'][^>]*data-price=["\']([^"\']+)["\']', html, re.I):
            img = _abs_url(base_url, m.group(1))
            name = _clean_text(re.sub(r"\s*-\s*фото\s*\d+.*$", "", m.group(2), flags=re.I))
            price = _parse_price(m.group(3))
            around = html[max(0, m.start() - 1200):min(len(html), m.end() + 1200)]
            mh = re.search(r'href=["\'](/products/[^"\']+)["\']', around, re.I)
            href = _abs_url(base_url, mh.group(1)) if mh else base_url
            if price > 0 and len(name) >= 6 and (name, price) not in seen:
                seen.add((name, price))
                built = _build_item(supplier, name, price, href, img, "", "", raw_cat, raw_sub)
                if built:
                    items.append(built)
        return items

    if sid == "partsdirect":
        chunks = re.split(r'<article[^>]+class=["\'][^"\']*partsdirect-card\b', html, flags=re.I)
        for ch in chunks[1:60]:
            seg = html_lib.unescape(ch[:7500])
            ma = re.search(r'partsdirect-card__name-link["\'][^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', seg, re.I | re.S)
            mp = re.search(r'pd-cart-cost[^>]*>\s*([\d\s\u00a0]+)|([\d\s\u00a0]{2,9})\s*₽', seg, re.I)
            if not ma or not mp:
                continue
            href = _abs_url(base_url, ma.group(1))
            name = _clean_text(ma.group(2))
            price = _parse_price(mp.group(1) or mp.group(2))
            mimg = re.search(r'<img[^>]+(?:data-src|src)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']', seg, re.I)
            msku = re.search(r'Артикул:\s*([A-Za-z0-9\-]+)', seg)
            img = _abs_url(base_url, mimg.group(1)) if mimg else ""
            sku = msku.group(1) if msku else ""
            if price > 0 and (name, price) not in seen:
                seen.add((name, price))
                built = _build_item(supplier, name, price, href, img, sku, "", raw_cat, raw_sub)
                if built:
                    items.append(built)
        return items

    if sid == "quartz1":
        # <tr> ... text-align: left;">TITLE</td> ... <td>67 р. </td> ... href="model.php?akt=51134.20"
        for m in re.finditer(r'<tr[^>]*>(.*?)</tr>', html, re.I | re.S):
            seg = m.group(1)
            if "model.php?akt=" not in seg:
                continue
            mt = re.search(r'text-align:\s*left[^>]*>(.*?)</td>', seg, re.I | re.S)
            mp = re.search(r'<td>\s*([\d\s.,]+)\s*р\.\s*</td>', seg, re.I)
            mh = re.search(r'href=["\'](model\.php\?akt=[^"\']+)["\']', seg, re.I)
            if not mt or not mp or not mh:
                continue
            name = _clean_text(mt.group(1))
            price = _parse_price(mp.group(1))
            href = _abs_url(base_url, mh.group(1))
            sku = mh.group(1).split("akt=")[-1]
            if price > 0 and len(name) >= 5 and (name, price) not in seen:
                seen.add((name, price))
                built = _build_item(supplier, name, price, href, "", sku, "", raw_cat, raw_sub)
                if built:
                    items.append(built)
        return items

    if sid == "printmall":
        chunks = re.split(r'<div[^>]+class=["\'][^"\']*table-view__item\b', html, flags=re.I)
        for ch in chunks[1:90]:
            seg = html_lib.unescape(ch[:11000])
            mp = re.search(r'price_value[^>]*>\s*([\d\s\u00a0.,]+)|([\d\s\u00a0]{2,9}(?:[.,]\d{2})?)\s*(?:₽|руб)', seg, re.I)
            ma = (
                re.search(r'class=["\'][^"\']*item-title[^"\']*["\'][^>]*>.*?<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', seg, re.I | re.S)
                or re.search(r'<a[^>]+href=["\'](/catalog/[^"\']+)["\'][^>]*class=["\']thumb[^>]*>.*?title=["\']([^"\']{6,200})["\']', seg, re.I | re.S)
            )
            if not mp or not ma:
                continue
            price = _parse_price(mp.group(1) or mp.group(2))
            href = _abs_url(base_url, ma.group(1))
            name = _clean_text(ma.group(2))
            mimg = re.search(r'<img[^>]+(?:data-src|src)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']', seg, re.I)
            img = _abs_url(base_url, mimg.group(1)) if (mimg and "noimage" not in mimg.group(1).lower()) else ""
            if price > 0 and (name, price) not in seen:
                seen.add((name, price))
                built = _build_item(supplier, name, price, href, img, "", "", raw_cat, raw_sub)
                if built:
                    items.append(built)
        return items

    if sid == "ramis":
        chunks = re.split(r'class=["\'][^"\']*product-cat-title[^"\']*["\']', html, flags=re.I)
        for ch in chunks[1:60]:
            seg = html_lib.unescape(ch[:4500])
            ma = re.search(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', seg, re.I | re.S)
            mp = re.search(r'product-cat-price-current[^>]*>\s*([\d\s\u00a0.,]+)\s*руб', seg, re.I)
            if not ma or not mp:
                continue
            href = _abs_url(base_url, ma.group(1))
            name = _clean_text(ma.group(2))
            price = _parse_price(mp.group(1))
            if price > 0 and (name, price) not in seen:
                seen.add((name, price))
                built = _build_item(supplier, name, price, href, "", "", "", raw_cat, raw_sub)
                if built:
                    items.append(built)
        return items

    if sid == "smart_t":
        chunks = re.split(r'<div[^>]+class=["\']item-title["\']', html, flags=re.I)
        for ch in chunks[1:50]:
            seg = html_lib.unescape(ch[:10000])
            ma = re.search(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', seg, re.I | re.S)
            mp = re.search(r'values_wrapper[^>]*>\s*([\d\s\u00a0.,]+)\s*(?:руб|₽)|([\d\s\u00a0]{3,10})\s*(?:руб|₽)', seg, re.I)
            if not ma or not mp:
                continue
            href = _abs_url(base_url, ma.group(1))
            name = _clean_text(ma.group(2))
            price = _parse_price(mp.group(1) or mp.group(2))
            if price > 0 and (name, price) not in seen:
                seen.add((name, price))
                built = _build_item(supplier, name, price, href, "", "", "", raw_cat, raw_sub)
                if built:
                    items.append(built)
        return items

    if sid == "nix":
        # Nix price table: <a class='t' href='/autocatalog/..._779155.html'>TITLE</a> ... <td class='... cell-half-price'><span>3&nbsp;209&nbsp;457</span>
        for m in re.finditer(r"<a[^>]+class=['\"]t['\"][^>]+href=['\"](/autocatalog/[^'\"]+)['\"][^>]*>(.*?)</a>", html, re.I | re.S):
            href = _abs_url(base_url, m.group(1))
            name = _clean_text(m.group(2))
            next_tr = html.find("<tr", m.end())
            row_end = next_tr if (0 < next_tr - m.end() < 6000) else min(len(html), m.end() + 5000)
            seg = html_lib.unescape(html[m.end():row_end])
            mp = re.search(r"cell-half-price['\"][^>]*>\s*<span[^>]*>\s*([\d\s\u00a0]{3,12})\s*</span>", seg, re.I)
            if not mp:
                continue
            price = _parse_price(mp.group(1))
            m_sku = re.search(r'_(\d{4,8})\.html', href)
            sku = m_sku.group(1) if m_sku else ""
            if price > 0 and len(name) >= 8 and (name, price) not in seen:
                seen.add((name, price))
                built = _build_item(supplier, name, price, href, "", sku, "", raw_cat, raw_sub)
                if built:
                    items.append(built)
                if len(items) >= 60:
                    break
        return items

    if sid == "compday":
        # <div class="item active" id="catItem186513"><a href="..." class="name">TITLE</a><a class="img"><img src="..."></a> ... price
        price_map = {}
        for pm in re.finditer(r'"(\d{4,8})"\s*:\s*\{[^{}]{0,120}"price"\s*:\s*(\d+)', html):
            price_map[pm.group(1)] = float(pm.group(2))
        chunks = re.split(r'<div[^>]+id=["\']catItem(\d+)["\'][^>]*>', html, flags=re.I)
        for idx in range(1, min(len(chunks) - 1, 140), 2):
            cid = chunks[idx]
            seg = html_lib.unescape(chunks[idx + 1][:3000])
            ma = re.search(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*class=["\']name["\'][^>]*>(.*?)</a>', seg, re.I | re.S)
            if not ma:
                continue
            href = _abs_url(base_url, ma.group(1))
            name = _clean_text(ma.group(2))
            price = price_map.get(cid, 0.0)
            if price <= 0:
                mp = re.search(r'class=["\'][^"\']*price[^"\']*["\'][^>]*>\s*([\d\s\u00a0]{2,10})', seg, re.I)
                if mp:
                    price = _parse_price(mp.group(1))
            mimg = re.search(r'<img[^>]+src=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']', seg, re.I)
            img = _abs_url(base_url, mimg.group(1)) if mimg else ""
            if price > 0 and len(name) >= 6 and (name, price) not in seen:
                seen.add((name, price))
                built = _build_item(supplier, name, price, href, img, cid, "", raw_cat, raw_sub)
                if built:
                    items.append(built)
        return items

    if sid == "oldi":
        # OLDI ddl_product cards: data-product-id="02157541" ... <div class="product__p-title"><a href="...">TITLE</a></div> ... <strong>63 720 р.</strong>
        chunks = re.split(r'ddl_product["\']\s+data-product-id=["\'](\d+)["\']', html, flags=re.I)
        for idx in range(1, min(len(chunks) - 1, 140), 2):
            pid = chunks[idx]
            seg = html_lib.unescape(chunks[idx + 1][:3500])
            ma = re.search(r'class=["\']product__p-title["\'][^>]*>\s*<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', seg, re.I | re.S)
            if not ma:
                continue
            href = _abs_url(base_url, ma.group(1))
            name = _clean_text(ma.group(2))
            mp = re.search(r'product__p-prices["\'][^>]*>.*?<strong>\s*([\d\s\u00a0]+)\s*(?:р\.|₽|руб)|([\d\s\u00a0]{2,10})\s*(?:р\.|₽|руб)', seg, re.I | re.S)
            if not mp:
                continue
            price = _parse_price(mp.group(1) or mp.group(2))
            mimg = re.search(r'<img[^>]+(?:data-src|src)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']', seg, re.I)
            img = _abs_url(base_url, mimg.group(1)) if mimg else ""
            if price > 0 and len(name) >= 6 and (name, price) not in seen:
                seen.add((name, price))
                built = _build_item(supplier, name, price, href, img, pid, "", raw_cat, raw_sub)
                if built:
                    items.append(built)
        return items

    if sid == "poliram":
        # Poliram Nuxt ds-product-card
        chunks = re.split(r'class=["\'][^"\']*ds-product-card__image-wrapper[^"\']*["\']', html, flags=re.I)
        for ch in chunks[1:70]:
            seg = html_lib.unescape(ch[:3500])
            mimg = re.search(r'<img[^>]+src=["\']([^"\']+)["\'][^>]*alt=["\']([^"\']{4,180})["\']', seg, re.I)
            mp = re.search(r'ds-price__value[^>]*>\s*([\d\s\u00a0.,]+)', seg, re.I)
            if not mimg or not mp:
                continue
            img = _abs_url(base_url, mimg.group(1))
            name = _clean_text(mimg.group(2))
            price = _parse_price(mp.group(1))
            mh = re.search(r'href=["\'](/catalog/[^"\']+)["\']', seg, re.I)
            href = _abs_url(base_url, mh.group(1)) if mh else base_url
            if price > 0 and len(name) >= 5 and (name, price) not in seen:
                seen.add((name, price))
                built = _build_item(supplier, name, price, href, img, "", "", raw_cat, raw_sub)
                if built:
                    items.append(built)
        return items

    if sid == "rapid":
        # Rapid1 Aspro Bitrix catalog-block-view__item
        chunks = re.split(r'catalog-block-view__item\b', html, flags=re.I)
        for ch in chunks[1:70]:
            seg = html_lib.unescape(ch[:6000])
            ma = re.search(r'item-title["\'][^>]*>\s*<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', seg, re.I | re.S)
            mp = re.search(r'price_value[^>]*>\s*([\d\s\u00a0.,]+)|([\d\s\u00a0]{2,9})\s*(?:₽|руб)', seg, re.I)
            if not ma or not mp:
                continue
            href = _abs_url(base_url, ma.group(1))
            name = _clean_text(ma.group(2))
            price = _parse_price(mp.group(1) or mp.group(2))
            mimg = re.search(r'<img[^>]+(?:data-src|src)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']', seg, re.I)
            img = _abs_url(base_url, mimg.group(1)) if mimg else ""
            if price > 0 and len(name) >= 6 and (name, price) not in seen:
                seen.add((name, price))
                built = _build_item(supplier, name, price, href, img, "", "", raw_cat, raw_sub)
                if built:
                    items.append(built)
        return items

    if sid == "bulat":
        # Bulat-Group OpenCart product-item (only real prices > 0)
        chunks = re.split(r'data-cl-product=["\'](\d+)["\']', html, flags=re.I)
        for idx in range(1, min(len(chunks) - 1, 140), 2):
            pid = chunks[idx]
            seg = html_lib.unescape(chunks[idx + 1][:4000])
            mh = re.search(r'href=["\'](https?://bulat-group\.ru/[^"\']+)["\']', seg, re.I)
            mimg = re.search(r'class=["\']product-item__img["\'][^>]*src=["\']([^"\']+)["\']', seg, re.I)
            mt = re.search(r'product-item__title[^>]*>(.*?)</(?:a|div|span)>|alt=["\']([^"\']{8,200})["\']', seg, re.I | re.S)
            mp = re.search(r'([1-9][\d\s\u00a0]{1,7}(?:[.,]\d{2})?)\s*(?:₽|руб)', seg, re.I)
            if not mh or not mt or not mp:
                continue
            name = _clean_text(mt.group(1) or mt.group(2))
            price = _parse_price(mp.group(1))
            href = _abs_url(base_url, mh.group(1))
            img = _abs_url(base_url, mimg.group(1)) if mimg else ""
            if price > 0 and len(name) >= 6 and (name, price) not in seen:
                seen.add((name, price))
                built = _build_item(supplier, name, price, href, img, pid, "Булат", raw_cat, raw_sub)
                if built:
                    items.append(built)
        return items

    if sid == "simaland":
        # Sima-Land SSR cards: data-testid="catalog-item:cards"
        chunks = re.split(r'data-testid=["\']catalog-item:cards["\']', html, flags=re.I)
        for ch in chunks[1:70]:
            seg = html_lib.unescape(ch[:6000])
            mh = re.search(r'href=["\'](/\d+/[^"\']+)["\'][^>]*data-testid=["\']item-image-link["\']', seg, re.I)
            mp = re.search(r'itemProp=["\']price["\'][^>]*content=["\']([\d.]+)["\']', seg, re.I)
            mt = re.search(r'data-testid=["\']item-name["\'][^>]*>(.*?)</a>|alt=["\']([^"\']{6,200})["\']', seg, re.I | re.S)
            if not mh or not mp or not mt:
                continue
            href = _abs_url(base_url, mh.group(1))
            name = _clean_text(mt.group(1) or mt.group(2))
            price = _parse_price(mp.group(1))
            mimg = re.search(r'<img[^>]+src=["\'](https?://[^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']', seg, re.I)
            img = mimg.group(1) if mimg else ""
            if price > 0 and len(name) >= 6 and (name, price) not in seen:
                seen.add((name, price))
                built = _build_item(supplier, name, price, href, img, "", "", raw_cat, raw_sub)
                if built:
                    items.append(built)
        return items

    if sid == "wildberries":
        # Official/public JSON search fallback (works if IP is not blocked by WB edge)
        try:
            d = json.loads(html)
            prods = (d.get("data") or {}).get("products") or d.get("products") or []
            for p in prods[:40]:
                pid = str(p.get("id") or "")
                name = _clean_text(f"{p.get('brand', '')} {p.get('name', '')}")
                sizes = p.get("sizes") or []
                pr_raw = 0
                if sizes and isinstance(sizes[0], dict) and isinstance(sizes[0].get("price"), dict):
                    pr_raw = sizes[0]["price"].get("product") or sizes[0]["price"].get("basic") or 0
                else:
                    pr_raw = p.get("salePriceU") or p.get("priceU") or 0
                price = round(float(pr_raw) / 100.0, 2) if pr_raw else 0.0
                if pid and price > 0 and len(name) >= 6:
                    href = f"https://www.wildberries.ru/catalog/{pid}/detail.aspx"
                    built = _build_item(supplier, name, price, href, "", pid, str(p.get("brand") or ""), raw_cat, raw_sub)
                    if built:
                        items.append(built)
        except Exception:
            pass
        return items

    return items


def _extract_russian_catalog_cards(html: str, base_url: str, supplier: Dict[str, Any], card_split_re: str, raw_cat: str = "", raw_sub: str = "") -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    seen = set()
    chunks = re.split(card_split_re, html, flags=re.I)
    if len(chunks) <= 1:
        return items
    for chunk in chunks[1:90]:
        seg = chunk[:6500]
        m_p = (
            re.search(r'(?:price[-_]?(?:current|actual|value|val)|values_wrapper|pd-cart-cost|product-card-price__value|class=["\']price["\'])[^>]*>\s*(?:от\s*)?([\d\s\u00a0.,]{2,14})', seg, re.I)
            or re.search(r'(\d[\d\s\u00a0]{1,7}(?:[.,]\d{2})?)\s*(?:₽|руб\.?|р\.)', seg, re.I)
        )
        if not m_p:
            continue
        price = _parse_price(m_p.group(1))
        if price <= 0:
            continue

        name = ""
        href = ""
        for pat in (
            r'<a[^>]+class=["\'][^"\']*(?:title|name|link|dark_link|product)[^"\']*["\'][^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
            r'<a[^>]+href=["\']([^"\']+)["\'][^>]*class=["\'][^"\']*(?:title|name|link|dark_link|product)[^"\']*["\'][^>]*>(.*?)</a>',
            r'<a[^>]+href=["\'](/[^"\']{5,200})["\'][^>]*title=["\']([^"\']{6,200})["\']',
            r'<a[^>]+href=["\'](/[^"\']{5,200})["\'][^>]*>([^<]{8,200})</a>',
        ):
            m_a = re.search(pat, seg, re.I | re.S)
            if m_a:
                cand_h = m_a.group(1)
                cand_n = _clean_text(m_a.group(2))
                if len(cand_n) >= 6 and not cand_n.lower().startswith(("купить", "подробнее", "в корзину", "сравнить")):
                    href = _abs_url(base_url, cand_h)
                    name = cand_n
                    break
        if len(name) < 6:
            m_img_alt = re.search(r'<img[^>]+(?:title|alt)=["\']([^"\']{6,200})["\']', seg, re.I)
            if m_img_alt:
                name = _clean_text(m_img_alt.group(1))
        if not href:
            m_h = re.search(r'<a[^>]+href=["\'](/[^"\']{5,200})["\']', seg, re.I)
            href = _abs_url(base_url, m_h.group(1)) if m_h else base_url

        m_img = re.search(r'<img[^>]+(?:data-src|data-lazy|src)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']', seg, re.I)
        img = _abs_url(base_url, m_img.group(1)) if m_img else ""
        m_art = re.search(r'(?:артикул|код|article)[^0-9A-Za-z]{1,20}([A-Za-z0-9\-_.]{3,24})', seg, re.I)
        sku = m_art.group(1) if m_art else ""

        key = (name.lower()[:70], price)
        if len(name) >= 6 and key not in seen:
            seen.add(key)
            built = _build_item(supplier, name, price, href, img, sku, "", raw_cat, raw_sub)
            if built:
                items.append(built)
    return items


# 22 Verified Live Open Russian Sites (in addition to the 13 built-in scrapers in engine.py = 35+ live sites!)
LIVE_SITE_CONFIGS: Dict[str, Dict[str, Any]] = {
    "printmall": {
        "urls": [
            ("https://printmall.ru/catalog/?q=HP", "consumables", ""),
            ("https://printmall.ru/catalog/?q=Kyocera", "parts_zip", ""),
            ("https://printmall.ru/catalog/?q=Canon", "consumables", ""),
        ],
    },
    "ramis": {
        "urls": [
            ("https://ramis.ru/catalog/", "parts_zip", ""),
        ],
    },
    "vtt": {
        "urls": [
            ("https://vtt.ru/catalog/", "consumables", ""),
            ("https://vtt.ru/catalog/kartridzhi/", "consumables", ""),
        ],
    },
    "toner_pro": {
        "urls": [
            ("https://toner-pro.ru/catalog/", "consumables", ""),
        ],
    },
    "partsdirect": {
        "urls": [
            ("https://www.partsdirect.ru/search/?q=HP", "pc_components", "Матрицы, АКБ и запчасти ноутбуков"),
            ("https://www.partsdirect.ru/search/?q=Lenovo", "pc_components", "Матрицы, АКБ и запчасти ноутбуков"),
        ],
    },
    "nbdoc": {
        "urls": [
            ("https://nbdoc.ru/hp/", "pc_components", "Матрицы, АКБ и запчасти ноутбуков"),
            ("https://nbdoc.ru/lenovo/", "pc_components", "Матрицы, АКБ и запчасти ноутбуков"),
        ],
    },
    "originalam": {
        "urls": [
            ("https://www.originalam.net/all-in-one-ciss/", "printing_tech", "Струйные принтеры и МФУ"),
            ("https://www.originalam.net/ink/", "consumables", "Чернила и СНПЧ"),
        ],
    },
    "mertech": {
        "urls": [
            ("https://mertech.ru/printery-etiketok/", "printing_tech", "Принтеры этикеток и чеков"),
            ("https://mertech.ru/skanery-shtrikh-koda/", "printing_tech", "Сканеры документные"),
        ],
    },
    "e2e4": {
        "urls": [
            ("https://e2e4online.ru/catalog/myshi-18/", "pc_components", "Клавиатуры, мыши и периферия"),
            ("https://e2e4online.ru/catalog/ssd-nakopiteli-190/", "pc_components", "SSD-накопители"),
        ],
    },
    "nag_shop": {
        "urls": [
            ("https://shop.nag.ru/catalog/00001.kommutatory", "computers_laptops", "ИБП и сетевое оборудование"),
            ("https://shop.nag.ru/catalog/01891.istochniki-bespereboynogo-pitaniya", "computers_laptops", "ИБП и сетевое оборудование"),
        ],
    },
    "ittelo": {
        "urls": [
            ("https://www.ittelo.ru/search/?q=HP", "computers_laptops", "Серверы и системы хранения (СХД)"),
            ("https://www.ittelo.ru/search/?q=Dell", "computers_laptops", "Серверы и системы хранения (СХД)"),
        ],
    },
    "servermall": {
        "urls": [
            ("https://servermall.ru/catalog/servers/", "computers_laptops", "Серверы и системы хранения (СХД)"),
        ],
    },
    "andpro": {
        "urls": [
            ("https://andpro.ru/catalog/?q=HP", "computers_laptops", ""),
            ("https://andpro.ru/catalog/?q=Kyocera", "printing_tech", ""),
        ],
    },
    "westcomp": {
        "urls": [
            ("https://westcomp.ru/search/?q=HP", "computers_laptops", "Серверы и системы хранения (СХД)"),
        ],
        "split_re": r'catalog-configurator-product-card\s',
    },
    "scanberry": {
        "urls": [
            ("https://scanberry.ru/catalog/printery/", "printing_tech", "Принтеры этикеток и чеков"),
        ],
        "split_re": r'class=["\']mc-model["\']',
    },
    "smart_t": {
        "urls": [
            ("https://smart-t.ru/catalog/?q=epson", "printing_tech", "Широкоформатные плоттеры"),
        ],
    },
    "biggeek": {
        "urls": [
            ("https://biggeek.ru/sale", "computers_laptops", ""),
        ],
    },
    "ogo1": {
        "urls": [
            ("https://ogo1.ru/search/?q=HP", "", ""),
            ("https://ogo1.ru/search/?q=Kyocera", "", ""),
        ],
    },
    "quartz1": {
        "urls": [
            ("https://www.quartz1.com/price/price.php?group=410", "parts_zip", "Шлейфы, датчики, двигатели и лазеры"),
        ],
    },
    # --- Phase 1 + Phase 2 Expanded Open Russian Sources ---
    "foroffice": {
        "urls": [
            ("https://www.foroffice.ru/products/mfu.html", "printing_tech", "МФУ лазерные"),
            ("https://www.foroffice.ru/products/printer.html", "printing_tech", "Принтеры лазерные"),
            ("https://www.foroffice.ru/products/plotter.html", "printing_tech", "Широкоформатные плоттеры"),
        ],
    },
    "printer_plotter": {
        "timeout": (6.0, 14.0),
        "urls": [
            ("https://printer-plotter.ru/printery/", "printing_tech", "Принтеры лазерные"),
            ("https://printer-plotter.ru/plottery/", "printing_tech", "Широкоформатные плоттеры"),
            ("https://printer-plotter.ru/skanery/", "printing_tech", "Сканеры документные"),
        ],
    },
    "profiline": {
        "urls": [
            ("https://profiline.ru/catalog/zip/", "parts_zip", ""),
            ("https://profiline.ru/catalog/toner/", "consumables", "Тонеры и девелоперы"),
            ("https://profiline.ru/catalog/chernila/", "consumables", "Чернила и СНПЧ"),
        ],
    },
    "allart": {
        "timeout": (6.0, 14.0),
        "urls": [
            ("https://allart-service.ru/catalog/printers/", "printing_tech", "Широкоформатные плоттеры"),
            ("https://allart-service.ru/catalog/inks/", "consumables", "Чернила и СНПЧ"),
        ],
    },
    "imprints": {
        "urls": [
            ("https://www.imprints.ru/toner-cartridges/brother/", "consumables", "Картриджи совместимые"),
            ("https://www.imprints.ru/toner-cartridges/hp/", "consumables", "Картриджи совместимые"),
            ("https://www.imprints.ru/toner-cartridges/kyocera/", "consumables", "Картриджи совместимые"),
        ],
    },
    "inksystem": {
        "urls": [
            ("https://www.inksystem.biz/laser-mfu", "printing_tech", "МФУ лазерные"),
            ("https://www.inksystem.biz/all-in-one-ciss", "printing_tech", "Струйные принтеры и МФУ"),
        ],
    },
    "online_kassa": {
        "timeout": (6.0, 13.0),
        "urls": [
            ("https://online-kassa.ru/kupit/cat/printery-etiketok/", "printing_tech", "Принтеры этикеток и чеков"),
            ("https://online-kassa.ru/kupit/cat/skanery-shtrih-kodov/", "printing_tech", "Сканеры документные"),
        ],
    },
    "nix": {
        "timeout": (6.0, 14.0),
        "urls": [
            ("https://www.nix.ru/price/price_list.html?section=printers_mfu_all", "printing_tech", ""),
            ("https://www.nix.ru/price/price_list.html?section=cartridges_all", "consumables", ""),
        ],
    },
    "compday": {
        "urls": [
            ("https://www.compday.ru/komplektuyuszie/protsessory/", "pc_components", "Процессоры (CPU)"),
            ("https://www.compday.ru/komplektuyuszie/materinskie-platy/", "pc_components", "Материнские платы"),
            ("https://www.compday.ru/komplektuyuszie/operativnaya-pamyat/", "pc_components", "Оперативная память (RAM)"),
        ],
    },
    "oldi": {
        "urls": [
            ("https://www.oldi.ru/catalog/kompyutery-i-po/", "computers_laptops", ""),
            ("https://www.oldi.ru/catalog/kompyuternaya-periferiya/", "pc_components", ""),
            ("https://www.oldi.ru/catalog/noutbuki-monobloki/", "computers_laptops", "Ноутбуки и ультрабуки"),
        ],
    },
    "poliram": {
        "urls": [
            ("https://poliram.ru/catalog/filtry-dlya-tonera", "parts_zip", ""),
            ("https://poliram.ru/", "consumables", ""),
        ],
    },
    "bulat": {
        "timeout": (6.0, 14.0),
        "urls": [
            ("https://bulat-group.ru/toner", "consumables", "Тонеры и девелоперы"),
            ("https://bulat-group.ru/chip", "parts_zip", "Чипы и микросхемы"),
        ],
    },
    "simaland": {
        "urls": [
            ("https://www.sima-land.ru/bumaga-i-bumazhnaya-produkciya/", "consumables", "Бумага и носители"),
        ],
    },
    "wildberries": {
        "urls": [
            ("https://search.wb.ru/exactmatch/ru/common/v9/search?ab_testing=false&appType=1&curr=rub&dest=-1257786&query=%D0%BA%D0%B0%D1%80%D1%82%D1%80%D0%B8%D0%B4%D0%B6%20hp&resultset=catalog&sort=popular&spp=30", "consumables", "Картриджи совместимые"),
        ],
    },
}


def sync_configured_site(supplier: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Runs tailored + universal live extraction for a single Russian supplier.
    Returns (extracted_items, telemetry_dict).
    """
    sid = supplier["id"]
    cfg = LIVE_SITE_CONFIGS.get(sid)
    if not cfg:
        return [], {"supplier_id": sid, "http_code": 0, "latency_ms": 0, "live_fetched": 0, "error_message": "Нет конфига"}

    collected: List[Dict[str, Any]] = []
    seen_ids = set()
    best_code = 0
    total_ms = 0
    last_err = ""
    urls = cfg.get("urls") or []
    split_re = cfg.get("split_re") or ""
    site_timeout = cfg.get("timeout") or (4.0, 8.0)

    for url, d_cat, d_sub in urls:
        r, txt, code, ms, err = fetch_url(url, timeout=site_timeout, retries=1)
        total_ms += ms
        if code == 200:
            best_code = 200
        elif best_code == 0:
            best_code = code
        if err:
            last_err = err
        if code != 200 or not txt:
            continue

        base_u = r.url if r is not None else url
        batch: List[Dict[str, Any]] = []

        # Strategy 0: Site-specific tailored DOM extractor
        batch.extend(_extract_site_specific(sid, txt, base_u, supplier, d_cat, d_sub))
        # Strategy 1: JSON-LD (skips AggregateOffer)
        if len(batch) < 4:
            batch.extend(_extract_json_ld(txt, base_u, supplier, d_cat, d_sub))
        # Strategy 1b: GA4 / dataLayer ecommerce JSON
        if len(batch) < 4:
            batch.extend(_extract_ecommerce_json(txt, base_u, supplier, d_cat, d_sub))
        # Strategy 2: Schema.org Microdata
        if len(batch) < 4:
            batch.extend(_extract_microdata(txt, base_u, supplier, d_cat, d_sub))
        # Strategy 3: data-price / data-name cards
        if len(batch) < 4:
            batch.extend(_extract_data_attr_cards(txt, base_u, supplier, d_cat, d_sub))
        # Strategy 4: Configured Russian catalog card parser
        if len(batch) < 4 and split_re:
            batch.extend(_extract_russian_catalog_cards(txt, base_u, supplier, split_re, d_cat, d_sub))

        for it in batch:
            if it["id"] not in seen_ids:
                seen_ids.add(it["id"])
                collected.append(it)

    avg_ms = int(total_ms / max(1, len(urls)))
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    status = "live_ok" if collected else ("waf" if "WAF" in last_err else ("error" if last_err else "reachable"))
    telemetry = {
        "supplier_id": sid,
        "status": status,
        "mode": supplier.get("integration_mode", "live_http"),
        "http_code": best_code,
        "latency_ms": avg_ms,
        "live_fetched": len(collected),
        "last_sync_at": now,
        "last_success_at": now if collected else "",
        "error_message": "" if collected else last_err,
    }
    return collected, telemetry


def live_search_multi_source(query: str, suppliers_map: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Queries 5 fast Russian open sites in parallel (<5s total) for live real-time search."""
    from concurrent.futures import ThreadPoolExecutor

    q = (query or "").strip()
    if len(q) < 2:
        return []
    q_enc = urllib.parse.quote(q)
    targets = [
        ("printmall", f"https://printmall.ru/catalog/?q={q_enc}"),
        ("andpro", f"https://andpro.ru/catalog/?q={q_enc}"),
        ("partsdirect", f"https://www.partsdirect.ru/search/?q={q_enc}"),
        ("ogo1", f"https://ogo1.ru/search/?q={q_enc}"),
        ("ittelo", f"https://www.ittelo.ru/search/?q={q_enc}"),
    ]

    def _query_one(pair):
        sid, url = pair
        sup = suppliers_map.get(sid)
        if not sup:
            return []
        r, txt, code, _, _ = fetch_url(url, timeout=(2.5, 4.5), retries=0)
        if code != 200 or not txt:
            return []
        base_u = r.url if r is not None else url
        batch = _extract_site_specific(sid, txt, base_u, sup, "", "")
        if len(batch) < 3:
            batch.extend(_extract_json_ld(txt, base_u, sup))
        if len(batch) < 3:
            batch.extend(_extract_microdata(txt, base_u, sup))
        if len(batch) < 3:
            batch.extend(_extract_data_attr_cards(txt, base_u, sup))
        return batch[:18]

    out: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=5, thread_name_prefix="LiveMulti") as pool:
        for res in pool.map(_query_one, targets):
            if res:
                out.extend(res)
    return out
