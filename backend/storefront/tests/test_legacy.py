import json
from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import TestCase

from storefront.management.commands.collect_bitrix import parse_page
from storefront.tests.factories import category, link, product


class BitrixTests(TestCase):
    def test_category_only_when_target_exists(self):
        product("Film", category=category("New films"))
        url = "/api/v1/categories/new_films_/"
        self.assertEqual(self.client.get(url).json()["product_path"], "/catalog/new-films/")
        self.assertNotIn("product_path", self.client.get("/api/v1/categories/old_films/").json())

    def test_import_only_internal_paths_and_redirect_only_unique_visible_products(self):
        catalog = Path(self.enterContext(TemporaryDirectory())) / "bitrix.json"
        products, last = parse_page("""
            <a href="/catalog/new_films/123/"> Film </a>
            <a href="https://example.org/catalog/old/321/">Other</a>
            <a href="/catalog/new_films/?PAGEN_1=45">45</a>
        """, "/catalog/new_films/")
        self.assertEqual((products, last), ({"new_films/123": "Film"}, 45))
        several, _ = parse_page("""
            <a href="/catalog/new_films/124/"><img alt=""></a>
            <a href="/catalog/new_films/124/">Плёнка на экран Aito M5</a>
            <a href="/catalog/new_films/124/">Подробнее</a>
        """, "/catalog/new_films/")
        self.assertEqual(several, {"new_films/124": "Плёнка на экран Aito M5"})
        catalog.write_text(json.dumps({"products": products}), encoding="utf-8")
        with self.settings(LEGACY_CATALOG=catalog):
            url = "/api/v1/categories/new_films/123/"
            item = product("Film")
            link(item)
            self.assertEqual(self.client.get(url).json()["product_path"], f"/cars/aito/m5/i/{item.slug}/")
            # Несколько поколений: страница выбора закрыта от индексации — ведём к самому раннему.
            link(item, generation="I рестайлинг", year_from=2025)
            self.assertEqual(self.client.get(url).json()["product_path"], f"/cars/aito/m5/i/{item.slug}/")
            product("Film")
            self.assertNotIn("product_path", self.client.get(url).json())

    def test_product_redirect_prefers_exact_name_then_earliest_generation(self):
        catalog = Path(self.enterContext(TemporaryDirectory())) / "bitrix.json"
        catalog.write_text(json.dumps({"products": {
            "films/1": "Плёнка Aito M5", "films/2": "Плёнка без машин",
        }}), encoding="utf-8")
        item = product("Плёнка Aito M5")
        link(item, generation="I", year_from=2019, site_name="Другое название")
        link(item, generation="II", year_from=2023, site_name="Плёнка Aito M5")
        link(item, generation="II рестайлинг", year_from=2025, site_name="Плёнка Aito M5")
        alone = product("Плёнка без машин")
        with self.settings(LEGACY_CATALOG=catalog):
            self.assertEqual(
                self.client.get("/api/v1/categories/films/1/").json()["product_path"],
                f"/cars/aito/m5/ii/{item.slug}/",
            )
            self.assertEqual(
                self.client.get("/api/v1/categories/films/2/").json()["product_path"], f"/product/{alone.slug}/",
            )

    def test_section_with_bitrix_suffix_or_merged_words(self):
        root = category("Готовые лекала")
        lights = category("Лекала фар/фонарей", parent=root)
        product("Film", category=category("Audi", parent=lights))
        product("Film 2", category=category("Aito", parent=lights))
        lights.refresh_from_db()
        self.assertEqual(lights.slug_path, "gotovye-lekala/lekala-farfonarey")
        for old, new in (
            ("gotovye_lekala/lekala_far_fonarey/audi_12", "/catalog/gotovye-lekala/lekala-farfonarey/audi/"),
            ("gotovye_lekala/lekala_far_fonarey/aito_seres_aito_3", "/catalog/gotovye-lekala/lekala-farfonarey/aito/"),
            ("gotovye_lekala/lekala_far_fonarey", "/catalog/gotovye-lekala/lekala-farfonarey/"),
        ):
            with self.subTest(old=old):
                self.assertEqual(self.client.get(f"/api/v1/categories/{old}/").json()["product_path"], new)
        # Неизвестный раздел — 404 без перехода, не на главную и не на родителя.
        self.assertNotIn("product_path", self.client.get("/api/v1/categories/gotovye_lekala/bmw_3/").json())

    def test_missing_product_leads_to_its_section(self):
        root = category("Готовые лекала")
        handles = category("Лекала под ручками", parent=root)
        product("Film", category=category("Toyota", parent=handles))
        base = "gotovye_lekala/lekala_pod_ruchkami"
        for old, new in (
            # Товара больше нет: раздел той же марки, а без марки — вид лекал.
            (f"{base}/toyota_3/11812", "/catalog/gotovye-lekala/lekala-pod-ruchkami/toyota/"),
            (f"{base}/acura_5/12157", "/catalog/gotovye-lekala/lekala-pod-ruchkami/"),
        ):
            with self.subTest(old=old):
                self.assertEqual(self.client.get(f"/api/v1/categories/{old}/").json()["product_path"], new)
        for old in ("gotovye_lekala/net_takogo/acura_5/12157", "gotovye-lekala/lekala-pod-ruchkami/toyota/11812"):
            with self.subTest(old=old):
                self.assertNotIn("product_path", self.client.get(f"/api/v1/categories/{old}/").json())
