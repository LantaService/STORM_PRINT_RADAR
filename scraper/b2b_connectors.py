# -*- coding: utf-8 -*-
"""
Official B2B Supplier Account & API Connectors for STORM PRINT RADAR.
Supports authenticated sync for major Russian IT & printing distributors:
  - Merlion B2B API (SOAP/XML login + password)
  - OCS Connector REST API (X-API-Key)
  - Treolan B2B API (SOAP login + password)
  - Marvel B2B API (XML/JSON login + password)
  - NetLab B2B API (JWT login + password)
  - ETM iPRO REST API (login + password -> session-id)
  - Samson-Opt API (api_key)
  - Ozon Seller / Business API (Client-Id + Api-Key)
  - Wildberries Official API (Bearer API token)
  - Yandex Market Partner API (Bearer API key + Business/Campaign ID)
  - Universal Authenticated Feed URL (YML / XML / CSV / JSON with Basic/Bearer Auth)
"""

import json
import re
import urllib.parse
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as xml_escape
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

import requests

from core.config import VERIFY_SSL
from core.ratelimit import safe_fetch_with_redirects
from scraper.feed_connector import parse_feed_payload
from scraper.http_client import SHARED_SESSION, decode_response_text


SUPPLIER_AUTH_PROFILES: Dict[str, Dict[str, Any]] = {
    "merlion": {
        "auth_type": "login_password",
        "title": "Merlion B2B API",
        "portal_url": "https://b2b.merlion.com",
        "fields": ["login", "password", "feed_url"],
        "hint": "Укажите логин и пароль API Merlion (например TC0012345|API) из личного кабинета b2b.merlion.com либо ссылку на персональный XML/CSV-прайс.",
    },
    "ocs": {
        "auth_type": "api_key",
        "title": "OCS Connector API (X-API-Key)",
        "portal_url": "https://b2b.ocs.ru",
        "fields": ["api_key", "feed_url"],
        "hint": "Вставьте X-API-Key из партнерского портала OCS (connector.b2b.ocs.ru) либо ссылку на выгрузку прайса.",
    },
    "treolan": {
        "auth_type": "login_password",
        "title": "Treolan B2B API",
        "portal_url": "https://b2b.treolan.ru",
        "fields": ["login", "password", "feed_url"],
        "hint": "Введите логин и пароль для api.treolan.ru из кабинета партнера Треолан либо ссылку на XML-прайс.",
    },
    "marvel": {
        "auth_type": "login_password",
        "title": "Marvel B2B API",
        "portal_url": "https://b2b.marvel.ru",
        "fields": ["login", "password", "feed_url"],
        "hint": "Введите логин и пароль партнерского API Марвел (b2b.marvel.ru/Api) либо ссылку на прайс.",
    },
    "netlab": {
        "auth_type": "login_password",
        "title": "NetLab B2B API",
        "portal_url": "https://www.netlab.ru",
        "fields": ["login", "password", "feed_url"],
        "hint": "Введите логин и пароль сервисного API Сетевой Лаборатории (services.netlab.ru).",
    },
    "etm": {
        "auth_type": "login_password",
        "title": "ЭТМ iPRO REST API",
        "portal_url": "https://ipro.etm.ru",
        "fields": ["login", "password", "feed_url"],
        "hint": "Введите логин и пароль от ЭТМ iPRO (ipro.etm.ru) - система автоматически получит session-id и загрузит прайс.",
    },
    "samsonopt": {
        "auth_type": "api_key",
        "title": "Самсон-Опт API",
        "portal_url": "https://www.samsonopt.ru",
        "fields": ["api_key", "feed_url"],
        "hint": "Укажите api_key из личного кабинета Самсон-Опт (api.samsonopt.ru) либо персональную ссылку YML/CSV.",
    },
    "ozon_retail": {
        "auth_type": "client_id_api_key",
        "title": "Ozon Seller / Partner API",
        "portal_url": "https://seller.ozon.ru/app/settings/api-keys",
        "fields": ["client_id", "api_key", "feed_url"],
        "hint": "Укажите Client-Id и Api-Key из кабинета Ozon либо ссылку на YML/CSV-фид.",
    },
    "ozon_business": {
        "auth_type": "client_id_api_key",
        "title": "Ozon для бизнеса API",
        "portal_url": "https://www.ozon.ru/business/",
        "fields": ["client_id", "api_key", "feed_url"],
        "hint": "Укажите Client-Id и Api-Key для Ozon Business либо загрузите прайс-фид.",
    },
    "wildberries": {
        "auth_type": "api_key",
        "title": "Wildberries Official API",
        "portal_url": "https://seller.wildberries.ru/supplier-settings/access-to-api",
        "fields": ["api_key", "feed_url"],
        "hint": "Вставьте API-токен Wildberries (категория «Цены и скидки») либо ссылку на прайс.",
    },
    "yandex_market_retail": {
        "auth_type": "client_id_api_key",
        "title": "Яндекс Маркет Partner API",
        "portal_url": "https://partner.market.yandex.ru",
        "fields": ["client_id", "api_key", "feed_url"],
        "hint": "Укажите Business ID (в поле Client-Id) и Api-Key / OAuth-токен из кабинета Яндекс Маркета.",
    },
    "yandex_market_business": {
        "auth_type": "client_id_api_key",
        "title": "Яндекс Маркет для бизнеса API",
        "portal_url": "https://business.market.yandex.ru",
        "fields": ["client_id", "api_key", "feed_url"],
        "hint": "Укажите Business ID (Client-Id) и Api-Key Яндекс Маркета для бизнеса.",
    },
    "dihouse": {
        "auth_type": "login_password",
        "title": "diHouse B2B Портал",
        "portal_url": "https://di-house.ru",
        "fields": ["login", "password", "feed_url"],
        "hint": "Укажите логин/пароль и персональную ссылку XML/YML-прайса из кабинета diHouse.",
    },
    "elko": {
        "auth_type": "api_key",
        "title": "ELKO eCom / API",
        "portal_url": "https://www.elko.ru",
        "fields": ["api_key", "login", "password", "feed_url"],
        "hint": "Укажите API-токен или логин/пароль + ссылку на прайс из партнерского портала ELKO.",
    },
    "3logic": {
        "auth_type": "login_password",
        "title": "3Logic Group B2B",
        "portal_url": "https://3logic.ru",
        "fields": ["login", "password", "feed_url"],
        "hint": "Укажите логин/пароль B2B-портала 3Logic и персональную ссылку XML/CSV-прайса.",
    },
    "resource_media": {
        "auth_type": "login_password",
        "title": "Ресурс-Медиа B2B",
        "portal_url": "https://resurs-media.ru",
        "fields": ["login", "password", "feed_url"],
        "hint": "Укажите логин/пароль партнера и ссылку на персональный прайс-лист из ЛК Ресурс-Медиа.",
    },
    "relefopt": {
        "auth_type": "login_password",
        "title": "Рельеф-Центр Опт",
        "portal_url": "https://relefopt.ru",
        "fields": ["login", "password", "feed_url"],
        "hint": "Укажите логин/пароль и ссылку на XML/CSV-выгрузку из оптового кабинета Рельеф-Центр.",
    },
    "dns": {
        "auth_type": "login_password",
        "title": "DNS Бизнес B2B",
        "portal_url": "https://b2b.dns-shop.ru",
        "fields": ["login", "password", "api_key", "feed_url"],
        "hint": "Укажите токен/ссылку прайс-выгрузки DNS Бизнес или загрузите файл прайса.",
    },
    "citilink": {
        "auth_type": "login_password",
        "title": "Ситилинк Бизнес B2B",
        "portal_url": "https://www.citilink.ru/b2b/",
        "fields": ["login", "password", "api_key", "feed_url"],
        "hint": "Укажите данные B2B API Ситилинк или персональную ссылку YML/CSV-прайса.",
    },
    "rapid": {
        "auth_type": "login_password",
        "title": "Компания Рапид (Rapid1.ru) B2B",
        "portal_url": "https://rapid1.ru/auth/",
        "fields": ["login", "password", "feed_url"],
        "hint": "Цены Rapid1 скрыты до входа партнера. Введите логин/пароль ЛК или ссылку на партнерский прайс.",
    },
    "rm_company": {
        "auth_type": "login_password",
        "title": "Компания РМ (RM-Company.ru) B2B",
        "portal_url": "https://www.rm-company.ru",
        "fields": ["login", "password", "feed_url"],
        "hint": "Введите логин/пароль дилерского кабинета РМ или персональную ссылку YML/CSV-прайса.",
    },
    "cet": {
        "auth_type": "login_password",
        "title": "CET Russia Партнерский портал",
        "portal_url": "https://cetgroupco.ru",
        "fields": ["login", "password", "feed_url"],
        "hint": "Введите логин/пароль партнера CET или ссылку на дилерский прайс-лист.",
    },
    "electronshik": {
        "auth_type": "api_key",
        "title": "ДКО Электронщик API",
        "portal_url": "https://www.electronshik.ru",
        "fields": ["api_key", "login", "password", "feed_url"],
        "hint": "Укажите API-токен из личного кабинета ДКО Электронщик или ссылку на прайс.",
    },
}


