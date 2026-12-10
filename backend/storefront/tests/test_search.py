from unittest.mock import patch

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from catalog.models import Product
from storefront.paths import link_path, make_path, model_path, product_path
from storefront.tests.factories import category, link, product
from vehicles.models import Applicability


class SearchTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def search(self, **params):
        response = self.client.get("/api/v1/search/", params)
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_normalize_and_stem(self):
        from storefront.search import normalize_query, stem, word_regex

        for query, words in (
            ("Плёнку на фары AITO M5", ["пленку", "фары", "aito", "m5"]),
            ("ДЛЯ НА В ВО И С СО ПО К ОТ ПОД А X 5", ["5"]),
            ("aa,bb.cc/dd+ee=ff:gg;hh ii", ["aa", "bb", "cc", "dd", "ee", "ff", "gg", "hh"]),
        ):
            with self.subTest(query=query):
                self.assertEqual(normalize_query(query), words)
        for word, root in (
            ("пленку", "пленк"), ("фары", "фар"), ("края", "кра"), ("синяя", "син"),
            ("далеее", "дале"), ("m5", "m5"), ("р2д2а", "р2д2а"), ("camera", "camera"),
        ):
            with self.subTest(word=word):
                self.assertEqual(stem(word), root)
        self.assertEqual(word_regex("пленку"), "пл[её]нк")
        self.assertEqual(word_regex("m.5"), r"m\.5")

    def test_search_yo_case_and_endings(self):
        products = [product("Плёнка для фар"), product("Пленка для фонарей")]
        data = self.search(q="пленку")
        self.assertCountEqual([row["path"] for row in data["results"]], map(product_path, products))

    def test_search_returns_link_for_car_query(self):
        item = product("Рабочее наименование")
        m5 = link(item, model="M5", site_name="Бронеплёнка для фар")
        link(item, model="M7", site_name="Бронеплёнка для фар")
        data = self.search(q="фары aito m5")
        self.assertEqual([(row["kind"], row["path"]) for row in data["results"]], [("link", link_path(m5))])

    def test_search_finds_product_without_links(self):
        item = product("Стекло экрана", category=category("Аксессуары"))
        item.code_1C = "ABC789"
        item.save(update_fields=["code_1C"])
        link(product("Стекло экрана"), site_name="Накладки")
        for query in ("стекло экрана", "аксессуары ABC789"):
            with self.subTest(query=query):
                self.assertEqual(self.search(q=query)["results"], [{
                    "kind": "product",
                    "path": product_path(item),
                    "name": item.name,
                    "article": item.article_1C,
                    "price": 1000,
                    "image": None,
                    "images": [],
                    "videos": [], "documents": [],
                    "vehicle": None,
                    "cart_item": {"product": item.slug, "applicability": None},
                }])

    def test_exact_article_first(self):
        first_by_name = product("AAA LK-42")
        loose_article = product("BBB")
        loose_article.article_1C = "LK 42"
        loose_article.save(update_fields=["article_1C"])
        exact_item = product("Товар")
        exact_item.article_1C = "LK-42"
        exact_item.save(update_fields=["article_1C"])
        exact = link(exact_item, site_name="ZZZ")
        data = self.search(q="lK-42")
        self.assertEqual([row["path"] for row in data["results"]], [
            link_path(exact), product_path(first_by_name), product_path(loose_article),
        ])

    def test_search_skips_hidden(self):
        hidden = category("Удалено", show=False)
        child = category("Фары", parent=hidden)
        link(product("Фары", category=child), make="ArchiveOnly", site_name="Фары")
        product("Фары", category=child)
        link(product("Фары", archive=True), make="ArchiveOnly", site_name="Фары")
        product("Фары", archive=True)
        visible = product("Фары")
        self.assertEqual([row["path"] for row in self.search(q="фары")["results"]], [product_path(visible)])
        self.assertEqual(self.search(q="archiveonly")["vehicles"], [])

    def test_vehicle_suggestions(self):
        m5 = link(product("Фары"), model="M5").generation.car_model
        link(product("Фары"), model="M7")
        link(product("Фары", archive=True), model="M55")
        link(product("Фары"), make="Другой бренд", model="M5")
        for query, expected in (
            ("ait m5", [{"kind": "model", "name": "M5", "title": "AITO M5", "path": model_path(m5)}]),
            ("aito m5", [{"kind": "model", "name": "M5", "title": "AITO M5", "path": model_path(m5)}]),
            ("aito", [{"kind": "make", "name": "AITO", "title": "AITO", "path": make_path(m5.make)}]),
            ("фары", []),
        ):
            with self.subTest(query=query):
                self.assertEqual(self.search(q=query)["vehicles"], expected)

    def test_vehicle_suggestions_are_limited(self):
        item = product("Плёнка")
        models = [link(item, model=f"M5{number:02}").generation.car_model for number in range(11)]
        for query in ("aito m5", "m5"):
            with self.subTest(query=query):
                self.assertEqual(self.search(q=query)["vehicles"], [
                    {"kind": "model", "name": model.name, "title": f"AITO {model.name}", "path": model_path(model)}
                    for model in models[:10]
                ])

    def test_vehicle_suggestions_match_make_aliases_and_model_prefixes(self):
        film = product("Плёнка")
        camry = link(film, make="Toyota", model="Camry").generation.car_model
        hyundai = link(film, make="Hyundai", model="Solaris").generation.car_model.make
        link(product("Архивная плёнка", archive=True), make="Другая марка", model="Camry")
        toyota_suggestion = {"kind": "make", "name": "Toyota", "title": "Toyota", "path": make_path(camry.make)}
        camry_suggestion = {"kind": "model", "name": "Camry", "title": "Toyota Camry", "path": model_path(camry)}
        for query, expected in (
            ("ТОЙО", [toyota_suggestion]),
            ("тойоту", [toyota_suggestion]),
            ("то", []),
            ("тойота cam", [camry_suggestion]),
            ("тойоту cam", [camry_suggestion]),
            ("camry", [camry_suggestion]),
            ("хендэ", [{"kind": "make", "name": "Hyundai", "title": "Hyundai", "path": make_path(hyundai)}]),
        ):
            with self.subTest(query=query):
                self.assertEqual(self.search(q=query)["vehicles"], expected)

    def test_search_results_match_russian_make_names(self):
        film = product("Рабочее наименование")
        camry = link(film, make="Toyota", model="Camry", site_name="Бронеплёнка для фар Toyota Camry")
        link(film, make="Kia", model="Rio", site_name="Бронеплёнка для фар Kia Rio")
        for query in ("тойота", "плёнка тойота", "Тойоту camry"):
            with self.subTest(query=query):
                data = self.search(q=query)
                self.assertEqual([row["path"] for row in data["results"]], [link_path(camry)])

    def test_make_alias_matches_whole_latin_name_in_product_results(self):
        ram = link(product("Плёнка"), make="RAM", model="1500")
        product("Volkswagen Teramont")
        for query in ("рам", "рама"):
            with self.subTest(query=query):
                self.assertEqual([row["path"] for row in self.search(q=query)["results"]], [link_path(ram)])

    def test_single_word_suggestions_put_makes_before_models_within_limit(self):
        film = product("Плёнка")
        make = link(film, make="Ford", model="Focus").generation.car_model.make
        for number in range(10):
            link(film, make="Toyota", model=f"Focus {number}")

        suggestions = self.search(q="fo")["vehicles"]

        self.assertEqual([row["kind"] for row in suggestions], ["make", *(["model"] * 9)])
        self.assertEqual(suggestions[0]["path"], make_path(make))

    def test_search_finds_generation_by_title(self):
        item = product("Фары")
        first = link(item, generation="Дорестайлинг", year_from=2022, site_name="Фары")
        second = link(item, generation="Рестайлинг", year_from=2025, site_name="Фары")
        for query, fitment in (("дорестайлинг", first), ("рестайлинг 2025", second)):
            with self.subTest(query=query):
                self.assertEqual([row["path"] for row in self.search(q=query)["results"]], [link_path(fitment)])

    def test_search_paginates_mixed_cards_with_equal_names(self):
        first = product("Фары")
        fitment = link(product("Для автомобиля"), site_name="Фары")
        second = product("Фары")
        paths = []
        for number in range(1, 4):
            page = self.search(q="ФАРЫ", page_size=1, page=number)
            self.assertEqual(page["query"], "ФАРЫ")
            self.assertEqual((page["count"], page["page"], page["pages"]), (3, number, 3))
            paths.extend(row["path"] for row in page["results"])
        self.assertCountEqual(paths, [product_path(first), product_path(second), link_path(fitment)])
        self.assertLess(paths.index(product_path(first)), paths.index(product_path(second)))
        response = self.client.get("/api/v1/search/", {"q": "фары", "page_size": 1, "page": 4})
        self.assertEqual(response.status_code, 404)

    def test_search_builds_cards_only_for_page(self):
        fitment = link(product("Товар"), site_name="Плёнка 00")
        products = [product(f"Плёнка {number:02}") for number in range(1, 5)]
        with CaptureQueriesContext(connection) as few_queries:
            few = self.search(q="пленка", page_size=5)

        for number in range(5, 59):
            product(f"Плёнка {number:02}")
        link(product("Другой товар"), site_name="Плёнка 59")
        with (
            patch.object(Product, "from_db", wraps=Product.from_db) as loaded_products,
            patch.object(Applicability, "from_db", wraps=Applicability.from_db) as loaded_links,
            CaptureQueriesContext(connection) as many_queries,
        ):
            many = self.search(q="пленка", page_size=5)

        self.assertEqual((few["count"], many["count"]), (5, 60))
        self.assertEqual(many["results"], few["results"])
        self.assertEqual([row["path"] for row in many["results"]], [
            link_path(fitment), *map(product_path, products),
        ])
        self.assertLessEqual(len(many_queries), len(few_queries))
        # Однословный запрос ищет марки и модели отдельными ограниченными выборками.
        # +3 запроса — видео и файлы инструкций карточек (предки, файлы, ссылки на видео).
        self.assertLessEqual(len(many_queries), 14)
        self.assertEqual(loaded_products.call_count, 5)
        self.assertEqual(loaded_links.call_count, 1)

    def test_search_long_query_truncated(self):
        query = "а" * 200
        item = product(query)

        data = self.search(q=query + "б" * 800)

        self.assertEqual(data["query"], query)
        self.assertEqual([row["path"] for row in data["results"]], [product_path(item)])

    def test_empty_query(self):
        link(product("Фары"))
        for params in ({}, {"q": ""}, {"q": "В и на !", "page": 2}):
            with self.subTest(params=params):
                self.assertEqual(self.search(**params), {
                    "query": params.get("q", ""), "count": 0, "page": 1, "pages": 1, "results": [], "vehicles": [],
                })
