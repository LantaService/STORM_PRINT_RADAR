# -*- coding: utf-8 -*-
"""Comprehensive verification suite for STORM PRINT RADAR 2.0.0."""

import io
import os
import sys
import tempfile
import unittest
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
        self.assertEqual(APP_VERSION, "2.3.0")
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