def get_auth_profile(supplier_id: str, supplier: Dict[str, Any] = None) -> Dict[str, Any]:
    if supplier_id in SUPPLIER_AUTH_PROFILES:
        return dict(SUPPLIER_AUTH_PROFILES[supplier_id])
    name = (supplier or {}).get("name") or supplier_id
    site = (supplier or {}).get("website") or ""
    return {
        "auth_type": "login_password",
        "title": f"Аккаунт / Прайс-фид {name}",
        "portal_url": site,
        "fields": ["login", "password", "api_key", "feed_url"],
        "hint": "Укажите персональную ссылку на прайс (YML, XML, CSV, JSON) и при необходимости логин/пароль или API-ключ для авторизации.",
    }


def _fetch_authenticated_feed(supplier: Dict[str, Any], creds: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], str]:
    url = (creds.get("feed_url") or "").strip()
    if not url:
        return [], ""

    login = (creds.get("login") or "").strip()
    password = (creds.get("password") or "").strip()
    api_key = (creds.get("api_key") or "").strip()
    client_id = (creds.get("client_id") or "").strip()

    headers = {"User-Agent": "STORM-PRINT-RADAR-B2B/2.4.0", "Accept": "application/json, application/xml, text/xml, text/csv, */*"}
    if api_key:
        headers["Authorization"] = api_key if api_key.lower().startswith(("bearer ", "basic ", "oauth ")) else f"Bearer {api_key}"
        headers["Api-Key"] = api_key
        headers["X-API-Key"] = api_key
    if client_id:
        headers["Client-Id"] = client_id
    auth = (login, password) if (login and password and not api_key) else None

    try:
        r = safe_fetch_with_redirects(
            SHARED_SESSION,
            "GET",
            url,
            headers=headers,
            auth=auth,
            timeout=(6.0, 20.0),
            verify=VERIFY_SSL,
        )
    except ValueError as exc:
        return [], str(exc)
    if r.status_code in (401, 403):
        return [], f"Ошибка авторизации (HTTP {r.status_code}) - проверьте логин, пароль или API-ключ"
    r.raise_for_status()
    txt = decode_response_text(r)
    fname = urllib.parse.urlsplit(r.url or url).path.split("/")[-1] or "feed.xml"
    items = parse_feed_payload(txt, supplier, fname)
    if not items:
        return [], "Файл получен, но не найдено ни одной позиции с ценой > 0"
    return items, ""


