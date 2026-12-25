# -*- coding: utf-8 -*-
"""Comprehensive verification suite for STORM PRINT RADAR 2.4.0."""

import hashlib
import io
import json
import os
import pathlib
import socket
import sys
import tempfile
import unittest
from unittest import mock
import xml.etree.ElementTree as ET
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.auth import ProfileManager
from core.config import APP_VERSION
from core.storage import RadarStorage
from core.taxonomy import CATEGORIES, SUBCATEGORY_ALIASES, normalize_category_and_sub
from core.xlsx_export import build_bom_csv_bytes, build_bom_xlsx_bytes
from scraper.logistics import calculate_item_logistics, resolve_settlement
from scraper.suppliers_db import SUPPLIERS, SUPPLIERS_MAP


class TestStormPrintRadar(unittest.TestCase):
    def test_version_clean(self):
        self.assertEqual(APP_VERSION, "2.4.0")
        self.assertFalse(APP_VERSION.lower().startswith("v"))

    def test_suppliers_registry_expanded_and_clean(self):
        self.assertGreaterEqual(len(SUPPLIERS), 108)
        self.assertEqual(len(SUPPLIERS), len(SUPPLIERS_MAP))
        for dead_id in ("pleer_ru", "computermarket", "kcentr", "ziporg"):
            self.assertNotIn(dead_id, SUPPLIERS_MAP)
        ids = [s["id"] for s in SUPPLIERS]
        self.assertEqual(len(ids), len(set(ids)), "Duplicate supplier IDs found")
        self.assertNotIn("pleer_ru", ids)
        smap = {s["id"]: s for s in SUPPLIERS}
        self.assertEqual(smap["dihouse"]["website"], "https://di-house.ru")
        self.assertEqual(smap["citilink"]["website"], "https://www.citilink.ru/b2b/")
        for required_new in ("oldi", "servermall", "nag_shop", "mertech", "toner_pro", "ittelo", "andpro", "etm"):
            self.assertIn(required_new, smap)

    def test_canonical_taxonomy_no_english_or_duplicates(self):
        legacy_en_keys = [
            "office_paper", "plotter_paper", "thermal_labels", "fuser_assemblies",
            "pressure_rollers", "printheads", "formatter_boards", "power_supply_boards",
            "ffc_cables_gears", "cartridge_chips", "laser_mfu", "laser_printers",
            "oem_cartridges", "compat_cartridges", "drum_units", "toner_bottles",
        ]
        for key in legacy_en_keys:
            cat, lbl, sub = normalize_category_and_sub("", key, "")
            self.assertIn(cat, CATEGORIES)
            self.assertTrue(lbl)
            self.assertTrue(any(ord(c) >= 1040 for c in sub), f"English key leaked: {key} -> {sub}")

        # Duplicate synonyms must collapse to identical labels
        _, _, s1 = normalize_category_and_sub("parts_zip", "Термопленки", "")
        _, _, s2 = normalize_category_and_sub("parts_zip", "Термопленки и термоблоки", "")
        _, _, s3 = normalize_category_and_sub("parts_zip", "fuser_assemblies", "")
        self.assertEqual(s1, s2)
        self.assertEqual(s2, s3)

        _, _, c1 = normalize_category_and_sub("consumables", "Картриджи OEM", "", "oem")
        _, _, c2 = normalize_category_and_sub("consumables", "Картриджи оригинальные", "", "oem")
        self.assertEqual(c1, c2)

    def test_storage_and_profiles_lifecycle(self):
        with tempfile.TemporaryDirectory() as td:
            db_file = os.path.join(td, "test_radar.db")
            st = RadarStorage(db_path=db_file)
            smap = {s["id"]: s for s in SUPPLIERS}

            # Upsert item twice with price drop and verify price history
            item = {
                "id": "test-item-1",
                "title": "Картридж HP CF283A оригинальный",
                "category": "consumables",
                "category_label": "Расходные материалы",
                "subcategory": "Картриджи оригинальные",
                "brand": "HP",
                "oem_part": "CF283A",
                "sku": "HP-CF283A",
                "price_rub": 4500.0,
                "product_url": "https://example.ru/cf283a",
                "supplier": smap["zipzip"],
            }
            st.upsert_items([item], record_price_history=True)
            item2 = dict(item, price_rub=4100.0)
            st.upsert_items([item2], record_price_history=True)
            hist = st.get_price_history("test-item-1")
            self.assertEqual(len(hist), 2)
            self.assertEqual(hist[0]["price_rub"], 4500.0)
            self.assertEqual(hist[1]["price_rub"], 4100.0)

            # Auth + Favorites + Price Alert + Saved Spec + Preset
            pm = ProfileManager(st)
            ok, reg_data, tok = pm.register("buyer@storm.ru", "secret123", "Алексей", "ООО ШТОРМ", "7701234567", "Екатеринбург")
            self.assertTrue(ok)
            self.assertIsNotNone(tok)
            user = pm.get_user_by_token(tok)
            self.assertEqual(user["company_name"], "ООО ШТОРМ")
            uid = user["id"]

            # Wrong password fails
            ok_bad, _, _ = pm.login("buyer@storm.ru", "wrongpass")
            self.assertFalse(ok_bad)

            # Favorite toggle
            fav1 = pm.toggle_favorite(uid, "test-item-1")
            self.assertTrue(fav1["favorited"])
            self.assertIn("test-item-1", fav1["favorites"])

            # Price alert triggers when current <= target
            al = pm.create_alert(uid, "test-item-1", "CF283A", item["title"], 4200.0, 4100.0)
            self.assertTrue(al["ok"])
            self.assertTrue(al["triggered"])

            # Save spec & preset
            sp = pm.save_spec(uid, "Тестовая закупка", [{"id": "test-item-1", "title": item["title"], "price_rub": 4100, "qty": 2}])
            self.assertTrue(sp["ok"])
            self.assertEqual(sp["total_rub"], 8200.0)
            self.assertEqual(len(pm.list_specs(uid)), 1)

            pr = pm.save_preset(uid, "Только HP", {"activeBrand": "HP"})
            self.assertTrue(pr["ok"])
            self.assertEqual(len(pm.list_presets(uid)), 1)

            pm.logout(tok)
            self.assertIsNone(pm.get_user_by_token(tok))

    def test_logistics_multi_city_slash_fix(self):
        dest_rostov = resolve_settlement("Ростов-на-Дону")
        self.assertIsNotNone(dest_rostov)
        fake_item = {
            "id": "log-1",
            "title": "Картридж HP CF283A",
            "category": "consumables",
            "subcategory": "Картриджи оригинальные",
            "price_rub": 2500.0,
            "stock_qty": 5,
            "in_stock": True,
            "stock_status": "in_stock",
            "warehouse_city": "Ростов-на-Дону / Москва / РФ",
            "supplier": {"id": "custom_multi", "name": "Test Multi", "city": "Ростов-на-Дону / Москва / РФ", "delivery_hours": 24},
        }
        lg = calculate_item_logistics(fake_item, dest_rostov)
        self.assertIsNotNone(lg)
        self.assertEqual(lg["origin_city"], "Ростов-на-Дону")
        self.assertEqual(lg["distance_km"], 0)

    def test_exports_xlsx_and_csv(self):
        sample = [{
            "id": "1",
            "title": "МФУ HP LaserJet M428fdn",
            "oem_part": "W1A29A",
            "sku": "HP-M428",
            "supplier_name": "X-Com",
            "price_rub": 42500.50,
            "qty": 2,
            "shipping_rub": 650.0,
            "product_url": "https://xcom-shop.ru/test",
        }]
        xlsx = build_bom_xlsx_bytes(sample, dest_city="Челябинск", company_name="ООО Тест", company_inn="7450000001")
        with zipfile.ZipFile(io.BytesIO(xlsx), "r") as zf:
            names = zf.namelist()
            self.assertIn("xl/worksheets/sheet1.xml", names)
            xml_txt = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
            self.assertIn("ООО Тест", xml_txt)
            self.assertIn("ROUND(K4*L4,2)", xml_txt)

        csv_b = build_bom_csv_bytes(sample)
        csv_txt = csv_b.decode("utf-8-sig")
        self.assertIn("W1A29A", csv_txt)
        self.assertIn("42500,50", csv_txt)

    def test_no_forbidden_dashes_in_new_code(self):
        checked_files = [
            "app.py",
            "watchdog.py",
            ".env.example",
            "core/config.py",
            "core/ratelimit.py",
            "core/vault.py",
            "core/taxonomy.py",
            "core/storage.py",
            "core/auth.py",
            "core/xlsx_export.py",
            "core/svg_thumb.py",
            "scraper/http_client.py",
            "scraper/extra_suppliers.py",
            "scraper/live_extractors.py",
            "scraper/b2b_connectors.py",
            "static/index.html",
            "static/app.js",
            "static/style.css",
            "static/ui_v2.css",
            "static/lanta_theme.css",
            "static/features.js",
            "static/net_adapter.js",
            "tools/build_pages.py",
            "README.md",
        ]
        forbidden = ("\u2014", "\u2013", "\u2012", "\u2015")
        for rel in checked_files:
            with open(os.path.join(ROOT, rel), "r", encoding="utf-8") as fh:
                txt = fh.read()
            for ch in forbidden:
                self.assertNotIn(ch, txt, f"Forbidden dash {repr(ch)} found in {rel}")

        # Verify all 10 LantaService-styled themes exist in lanta_theme.css and index.html
        with open(os.path.join(ROOT, "static/lanta_theme.css"), "r", encoding="utf-8") as fh:
            lanta_css = fh.read()
        with open(os.path.join(ROOT, "static/index.html"), "r", encoding="utf-8") as fh:
            idx_html = fh.read()
        for theme in ("LANTA", "DAY", "STORM", "MIDNIGHT", "OCEAN", "DARK", "NIGHT", "EMERALD", "CRIMSON", "CYBERPUNK"):
            self.assertIn(f'data-storm-theme="{theme}"', lanta_css)
            self.assertIn(f'value="{theme}"', idx_html)

    def test_public_network_security_guards(self):
        from core.ratelimit import RateLimiter, is_safe_public_url

        # Rate limiter sliding window
        rl = RateLimiter()
        for _ in range(3):
            ok, retry = rl.check("test:1.2.3.4", limit=3, window_sec=60)
            self.assertTrue(ok)
            self.assertEqual(retry, 0)
        ok_block, retry_block = rl.check("test:1.2.3.4", limit=3, window_sec=60)
        self.assertFalse(ok_block)
        self.assertGreaterEqual(retry_block, 1)

        # SSRF guard blocks loopback, private LAN, cloud metadata & non-HTTP schemes
        for bad_url in (
            "http://127.0.0.1:8765/api/health",
            "http://localhost/admin",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.1/internal",
            "http://192.168.1.1/",
            "http://[::1]:8765/",
            "file:///etc/passwd",
            "ftp://example.com/file",
        ):
            self.assertFalse(is_safe_public_url(bad_url), f"SSRF guard failed to block {bad_url}")

        # Public IP literal allowed
        self.assertTrue(is_safe_public_url("https://8.8.8.8/image.png"))

        # Domain DNS checks (must actually resolve domains instead of rejecting them as invalid IPs)
        with mock.patch("core.ratelimit.socket.getaddrinfo") as m_dns:
            m_dns.return_value = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
            self.assertTrue(is_safe_public_url("https://example.org/feed.xml"))
            m_dns.assert_called()

            m_dns.return_value = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 443))]
            self.assertFalse(is_safe_public_url("https://internal.example.org/feed.xml"))

            m_dns.return_value = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))]
            self.assertFalse(is_safe_public_url("https://rebind.example.org/"))

            m_dns.side_effect = socket.gaierror("not found")
            self.assertFalse(is_safe_public_url("https://nonexistent.invalid/"))

    def test_safe_fetch_with_redirects_blocks_ssrf_and_strips_auth(self):
        from core.ratelimit import safe_fetch_with_redirects

        class FakeResp:
            def __init__(self, code, headers=None, url=""):
                self.status_code = code
                self.headers = headers or {}
                self.url = url
                self.closed = False

            def close(self):
                self.closed = True

        # 1. Redirect to loopback must raise ValueError
        sess_bad = mock.Mock()
        sess_bad.request.return_value = FakeResp(302, {"Location": "http://127.0.0.1:8765/api/health"})
        with self.assertRaises(ValueError):
            safe_fetch_with_redirects(sess_bad, "GET", "https://8.8.8.8/start")

        # 2. Cross-origin redirect must strip Authorization, Cookie, Api-Key, auth
        seen_calls = []
        def _fake_req(method, url, **kwargs):
            seen_calls.append((method, url, dict(kwargs.get("headers") or {}), kwargs.get("auth")))
            if len(seen_calls) == 1:
                return FakeResp(302, {"Location": "https://93.184.216.34/other"})
            return FakeResp(200, {}, url=url)

        sess_ok = mock.Mock()
        sess_ok.request.side_effect = _fake_req
        r = safe_fetch_with_redirects(
            sess_ok,
            "GET",
            "https://8.8.8.8/start",
            headers={"Authorization": "Bearer secret", "Cookie": "sid=abc", "Api-Key": "k1", "Accept": "application/xml"},
            auth=("u", "p"),
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(seen_calls), 2)
        self.assertIn("Authorization", seen_calls[0][2])
        self.assertNotIn("Authorization", seen_calls[1][2])
        self.assertNotIn("Cookie", seen_calls[1][2])
        self.assertNotIn("Api-Key", seen_calls[1][2])
        self.assertIsNone(seen_calls[1][3])

    def test_mask_registered_feeds_hides_secrets(self):
        from scraper.feed_connector import mask_registered_feeds

        raw = [{
            "supplier_id": "ozon_business",
            "url": "https://api-seller.ozon.ru/v4/product/info/prices",
            "api_key": "SUPER-SECRET-OZON-KEY-98765",
            "client_id": "1234567890",
        }]
        masked = mask_registered_feeds(raw)
        self.assertEqual(len(masked), 1)
        m = masked[0]
        self.assertNotIn("api_key", m)
        self.assertNotIn("client_id", m)
        self.assertNotIn("SUPER-SECRET", str(m))
        self.assertNotIn("1234567890", str(m))
        self.assertTrue(m["has_api_key"])
        self.assertTrue(m["has_client_id"])
        self.assertTrue(m["api_key_hint"])
        self.assertTrue(m["client_id_hint"])

    def test_treolan_soap_xml_escaping(self):
        from scraper.b2b_connectors import _sync_treolan

        captured = {}
        class FakeResp:
            status_code = 200
            content = b"<catalog/>"
            headers = {"Content-Type": "text/xml; charset=utf-8"}
            def raise_for_status(self):
                pass

        def _fake_post(url, data=None, headers=None, timeout=None, verify=None):
            captured["xml"] = data.decode("utf-8")
            return FakeResp()

        with mock.patch("scraper.b2b_connectors.SHARED_SESSION.post", side_effect=_fake_post):
            _sync_treolan(
                {"id": "treolan", "name": "Treolan"},
                {"login": 'user&<1>"test"', "password": "pw<tag>&'x'"},
            )
        xml_str = captured["xml"]
        self.assertIn("&amp;&lt;1&gt;", xml_str)
        # Must parse as strictly well-formed XML without injection
        root = ET.fromstring(xml_str)
        login_el = root.find(".//login")
        pw_el = root.find(".//password")
        self.assertEqual(login_el.text, 'user&<1>"test"')
        self.assertEqual(pw_el.text, "pw<tag>&'x'")

    def test_auth_first_user_is_admin_and_lanta_theme(self):
        with tempfile.TemporaryDirectory() as td:
            st = RadarStorage(os.path.join(td, "auth_test.db"))
            pm = ProfileManager(st)
            ok1, d1, _ = pm.register("admin@storm.ru", "secret123", "Админ")
            ok2, d2, _ = pm.register("buyer2@storm.ru", "secret123", "Закупщик")
            self.assertTrue(ok1 and ok2)
            self.assertEqual(d1["user"]["role"], "admin")
            self.assertEqual(d1["user"]["preferred_theme"], "LANTA")
            self.assertEqual(d2["user"]["role"], "buyer")
            self.assertEqual(d2["user"]["preferred_theme"], "LANTA")

    def test_build_pages_scrape_contract_and_snapshot_parity(self):
        from tools import build_pages as bp

        fake_sup = {"id": "printmall", "name": "PrintMall", "website": "https://printmall.ru"}
        fake_item = {
            "id": "pm-1",
            "title": "Картридж HP CF283A",
            "category": "consumables",
            "subcategory": "oem_cartridges",
            "price_rub": 2500.0,
            "supplier": fake_sup,
        }
        seen_sup_args = []
        seen_probe_args = []

        def _fake_sync(sup_arg):
            seen_sup_args.append(sup_arg)
            return ([dict(fake_item)], {"status": "live_ok", "latency_ms": 120, "last_sync_at": "2026-12-25T12:00:00Z"})

        def _fake_probe(url_arg):
            seen_probe_args.append(url_arg)
            return {"ok": True, "http_code": 200, "latency_ms": 80, "error": ""}

        with mock.patch("scraper.live_extractors.LIVE_SITE_CONFIGS", {"printmall": {}}), \
             mock.patch("scraper.live_extractors.sync_configured_site", side_effect=_fake_sync), \
             mock.patch("scraper.http_client.probe_source_health", side_effect=_fake_probe):
            items, tel = bp._scrape_live_items()

        self.assertEqual(len(seen_sup_args), 1)
        self.assertIsInstance(seen_sup_args[0], dict)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["category"], "consumables")
        self.assertTrue(items[0]["category_label"])
        self.assertEqual(items[0]["subcategory"], "Картриджи оригинальные")
        self.assertEqual(tel["printmall"]["status"], "live_ok")
        self.assertTrue(seen_probe_args)
        self.assertTrue(all(isinstance(u, str) for u in seen_probe_args))

        # Verify generated docs/snapshot.json schema if present
        snap_path = os.path.join(ROOT, "docs", "snapshot.json")
        if os.path.isfile(snap_path):
            snap = json.loads(pathlib.Path(snap_path).read_text(encoding="utf-8"))
            self.assertEqual(snap["version"], "2.4.0")
            self.assertEqual(len(snap["sources"]), 109)
            self.assertTrue(snap["settlements"])
            for s in snap["settlements"]:
                self.assertIn("fd", s)
                self.assertIn("has_tk_terminal", s)
                self.assertIn("has_cdek_pvz", s)

    def test_engine_indexes_stats_compare_and_photo_lookup(self):
        from scraper.engine import RadarEngine

        with tempfile.TemporaryDirectory() as td:
            db_file = os.path.join(td, "eng_test.db")
            tmp_st = RadarStorage(db_file)
            sup_zz = SUPPLIERS_MAP["zipzip"]
            sup_xc = SUPPLIERS_MAP["xcom"]
            tmp_st.upsert_items([
                {
                    "id": "t-zz-1",
                    "title": "Картридж HP CF283A черный",
                    "category": "consumables",
                    "category_label": "Расходные материалы",
                    "subcategory": "Картриджи оригинальные",
                    "brand": "HP",
                    "oem_part": "CF283A",
                    "sku": "ZZ-101",
                    "price_rub": 3200.0,
                    "stock_qty": 5,
                    "in_stock": True,
                    "external_image_url": "https://zipzip.ru/img/cf283a.jpg",
                    "img_verified": True,
                    "product_url": "https://zipzip.ru/prod/?pid=101",
                    "supplier": sup_zz,
                },
                {
                    "id": "t-xc-2",
                    "title": "Картридж HP CF283A оригинальный",
                    "category": "consumables",
                    "category_label": "Расходные материалы",
                    "subcategory": "Картриджи оригинальные",
                    "brand": "HP",
                    "oem_part": "CF283A",
                    "sku": "XC-202",
                    "price_rub": 3500.0,
                    "stock_qty": 2,
                    "in_stock": True,
                    "product_url": "https://xcom-shop.ru/cf283a",
                    "supplier": sup_xc,
                },
            ], record_price_history=False)

            with mock.patch("scraper.engine.RadarStorage", return_value=tmp_st), \
                 mock.patch.object(RadarEngine, "_run_ticker", return_value=None), \
                 mock.patch.object(RadarEngine, "_post_boot_init", return_value=None):
                eng = RadarEngine(refresh_interval_sec=300)
                eng._build_real_photo_index(backfill_items=False)
                st_fast = eng.get_stats()
                cat_res = eng.filter_catalog(page=1, per_page=10, q="cf283a")
                self.assertEqual(st_fast["total_items"], 2)
                self.assertEqual(st_fast["categories"], cat_res["stats"]["categories"])
                self.assertEqual(cat_res["filtered_count"], 2)

                cmp_res = eng.compare_item("CF283A", target_id="t-zz-1")
                self.assertEqual(cmp_res["count"], 2)
                photo = eng.lookup_real_photo(code="CF283A", brand="HP", title="Картридж HP CF283A", cat="consumables")
                self.assertEqual(photo, "https://zipzip.ru/img/cf283a.jpg")
                eng.executor.shutdown(wait=False)

    def test_static_and_docs_frontend_parity(self):
        sdir = pathlib.Path(ROOT) / "static"
        ddir = pathlib.Path(ROOT) / "docs"
        for sf in sorted(sdir.rglob("*")):
            if not sf.is_file():
                continue
            rel = sf.relative_to(sdir)
            df = ddir / rel
            self.assertTrue(df.is_file(), f"Missing in docs/: {rel}")
            self.assertEqual(
                hashlib.sha256(sf.read_bytes()).digest(),
                hashlib.sha256(df.read_bytes()).digest(),
                f"static/ and docs/ differ for {rel}",
            )

    def test_vault_and_encrypted_supplier_credentials(self):
        from core.vault import encrypt_secret, decrypt_secret, mask_hint
        from core.storage import RadarStorage

        with tempfile.TemporaryDirectory() as td:
            kp = os.path.join(td, ".vault.key")
            ct = encrypt_secret("SuperSecretB2BPass!2026", key_path=kp)
            self.assertTrue(ct.startswith("v1:"))
            self.assertNotIn("SuperSecret", ct)
            self.assertEqual(decrypt_secret(ct, key_path=kp), "SuperSecretB2BPass!2026")
            # Tampering must fail MAC check
            bad = ct[:-4] + ("AAAA" if not ct.endswith("AAAA") else "BBBB")
            self.assertEqual(decrypt_secret(bad, key_path=kp), "")
            self.assertEqual(mask_hint("buyer@lantaservice.com"), "bu***@lantaservice.com")

            dbp = os.path.join(td, "test_creds.db")
            st = RadarStorage(dbp)
            st.save_supplier_credentials(
                supplier_id="ocs",
                auth_type="api_key",
                login="partner@lanta.ru",
                password="MyPassword999",
                api_key="OCS-SECRET-API-KEY-12345",
                feed_url="https://example.com/price.xml",
            )
            masked = st.list_supplier_credentials_masked()
            self.assertIn("ocs", masked)
            self.assertEqual(masked["ocs"]["login_hint"], "pa***@lanta.ru")
            self.assertTrue(masked["ocs"]["has_password"])
            self.assertTrue(masked["ocs"]["has_api_key"])
            self.assertNotIn("MyPassword999", str(masked))
            self.assertNotIn("OCS-SECRET-API-KEY-12345", str(masked))

            dec = st.get_supplier_credentials("ocs")
            self.assertEqual(dec["password"], "MyPassword999")
            self.assertEqual(dec["api_key"], "OCS-SECRET-API-KEY-12345")
            self.assertTrue(st.delete_supplier_credentials("ocs"))
            self.assertIsNone(st.get_supplier_credentials("ocs"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
