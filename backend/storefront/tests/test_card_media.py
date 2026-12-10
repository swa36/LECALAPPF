"""Видео и файлы инструкций в карточках списков: окно просмотра фото как на странице товара."""
from uuid import uuid4

from django.core.files.base import ContentFile
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from catalog.models import CategoryDocument, NameAdditionalAttributes
from storefront.tests.factories import MediaMixin, category, link, product

RUTUBE = "https://rutube.ru/video/0123456789abcdef0123456789abcdef/"


class CardMediaTests(MediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.api = APIClient()
        self.root = category("Готовые лекала")
        self.root.video_instruction_url = RUTUBE
        self.root.save(update_fields=["video_instruction_url"])
        self.leaf = category("Экраны", parent=self.root)
        CategoryDocument.objects.create(category=self.root, file=ContentFile(b"%PDF", name="Инструкция.pdf"))

    def results(self, url, **params):
        response = self.api.get(url, params)
        self.assertEqual(response.status_code, 200)
        return response.json()["results"]

    def product_video(self, item, url):
        name, _ = NameAdditionalAttributes.objects.get_or_create(
            name_attribute="URL", defaults={"uuid_1C": uuid4(), "show_on_site": False},
        )
        item.additional_attributes.create(attribute_name=name, value_attribute=url)

    def test_category_cards_get_instruction_video_and_files(self):
        product("Плёнка на экран", category=self.leaf)

        [card] = self.results("/api/v1/products/", category=self.leaf.slug_path)

        self.assertEqual([video["title"] for video in card["videos"]], ["Инструкция по оклейке"])
        self.assertEqual([document["name"] for document in card["documents"]], ["Инструкция"])

    def test_product_video_goes_first(self):
        film = product("Плёнка на экран", category=self.leaf)
        self.product_video(film, "https://vkvideo.ru/video-1_2")

        [card] = self.results("/api/v1/products/", category=self.leaf.slug_path)

        self.assertEqual([video["title"] for video in card["videos"]], ["Видео", "Инструкция по оклейке"])

    def test_link_cards_get_the_same(self):
        link(product("Плёнка на экран", category=self.leaf))

        [card] = self.results("/api/v1/products/", make="aito", model="m5", generation="i")

        self.assertEqual(card["kind"], "link")
        self.assertEqual([document["name"] for document in card["documents"]], ["Инструкция"])
        self.assertEqual(len(card["videos"]), 1)

    def test_search_cards_get_the_same(self):
        product("Плёнка на экран Тестовая", category=self.leaf)

        [card] = self.results("/api/v1/search/", q="Тестовая")

        self.assertEqual([document["name"] for document in card["documents"]], ["Инструкция"])
        self.assertEqual(len(card["videos"]), 1)

    def test_card_without_category_or_instructions(self):
        product("Без раздела")
        other = category("Другое")
        product("Без инструкций", category=other)

        cards = self.results("/api/v1/products/")

        for card in cards:
            if card["name"] in ("Без раздела", "Без инструкций"):
                self.assertEqual((card["videos"], card["documents"]), ([], []))

    def test_query_count_does_not_grow_with_categories(self):
        sections = [category(f"Раздел {index}", parent=self.leaf) for index in range(6)]
        for index in range(24):
            film = product(f"Плёнка {index}", category=sections[index % 6], images=1)
            self.product_video(film, RUTUBE)

        with CaptureQueriesContext(connection) as queries:
            cards = self.results("/api/v1/products/", category=self.root.slug_path, page_size=24)

        self.assertEqual(len(cards), 24)
        self.assertTrue(all(card["documents"] for card in cards))
        # Базовый список — до 8 запросов, карточкам нужно ещё 3: предки, файлы, ссылки на видео.
        self.assertLessEqual(len(queries), 11, queries.captured_queries)