def _sync_ocs(supplier: Dict[str, Any], creds: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], str]:
    api_key = (creds.get("api_key") or "").strip()
    if not api_key:
        return [], "Для OCS требуется X-API-Key из партнерского портала b2b.ocs.ru"
    headers = {"X-API-Key": api_key, "Accept": "application/json"}
    r = SHARED_SESSION.get(
        "https://connector.b2b.ocs.ru/api/v2/catalog/categories",
        headers=headers, timeout=(6.0, 14.0), verify=VERIFY_SSL,
    )
    if r.status_code in (401, 403):
        return [], f"OCS отклонил X-API-Key (HTTP {r.status_code})"
    r.raise_for_status()
    cats = r.json() if r.text.strip().startswith(("[", "{")) else []
    cat_codes = []
    def _walk_cats(nodes):
        if isinstance(nodes, dict):
            nodes = nodes.get("result") or nodes.get("categories") or []
        for n in (nodes or []):
            if not isinstance(n, dict):
                continue
            nm = str(n.get("name") or "").lower()
            if any(k in nm for k in ("принт", "мфу", "расход", "картридж", "оргтех", "ноутб", "сервер")):
                if n.get("category"):
                    cat_codes.append(str(n["category"]))
            if n.get("children"):
                _walk_cats(n["children"])
    _walk_cats(cats)
    target_cats = ",".join(cat_codes[:6]) if cat_codes else "01"
    r2 = SHARED_SESSION.get(
        f"https://connector.b2b.ocs.ru/api/v2/catalog/categories/{urllib.parse.quote(target_cats)}/products?shipmentcity=Москва&includemissing=false",
        headers=headers, timeout=(6.0, 18.0), verify=VERIFY_SSL,
    )
    if r2.status_code != 200:
        return [], f"OCS каталог вернул HTTP {r2.status_code}"
    payload = r2.json()
    prods = payload.get("result") or payload.get("products") or []
    rows = []
    for p in prods[:250]:
        prod = p.get("product") or p
        price_obj = p.get("price") or {}
        ord_p = price_obj.get("order") or price_obj.get("endUser") or {}
        p_val = ord_p.get("value") if isinstance(ord_p, dict) else (price_obj.get("value") or 0)
        if not p_val:
            continue
        loc = p.get("locations") or []
        qty = sum(int((x.get("quantity") or {}).get("value") or 0) for x in loc if isinstance(x, dict))
        sku = str(prod.get("partNumber") or prod.get("itemId") or "")
        rows.append({
            "id": str(prod.get("itemId") or sku),
            "title": prod.get("itemName") or prod.get("productName") or f"OCS {sku}",
            "oem_part": sku,
            "sku": sku,
            "brand": prod.get("producer") or "",
            "price_rub": float(p_val),
            "stock_qty": max(qty, 1),
            "product_url": f"https://b2b.ocs.ru/product/{prod.get('itemId') or sku}",
        })
    return parse_feed_payload(json.dumps(rows, ensure_ascii=False), supplier, "ocs.json"), ""


