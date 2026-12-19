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
            link(item, generation="II")
            self.assertEqual(self.client.get(url).json()["product_path"], f"/product/{item.slug}/")
            product("Film")
            self.assertNotIn("product_path", self.client.get(url).json())
