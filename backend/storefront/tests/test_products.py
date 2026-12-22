from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from drf_spectacular.generators import SchemaGenerator
from rest_framework.test import APIClient

from catalog.models import Product, Zone
from storefront.tests.factories import MediaMixin, category, link, product


class ProductListTests(MediaMixin, TestCase):
    url = "/api/v1/products/"

    def setUp(self):
        super().setUp()
        self.api = APIClient()

    def listing(self, **params):
        response = self.api.get(self.url, params)
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_category_list_includes_descendants_products(self):
        root = category("Каталог")
        child = category("Плёнки", parent=root)
        grandchild = category("Фары", parent=child)
        hidden = category("Скрыто", parent=child, show=False)
        hidden_child = category("Подраздел", parent=hidden)
        root_product = product("А Плёнка", category=root)
        leaf_product = product("Б Плёнка", category=grandchild)
        link(leaf_product)
        product("Архивная", category=child, archive=True)
        product("Скрытая", category=hidden_child)
        product("Без категории")

        data = self.listing(category=root.slug_path)

        self.assertEqual(data, {
            "count": 2, "page": 1, "pages": 1, "facets": {"zones": []},
            "results": [
                {
                    "kind": "product", "name": item.name,
                    "path": f"/cars/aito/m5/i/{item.slug}/" if item == leaf_product else f"/product/{item.slug}/",
                    "article": item.article_1C, "price": 1000, "image": None, "images": [],
                    "videos": [], "documents": [], "vehicle": None,
                    "cart_item": {"product": item.slug, "applicability": None},
                }
                for item in (root_product, leaf_product)
            ],
        })
        self.assertEqual(self.listing(category=hidden_child.slug_path)["count"], 0)
        link(leaf_product, generation="II")
        card = self.listing(category=grandchild.slug_path)["results"][0]
        self.assertEqual(card["path"], f"/product/{leaf_product.slug}/")
        self.assertEqual(card["fitments"], [
            {"title": "AITO M5 I 2023-", "path": f"/cars/aito/m5/i/{leaf_product.slug}/"},
            {"title": "AITO M5 II 2023-", "path": f"/cars/aito/m5/ii/{leaf_product.slug}/"},
        ])

    def test_car_filter_returns_link_cards(self):
        root = category("Каталог")
        child = category("Фары", parent=root)
        hidden = category("Скрыто", parent=root, show=False)
        film = product("Плёнка", category=child, price=Decimal("1250.50"), images=1)
        fitment = link(film, site_name="А Плёнка для AITO M5", images=2)
        alternate = fitment.images.get(order=1)
        alternate.is_main = False
        alternate.save(update_fields=["is_main"])
        main_photo = fitment.images.get(order=2)
        main_photo.is_main = True
        main_photo.save(update_fields=["is_main"])
        link(film, generation="II", site_name="Б Другое поколение")
        link(film, model="M7", site_name="В Другая модель")
        link(film, make="Geely")
        link(product("Другая категория"))
        link(product("Скрытая плёнка", category=hidden))
        link(product("Архивная плёнка", category=child, archive=True))
        product("Без связки", category=child)

        params = {"category": root.slug_path, "make": "aito"}
        self.assertEqual([card["name"] for card in self.listing(**params)["results"]], [
            "А Плёнка для AITO M5", "Б Другое поколение", "В Другая модель",
        ])
        self.assertEqual(self.listing(**params, model="m5")["count"], 2)
        data = self.listing(**params, model="m5", generation="i")

        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"], [{
            "kind": "link", "path": f"/cars/aito/m5/i/{film.slug}/", "name": fitment.site_name,
            "article": film.article_1C, "price": 1250.50, "image": main_photo.image.url,
            "images": [alternate.image.url, main_photo.image.url, film.images.get().image.url],
            "videos": [], "documents": [],
            "vehicle": {"title": "AITO M5 I 2023-", "path": "/cars/aito/m5/i/"},
            "cart_item": {"product": film.slug, "applicability": fitment.pk},
        }])

    def test_link_image_falls_back_to_product_image(self):
        film = product("Плёнка", images=2)
        unmarked = film.images.get(main=True)
        unmarked.main = False
        unmarked.save(update_fields=["main"])
        main_photo = film.images.get(filename="2.png")
        main_photo.main = True
        main_photo.save(update_fields=["main"])
        fitment = link(film, images=1)
        photo = fitment.images.get()
        photo.is_main = False
        photo.save(update_fields=["is_main"])
        without_main = product("Плёнка без обложки", images=1)
        without_main.images.update(main=False)
        link(without_main)

        for params in ({}, {"make": "aito"}):
            with self.subTest(params=params):
                cards = {card["article"]: card for card in self.listing(**params)["results"]}
                self.assertEqual(cards[film.article_1C]["image"], main_photo.image.url)
                self.assertIsNone(cards[without_main.article_1C]["image"])

    def test_card_images_follow_detail_order_and_are_capped(self):
        film = product("Плёнка", images=9)
        cover = film.images.get(filename="5.png")
        film.images.update(main=False)
        cover.main = True
        cover.save(update_fields=["main"])
        product_urls = [cover.image.url] + [
            image.image.url for image in film.images.exclude(pk=cover.pk).order_by("pk")
        ]
        fitment = link(film, images=2)
        link_urls = [image.image.url for image in fitment.images.order_by("order", "pk")]
        bare = product("Без фото")
        link(bare, model="M7")

        cards = {card["article"]: card for card in self.listing()["results"]}
        self.assertEqual(cards[film.article_1C]["images"], product_urls[:7])
        self.assertEqual(cards[bare.article_1C]["images"], [])

        linked = {card["name"]: card for card in self.listing(make="aito")["results"]}
        self.assertEqual(linked[fitment.site_name]["images"], (link_urls + product_urls)[:7])

    def test_zone_filter_and_facets(self):
        lights = Zone.objects.create(uuid_1C=uuid4(), slug="lights", name="Фары", order=1)
        hood = Zone.objects.create(uuid_1C=uuid4(), slug="hood", name="Капот", order=1)
        cabin = Zone.objects.create(uuid_1C=uuid4(), slug="cabin", name="Салон", order=2)
        unused = Zone.objects.create(uuid_1C=uuid4(), slug="unused", name="Двери", order=0)
        both = product("Комплект")
        both.zones.add(lights, hood)
        link(both)
        link(both, model="M7")
        cabin_only = product("Плёнка в салон")
        cabin_only.zones.add(cabin)
        link(cabin_only)
        archived = product("Архивная плёнка", archive=True)
        archived.zones.add(unused)
        link(archived)

        for params, count in (({}, 1), ({"make": "aito"}, 2)):
            with self.subTest(params=params):
                facets = {"zones": [
                    {"slug": "lights", "name": "Фары", "count": count},
                    {"slug": "hood", "name": "Капот", "count": count},
                    {"slug": "cabin", "name": "Салон", "count": 1},
                ]}
                data = self.listing(**params, zone="hood", page_size=1)
                self.assertEqual(data["count"], count)
                self.assertEqual([card["article"] for card in data["results"]], [both.article_1C])
                self.assertEqual(data["facets"], facets)
                data = self.listing(**params, zone="unused")
                self.assertEqual(data["results"], [])
                self.assertEqual(data["facets"], facets)

    def test_no_stock_in_cards(self):
        film = product("Плёнка")
        film.stock = 5
        film.save(update_fields=["stock"])
        link(film)

        for params in ({}, {"make": "aito"}):
            with self.subTest(params=params):
                cards = self.listing(**params)["results"]
                self.assertEqual(len(cards), 1)
                self.assertNotIn("stock", cards[0])

    def test_zero_price_is_null(self):
        zero = product("Нулевая цена", price=0)
        missing = product("Нет цены", price=None)
        high = product("Дорогая плёнка", price=300)
        low = product("Недорогая плёнка", price=100)
        for item in (zero, missing, high, low):
            link(item)

        for params in ({}, {"make": "aito"}):
            for ordering, expected in (
                ("price", [(low, 100), (high, 300), (zero, None), (missing, None)]),
                ("-price", [(high, 300), (low, 100), (zero, None), (missing, None)]),
            ):
                with self.subTest(params=params, ordering=ordering):
                    data = self.listing(**params, ordering=ordering)
                    self.assertEqual(
                        [(card["article"], card["price"]) for card in data["results"]],
                        [(item.article_1C, price) for item, price in expected],
                    )

    def test_ordering_new_puts_recent_first_and_undated_last(self):
        recent = product("Новинка")
        older = product("Ранний товар")
        first_undated = product("Первый товар без даты")
        last_undated = product("Последний товар без даты")
        Product.objects.filter(pk=recent.pk).update(created_at=datetime(2026, 12, 8, tzinfo=timezone.utc))
        Product.objects.filter(pk=older.pk).update(created_at=datetime(2026, 12, 7, tzinfo=timezone.utc))
        Product.objects.filter(pk__in=[first_undated.pk, last_undated.pk]).update(created_at=None)
        expected = [recent, older, last_undated, first_undated]
        for item in (recent, older, first_undated, last_undated):
            link(item)

        for params in ({}, {"make": "aito"}):
            with self.subTest(params=params):
                first = self.listing(**params, ordering="new", page_size=3)
                second = self.listing(**params, ordering="new", page_size=3, page=2)
                self.assertEqual(
                    [card["article"] for card in first["results"] + second["results"]],
                    [item.article_1C for item in expected],
                )

    def test_with_price_hides_products_without_price(self):
        priced = product("С ценой")
        for item in (priced, product("Нулевая цена", price=0), product("Без цены", price=None)):
            link(item)

        for params in ({}, {"make": "aito"}):
            with self.subTest(params=params):
                self.assertEqual(self.listing(**params)["count"], 3)
                data = self.listing(**params, with_price=1, ordering="new")
                self.assertEqual([card["article"] for card in data["results"]], [priced.article_1C])
                self.assertEqual(data["count"], 1)

    def test_unknown_ordering_still_400(self):
        response = self.api.get(self.url, {"ordering": "unknown"})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.headers["Content-Type"], "application/json")
        self.assertIn("detail", response.json())

    def test_bad_params(self):
        film = product("Плёнка")
        link(film)
        link(film, generation="II")
        link(film, make="Geely", model="Monjaro")

        for params, status in (
            ({"model": "m5"}, 400),
            ({"generation": "i"}, 400),
            ({"make": "aito", "generation": "i"}, 400),
            ({"category": "unknown"}, 404),
            ({"make": "unknown"}, 404),
            ({"make": "aito", "model": "unknown"}, 404),
            ({"make": "aito", "model": "monjaro"}, 404),
            ({"make": "geely", "model": "monjaro", "generation": "ii"}, 404),
            ({"make": "aito", "model": "m5", "generation": "unknown"}, 404),
            ({"zone": "unknown"}, 404),
            ({"page": 2}, 404),
        ):
            with self.subTest(params=params):
                response = self.api.get(self.url, params)
                self.assertEqual(response.status_code, status)
                self.assertEqual(response.headers["Content-Type"], "application/json")
                self.assertIn("detail", response.json())

    def test_list_query_count(self):
        root = category("Каталог")
        zone = Zone.objects.create(uuid_1C=uuid4(), slug="lights", name="Фары")
        for index in range(24):
            film = product(f"Плёнка {index}", category=root, images=1)
            film.zones.add(zone)
            link(film, images=1)

        filters = {"category": root.slug_path, "zone": zone.slug}
        for params in (filters, {**filters, "make": "aito", "model": "m5", "generation": "i"}):
            with self.subTest(params=params):
                with CaptureQueriesContext(connection) as queries:
                    data = self.listing(**params)
                self.assertEqual(len(data["results"]), 24)
                # +3 запроса — видео и файлы инструкций карточек (предки, файлы, ссылки на видео).
                self.assertLessEqual(len(queries), 11)

    def test_equal_prices_stable_pages(self):
        expected = []
        for index in range(30, 0, -1):
            film = product(f"Плёнка {index:02}", price=1000)
            expected.append(f"/product/{film.slug}/")

        paths = []
        for page in range(1, 6):
            data = self.listing(ordering="price", page_size=7, page=page)
            self.assertEqual((data["count"], data["page"], data["pages"]), (30, page, 5))
            paths.extend(card["path"] for card in data["results"])

        self.assertEqual(len(set(paths)), 30)
        self.assertEqual(paths, expected)

    def test_products_schema_describes_paginated_cards_and_filters(self):
        schema = SchemaGenerator().get_schema(public=True)
        self.assertIn(self.url, schema["paths"])
        operation = schema["paths"][self.url]["get"]
        self.assertEqual({param["name"] for param in operation["parameters"]}, {
            "category", "make", "model", "generation", "zone", "ordering", "with_price", "page", "page_size",
        })
        self.assertEqual(set(operation["responses"]), {"200", "400", "404"})
        response = operation["responses"]["200"]["content"]["application/json"]["schema"]
        components = schema["components"]["schemas"]
        if "$ref" in response:
            response = components[response["$ref"].rsplit("/", 1)[-1]]
        self.assertEqual(set(response["required"]), {"count", "page", "pages", "results", "facets"})
        self.assertEqual(response["properties"]["results"]["items"], {"$ref": "#/components/schemas/Card"})
        self.assertEqual(components["Card"]["discriminator"], {
            "propertyName": "kind",
            "mapping": {
                "product": "#/components/schemas/ProductCard",
                "link": "#/components/schemas/LinkCard",
            },
        })