def _sync_samsonopt(supplier: Dict[str, Any], creds: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], str]:
    api_key = (creds.get("api_key") or "").strip()
    if not api_key:
        return [], "Для Самсон-Опт требуется api_key"
    r = SHARED_SESSION.get(
        f"https://api.samsonopt.ru/v1/sku/?api_key={urllib.parse.quote(api_key)}&pagination_count=150",
        headers={"Accept": "application/json"}, timeout=(6.0, 16.0), verify=VERIFY_SSL,
    )
    if r.status_code in (401, 403):
        return [], f"Самсон-Опт отклонил api_key (HTTP {r.status_code})"
    r.raise_for_status()
    d = r.json()
    raw_items = d.get("data") or []
    rows = []
    for it in raw_items:
        p_list = it.get("price_list") or []
        price = 0.0
        for pl in p_list:
            if isinstance(pl, dict) and pl.get("value"):
                price = float(pl["value"])
                break
        if price <= 0:
            continue
        st_list = it.get("stock_list") or []
        qty = sum(int(st.get("value") or 0) for st in st_list if isinstance(st, dict))
        sku = str(it.get("sku") or it.get("vendor_code") or "")
        rows.append({
            "id": sku,
            "title": it.get("name") or f"Самсон {sku}",
            "oem_part": str(it.get("vendor_code") or sku),
            "sku": sku,
            "brand": it.get("brand") or "",
            "price_rub": price,
            "stock_qty": max(qty, 1),
            "image_url": (it.get("photo_list") or [""])[0] if isinstance(it.get("photo_list"), list) else "",
            "product_url": f"https://www.samsonopt.ru/zakaz/index.php?SEARCH={urllib.parse.quote(sku)}",
        })
    return parse_feed_payload(json.dumps(rows, ensure_ascii=False), supplier, "samson.json"), ""


