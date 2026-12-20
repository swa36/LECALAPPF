from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from catalog.models import Category
from storefront.tests.factories import category, product
from vehicles.models import Make


class CategoryTests(TestCase):
    def setUp(self):
        self.api = APIClient()

    def test_tree_counts_include_descendants(self):
        root = category("Готовые лекала")
        lights = category("Фары", parent=root)
        toyota = category("Toyota", parent=lights)
        product("Плёнка для фар Toyota", category=toyota)
        product("Плёнка для фар", category=lights)
        product("Плёнка без категории")

        response = self.api.get("/api/v1/categories/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [{
            "name": "Готовые лекала",
            "slug": "gotovye-lekala",
            "path": "/catalog/gotovye-lekala/",
            "count": 2,
            "children": [{
                "name": "Фары",
                "slug": "fary",
                "path": "/catalog/gotovye-lekala/fary/",
                "count": 2,
                "children": [{
                    "name": "Toyota",
                    "slug": "toyota",
                    "path": "/catalog/gotovye-lekala/fary/toyota/",
                    "count": 1,
                    "children": [],
                }],
            }],
        }])

    def test_empty_and_hidden_categories_absent(self):
        root = category("Лекала")
        category("Пустая", parent=root)
        archive = category("Архивная", parent=root)
        hidden = category("Скрытая", parent=root, show=False)
        descendant = category("Дочерняя", parent=hidden)
        product("Видимый товар", category=root)
        product("Архивный товар", category=archive, archive=True)
        product("Товар в скрытой категории", category=hidden)
        product("Товар в дочерней категории", category=descendant)

        response = self.api.get("/api/v1/categories/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [{
            "name": "Лекала", "slug": "lekala", "path": "/catalog/lekala/", "count": 1, "children": [],
        }])
        for section in ("pustaya", "arkhivnaya", "skrytaya", "skrytaya/dochernyaya"):
            with self.subTest(section=section):
                self.assertEqual(self.api.get(f"/api/v1/categories/lekala/{section}/").status_code, 404)

    def test_depth_one_returns_only_roots_with_descendant_counts(self):
        root = category("Лекала")
        child = category("Фары", parent=root)
        product("Плёнка", category=child)
        product("Архивная плёнка", category=child, archive=True)
        category("Пустой раздел")

        response = self.api.get("/api/v1/categories/", {"depth": 1})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [{
            "name": "Лекала", "slug": "lekala", "path": "/catalog/lekala/", "count": 1, "children": [],
        }])

    def test_detail_breadcrumbs_and_children(self):
        root = category("Готовые лекала")
        lights = category("Фары", parent=root)
        toyota = category("Toyota", parent=lights)
        rav4 = category("RAV4", parent=toyota)
        camry = category("Camry", parent=toyota)
        product("Плёнка для RAV4", category=rav4)
        product("Плёнка для Camry", category=camry)
        category("Пустая", parent=toyota)

        response = self.api.get("/api/v1/categories/gotovye-lekala/fary/toyota/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "name": "Toyota",
            "path": "/catalog/gotovye-lekala/fary/toyota/",
            "count": 2,
            "h1": "Готовые лекала Фары Toyota",
            "breadcrumbs": [
                {"name": "Готовые лекала", "path": "/catalog/gotovye-lekala/"},
                {"name": "Фары", "path": "/catalog/gotovye-lekala/fary/"},
                {"name": "Toyota", "path": "/catalog/gotovye-lekala/fary/toyota/"},
            ],
            "children": [
                {"name": "Camry", "path": "/catalog/gotovye-lekala/fary/toyota/camry/", "count": 1},
                {"name": "RAV4", "path": "/catalog/gotovye-lekala/fary/toyota/rav4/", "count": 1},
            ],
            "seo": {
                "title": "Готовые лекала Фары Toyota",
                "description": "Готовые лекала Фары Toyota: 2 позиции. В наличии, доставка по России.",
                "canonical": "/catalog/gotovye-lekala/fary/toyota/", "noindex": False, "image": None,
            },
        })

    def test_same_make_in_different_sections_gets_distinct_h1(self):
        lekala = category("Готовые лекала для оклейки")
        sensors = category("Лекала для датчиков парковки", parent=lekala)
        glass = category("Защитное стекло экранов мультимедиа, приборных панелей, климат-контроля")
        for parent in (sensors, glass):
            product(f"Товар {parent.pk}", category=category("AUDI", parent=parent))

        sensors_audi = self.api.get("/api/v1/categories/gotovye-lekala-dlya-okleyki/lekala-dlya-datchikov-parkovki/audi/")
        glass_audi = self.api.get(
            "/api/v1/categories/zashchitnoe-steklo-ekranov-multimedia-pribornykh-paneley-klimat-kontrolya/audi/",
        )

        self.assertEqual(sensors_audi.json()["h1"], "Лекала для датчиков парковки AUDI")
        self.assertEqual(glass_audi.json()["h1"], "Защитное стекло экранов мультимедиа AUDI")

    def test_make_from_vehicle_dictionary_with_russian_words_keeps_section(self):
        Make.objects.create(name="Москвич", slug="moskvich")
        glass = category("Защитное стекло экранов мультимедиа, приборных панелей, климат-контроля")
        product("Стекло", category=category("Москвич (все модели)", parent=glass))
        body = self.api.get(
            "/api/v1/categories/zashchitnoe-steklo-ekranov-multimedia-pribornykh-paneley-klimat-kontrolya/"
            "moskvich-vse-modeli/",
        ).json()
        self.assertEqual(body["h1"], "Защитное стекло экранов мультимедиа Москвич (все модели)")
        self.assertTrue(body["seo"]["title"].startswith("Защитное стекло экранов мультимедиа"))

    def test_unknown_path_404(self):
        response = self.api.get("/api/v1/categories/net-takoy/kategorii/")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.headers["Content-Type"], "application/json")
        self.assertIn("detail", response.json())

    def test_category_without_path_is_omitted(self):
        root = category("Лекала")
        child = category("Фары", parent=root)
        item = product("Плёнка", category=root)
        product("Плёнка для фар", category=child)
        Category.objects.filter(pk=root.pk).update(slug_path=None)

        tree = self.api.get("/api/v1/categories/")
        self.assertEqual(tree.status_code, 200)
        self.assertEqual([node["path"] for node in tree.json()], ["/catalog/lekala/fary/"])
        detail = self.api.get("/api/v1/categories/lekala/fary/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["breadcrumbs"], [{"name": "Фары", "path": "/catalog/lekala/fary/"}])
        self.assertEqual(self.api.get("/api/v1/categories/lekala/").status_code, 404)

        card = self.api.get(f"/api/v1/products/{item.slug}/")
        self.assertEqual(card.status_code, 200)
        self.assertIsNone(card.json()["category"])
        self.assertEqual(card.json()["breadcrumbs"], [])

    def test_tree_query_count(self):
        root = category("Готовые лекала")
        for name in ("Фары", "Стойки", "Бамперы", "Двери"):
            product(f"Плёнка: {name}", category=category(name, parent=root))

        with CaptureQueriesContext(connection) as queries:
            response = self.api.get("/api/v1/categories/")

        self.assertEqual(response.status_code, 200)
        self.assertLessEqual(len(queries), 3, queries.captured_queries)