def _sync_etm(supplier: Dict[str, Any], creds: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], str]:
    login = (creds.get("login") or "").strip()
    password = (creds.get("password") or "").strip()
    if not login or not password:
        return [], "Для ЭТМ iPRO требуются логин и пароль"
    r = SHARED_SESSION.post(
        "https://ipro.etm.ru/api/v1/user/login",
        params={"log": login, "pwd": password},
        headers={"Accept": "application/json"},
        timeout=(6.0, 14.0),
        verify=VERIFY_SSL,
    )
    if r.status_code in (401, 403):
        return [], f"ЭТМ iPRO отклонил логин/пароль (HTTP {r.status_code})"
    r.raise_for_status()
    d = r.json()
    sid_tok = (d.get("data") or {}).get("session") or d.get("session") or ""
    if not sid_tok:
        return [], "ЭТМ iPRO не выдал session-id - проверьте логин и пароль"
    r2 = SHARED_SESSION.get(
        "https://ipro.etm.ru/api/v1/goods/search",
        params={"session-id": sid_tok, "search": "картридж", "rows": 80},
        headers={"Accept": "application/json"},
        timeout=(6.0, 15.0),
        verify=VERIFY_SSL,
    )
    if r2.status_code != 200:
        return [], f"ЭТМ iPRO поиск вернул HTTP {r2.status_code}"
    goods = (r2.json().get("data") or {}).get("rows") or []
    rows = []
    for g in goods:
        price = float(g.get("price") or g.get("price98") or 0)
        if price <= 0:
            continue
        code = str(g.get("id") or g.get("art") or "")
        rows.append({
            "id": code,
            "title": g.get("name") or f"ЭТМ {code}",
            "oem_part": str(g.get("art") or code),
            "sku": code,
            "brand": g.get("mnf") or "",
            "price_rub": price,
            "stock_qty": int(g.get("rem") or 1),
            "product_url": f"https://www.etm.ru/cat/nn/{code}",
        })
    return parse_feed_payload(json.dumps(rows, ensure_ascii=False), supplier, "etm.json"), ""


def _sync_merlion(supplier: Dict[str, Any], creds: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], str]:
    login = (creds.get("login") or "").strip()
    password = (creds.get("password") or "").strip()
    if not login or not password:
        return [], "Для Merlion API требуются логин и пароль"
    soap_body = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:ns="https://api.merlion.com/dl/mlservice3">'
        '<soapenv:Body><ns:getItems><cat_id>ML01</cat_id><page>0</page><rows_on_page>100</rows_on_page></ns:getItems></soapenv:Body>'
        '</soapenv:Envelope>'
    )
    r = SHARED_SESSION.post(
        "https://api.merlion.com/dl/mlservice3",
        data=soap_body.encode("utf-8"),
        auth=(login, password),
        headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": "getItems"},
        timeout=(6.0, 18.0),
        verify=VERIFY_SSL,
    )
    if r.status_code in (401, 403):
        return [], f"Merlion API отклонил логин/пароль (HTTP {r.status_code})"
    if r.status_code != 200:
        return [], f"Merlion API вернул HTTP {r.status_code} (убедитесь, что логин в формате КодКлиента|API)"
    items = parse_feed_payload(decode_response_text(r), supplier, "merlion.xml")
    if not items:
        return [], "Авторизация Merlion прошла, но не получено позиций с ценой (укажите также ссылку XML/CSV или проверьте права API)"
    return items, ""


def _sync_marvel(supplier: Dict[str, Any], creds: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], str]:
    login = (creds.get("login") or "").strip()
    password = (creds.get("password") or "").strip()
    if not login or not password:
        return [], "Для Marvel B2B API требуются логин и пароль"
    r = SHARED_SESSION.get(
        "https://b2b.marvel.ru/Api/GetFullStock",
        params={"user": login, "password": password, "secretKey": creds.get("api_key") or "", "responseFormat": "1"},
        timeout=(6.0, 20.0),
        verify=VERIFY_SSL,
    )
    if r.status_code in (401, 403):
        return [], f"Marvel B2B API отклонил учетные данные (HTTP {r.status_code})"
    r.raise_for_status()
    txt = decode_response_text(r)
    if "Invalid" in txt[:300] or "Ошибка авторизации" in txt[:400]:
        return [], "Marvel B2B API: неверный логин или пароль"
    items = parse_feed_payload(txt, supplier, "marvel.json")
    return items, ("" if items else "Marvel API не вернул позиций с ценой")


def _sync_treolan(supplier: Dict[str, Any], creds: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], str]:
    login = (creds.get("login") or "").strip()
    password = (creds.get("password") or "").strip()
    if not login or not password:
        return [], "Для Treolan B2B API требуются логин и пароль"
    soap_body = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" xmlns:tre="http://api.treolan.ru/">'
        f'<soap:Body><tre:GenCatalog><login>{xml_escape(login)}</login><password>{xml_escape(password)}</password><category></category><vendorid>0</vendorid><keywords></keywords><criterion>1</criterion><inArticul>0</inArticul><inName>1</inName><inMark>0</inMark><showNc>0</showNc><freeNom>0</freeNom></tre:GenCatalog></soap:Body>'
        '</soap:Envelope>'
    )
    r = SHARED_SESSION.post(
        "https://api.treolan.ru/ws/service.asmx",
        data=soap_body.encode("utf-8"),
        headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": '"http://api.treolan.ru/GenCatalog"'},
        timeout=(6.0, 20.0),
        verify=VERIFY_SSL,
    )
    if r.status_code in (401, 403):
        return [], f"Treolan API отклонил логин/пароль (HTTP {r.status_code})"
    r.raise_for_status()
    items = parse_feed_payload(decode_response_text(r), supplier, "treolan.xml")
    return items, ("" if items else "Treolan API: не удалось получить каталог (проверьте логин/пароль)")


def _sync_netlab(supplier: Dict[str, Any], creds: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], str]:
    login = (creds.get("login") or "").strip()
    password = (creds.get("password") or "").strip()
    if not login or not password:
        return [], "Для NetLab B2B API требуются логин и пароль"
    r = SHARED_SESSION.get(
        "https://services.netlab.ru/rest/authentication/token.json",
        params={"username": login, "password": password},
        timeout=(6.0, 14.0),
        verify=VERIFY_SSL,
    )
    if r.status_code in (401, 403):
        return [], f"NetLab API отклонил логин/пароль (HTTP {r.status_code})"
    r.raise_for_status()
    tok = (r.json().get("tokenResponse") or {}).get("data", {}).get("token") or ""
    if not tok:
        return [], "NetLab API не выдал токен - проверьте логин и пароль"
    r2 = SHARED_SESSION.get(
        "https://services.netlab.ru/rest/catalogsZip/list.json",
        headers={"Authorization": f"Bearer {tok}"},
        timeout=(6.0, 16.0),
        verify=VERIFY_SSL,
    )
    r2.raise_for_status()
    items = parse_feed_payload(decode_response_text(r2), supplier, "netlab.json")
    return items, ("" if items else "NetLab авторизован, но не найдены позиции с ценой")


def _sync_ozon(supplier: Dict[str, Any], creds: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], str]:
    client_id = (creds.get("client_id") or "").strip()
    api_key = (creds.get("api_key") or "").strip()
    if not client_id or not api_key:
        return [], "Для Ozon API требуются Client-Id и Api-Key"
    r = SHARED_SESSION.post(
        "https://api-seller.ozon.ru/v4/product/info/prices",
        headers={"Client-Id": client_id, "Api-Key": api_key, "Content-Type": "application/json"},
        json={"filter": {"visibility": "ALL"}, "last_id": "", "limit": 200},
        timeout=(6.0, 16.0),
        verify=VERIFY_SSL,
    )
    if r.status_code in (401, 403):
        return [], f"Ozon API отклонил Client-Id / Api-Key (HTTP {r.status_code})"
    r.raise_for_status()
    d = r.json()
    oz_items = (d.get("result") or {}).get("items") or d.get("items") or []
    rows = []
    for it in oz_items:
        pr_obj = it.get("price") or {}
        p_val = pr_obj.get("price") or pr_obj.get("marketing_seller_price") or 0
        if not p_val:
            continue
        pid = it.get("product_id") or it.get("offer_id") or ""
        oid = str(it.get("offer_id") or pid)
        rows.append({
            "id": str(pid or oid),
            "title": it.get("name") or f"Позиция Ozon {oid}",
            "oem_part": oid,
            "sku": f"OZON-{pid or oid}",
            "price_rub": float(p_val),
            "stock_qty": 1,
            "product_url": f"https://www.ozon.ru/search/?text={urllib.parse.quote(oid)}",
        })
    return parse_feed_payload(json.dumps(rows, ensure_ascii=False), supplier, "ozon.json"), ""


def _sync_wildberries(supplier: Dict[str, Any], creds: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], str]:
    api_key = (creds.get("api_key") or "").strip()
    if not api_key:
        return [], "Для Wildberries API требуется API-токен"
    r = SHARED_SESSION.get(
        "https://discounts-prices-api.wildberries.ru/api/v2/list/goods/filter?limit=250",
        headers={"Authorization": api_key, "Accept": "application/json"},
        timeout=(6.0, 16.0),
        verify=VERIFY_SSL,
    )
    if r.status_code in (401, 403):
        return [], f"Wildberries API отклонил токен (HTTP {r.status_code})"
    r.raise_for_status()
    goods = (r.json().get("data") or {}).get("listGoods") or []
    rows = []
    for g in goods:
        nm_id = str(g.get("nmID") or "")
        sizes = g.get("sizes") or []
        p_val = float(sizes[0].get("discountedPrice") or sizes[0].get("price") or 0) if sizes else 0.0
        if not nm_id or p_val <= 0:
            continue
        vendor = str(g.get("vendorCode") or nm_id)
        rows.append({
            "id": nm_id,
            "title": f"Wildberries {vendor} ({nm_id})",
            "oem_part": vendor,
            "sku": nm_id,
            "price_rub": p_val,
            "stock_qty": 1,
            "product_url": f"https://www.wildberries.ru/catalog/{nm_id}/detail.aspx",
        })
    return parse_feed_payload(json.dumps(rows, ensure_ascii=False), supplier, "wb.json"), ""


def _sync_yandex_market(supplier: Dict[str, Any], creds: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], str]:
    biz_id = (creds.get("client_id") or "").strip()
    api_key = (creds.get("api_key") or "").strip()
    if not biz_id or not api_key:
        return [], "Для Яндекс Маркет API требуются Business ID (Client-Id) и Api-Key"
    r = SHARED_SESSION.post(
        f"https://api.partner.market.yandex.ru/businesses/{urllib.parse.quote(biz_id)}/offer-mappings",
        headers={"Api-Key": api_key, "Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"limit": 150},
        timeout=(6.0, 16.0),
        verify=VERIFY_SSL,
    )
    if r.status_code in (401, 403):
        return [], f"Яндекс Маркет API отклонил ключ (HTTP {r.status_code})"
    r.raise_for_status()
    mappings = (r.json().get("result") or {}).get("offerMappings") or []
    rows = []
    for m in mappings:
        off = m.get("offer") or {}
        bp = off.get("basicPrice") or {}
        p_val = float(bp.get("value") or 0)
        if p_val <= 0:
            continue
        oid = str(off.get("offerId") or "")
        rows.append({
            "id": oid,
            "title": off.get("name") or f"Яндекс Маркет {oid}",
            "oem_part": oid,
            "sku": oid,
            "brand": off.get("vendor") or "",
            "price_rub": p_val,
            "stock_qty": 1,
            "image_url": (off.get("pictures") or [""])[0] if isinstance(off.get("pictures"), list) else "",
            "product_url": f"https://market.yandex.ru/search?text={urllib.parse.quote(off.get('name') or oid)}",
        })
    return parse_feed_payload(json.dumps(rows, ensure_ascii=False), supplier, "ym.json"), ""


CONNECTOR_DISPATCH = {
    "ocs": _sync_ocs,
    "samsonopt": _sync_samsonopt,
    "etm": _sync_etm,
    "merlion": _sync_merlion,
    "marvel": _sync_marvel,
    "treolan": _sync_treolan,
    "netlab": _sync_netlab,
    "ozon_retail": _sync_ozon,
    "ozon_business": _sync_ozon,
    "wildberries": _sync_wildberries,
    "yandex_market_retail": _sync_yandex_market,
    "yandex_market_business": _sync_yandex_market,
}


def sync_authenticated_supplier(supplier: Dict[str, Any], creds: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Run authenticated B2B API or protected feed sync for a supplier using decrypted local credentials."""
    sid = supplier["id"]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    items: List[Dict[str, Any]] = []
    err_msg = ""

    try:
        # 1. If a protected feed URL was explicitly configured, fetch & parse it first
        if (creds.get("feed_url") or "").strip():
            items, err_msg = _fetch_authenticated_feed(supplier, creds)

        # 2. Otherwise (or if feed yielded nothing), run dedicated official B2B connector
        if not items and sid in CONNECTOR_DISPATCH:
            c_items, c_err = CONNECTOR_DISPATCH[sid](supplier, creds)
            if c_items:
                items = c_items
                err_msg = ""
            elif c_err:
                err_msg = c_err
        elif not items and not (creds.get("feed_url") or "").strip():
            err_msg = (
                "Учетные данные сохранены. Для этого портала укажите также персональную ссылку на "
                "YML/XML/CSV-прайс из личного кабинета либо загрузите файл прайс-листа."
            )
    except requests.exceptions.Timeout:
        err_msg = "Таймаут подключения к B2B API поставщика"
    except requests.exceptions.RequestException as exc:
        err_msg = f"Сетевая ошибка B2B API: {type(exc).__name__}"
    except Exception as exc:
        err_msg = f"Ошибка обработки ответа B2B API: {type(exc).__name__}"

    telemetry = {
        "supplier_id": sid,
        "status": "live_ok" if items else ("auth_error" if err_msg else "b2b_ready"),
        "mode": "b2b_account",
        "http_code": 200 if items else 0,
        "latency_ms": 0,
        "live_fetched": len(items),
        "last_sync_at": now,
        "last_success_at": now if items else "",
        "error_message": "" if items else err_msg,
    }
    return items, telemetry
