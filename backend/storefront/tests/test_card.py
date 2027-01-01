from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from drf_spectacular.generators import SchemaGenerator
from rest_framework.test import APIClient

from catalog.models import NameAdditionalAttributes, Zone
from pages.models import SiteSettings
from storefront.og_image import og_image_url
from storefront.tests.factories import MediaMixin, category, link, product


class ProductDetailTests(MediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.api = APIClient()

    def detail(self, path):
        response = self.api.get(path)
        self.assertEqual(response.status_code, 200)
        return response.json()

    def attribute(self, item, name, value, show=False):
        attribute_name = NameAdditionalAttributes.objects.create(
            uuid_1C=uuid4(), name_attribute=name, show_on_site=show,
        )
        return item.additional_attributes.create(attribute_name=attribute_name, value_attribute=value)

    def test_product_without_links(self):
        root = category("Готовые лекала")
        leaf = category("Фары", parent=root)
        film = product("Рабочее наименование", category=leaf, price=Decimal("1250.50"))
        film.site_name_template = "Наименование для машины"
        film.stock = 5
        film.save(update_fields=["site_name_template", "stock"])
        film.zones.add(
            Zone.objects.create(uuid_1C=uuid4(), slug="rear", name="Фонари", order=2),
            Zone.objects.create(uuid_1C=uuid4(), slug="front", name="Фары", order=1),
        )
        path = f"/product/{film.slug}/"

        self.assertEqual(self.detail(f"/api/v1/products/{film.slug}/"), {
            "kind": "product", "slug": film.slug, "path": path, "name": film.name,
            "article": film.article_1C, "price": 1250.50, "description": "",
            "production_time": "В наличии", "images": [],
            "category": {"name": leaf.name, "path": f"/catalog/{leaf.slug_path}/"},
            "breadcrumbs": [
                {"name": root.name, "path": f"/catalog/{root.slug_path}/"},
                {"name": leaf.name, "path": f"/catalog/{leaf.slug_path}/"},
            ],
            "analytics_category": "Готовые лекала/Фары",
            "zones": [{"slug": "front", "name": "Фары"}, {"slug": "rear", "name": "Фонари"}],
            "attributes": [], "videos": [], "documents": [], "vehicles": [], "reviews": [], "vehicle": None,
            "cart_item": {"product": film.slug, "applicability": None},
            "seo": {"title": film.name, "description": film.name, "canonical": path, "noindex": False, "image": None},
        })

    def test_link_card_name_images_order(self):
        film = product("Рабочее наименование", price=0, images=2)
        fitment = link(film, site_name="Плёнка для AITO M5", images=2, generation_images=1)
        first = fitment.images.get(order=1)
        second = fitment.images.get(order=2)
        fitment.images.filter(pk=first.pk).update(order=3)
        film.images.update(main=False)
        other_photo = film.images.get(filename="1.png")
        main_photo = film.images.get(filename="2.png")
        film.images.filter(pk=main_photo.pk).update(main=True)
        film.images.create(image="", filename="empty.png")
        path = f"/cars/aito/m5/i/{film.slug}/"

        data = self.detail(f"/api/v1{path}")

        self.assertEqual(data["kind"], "link")
        self.assertEqual(data["slug"], film.slug)
        self.assertEqual(data["path"], path)
        self.assertEqual(data["name"], fitment.site_name)
        self.assertIsNone(data["price"])
        self.assertIsNone(data["category"])
        self.assertEqual(data["analytics_category"], "")
        self.assertEqual(data["images"], [
            {"url": image.image.url, "alt": fitment.site_name}
            for image in (second, first, main_photo, other_photo)
        ])
        self.assertEqual(data["vehicle"], {
            "make": {"name": "AITO", "path": "/cars/aito/"},
            "model": {"name": "M5", "path": "/cars/aito/m5/"},
            "generation": {"title": "I 2023-", "path": "/cars/aito/m5/i/"},
        })
        self.assertEqual(data["breadcrumbs"], [
            {"name": "AITO", "path": "/cars/aito/"},
            {"name": "M5", "path": "/cars/aito/m5/"},
            {"name": "I 2023-", "path": "/cars/aito/m5/i/"},
        ])
        self.assertEqual(data["seo"], {
            "title": fitment.site_name, "description": fitment.site_name, "canonical": path, "noindex": False,
            "image": og_image_url(first.image),
        })
        general = self.detail(f"/api/v1/products/{film.slug}/")
        self.assertEqual(general["images"], [
            {"url": image.image.url, "alt": film.name}
            for image in (main_photo, other_photo)
        ])

    def test_vehicle_meta_includes_name_before_shared_description(self):
        film = product("Film")
        film.description = "Shared description"
        film.save(update_fields=["description"])
        fitment = link(film)
        data = self.detail(f"/api/v1/cars/aito/m5/i/{film.slug}/")
        self.assertEqual(data["seo"]["description"], f"{fitment.site_name}. Shared description")

    def test_vehicle_meta_does_not_repeat_name_already_in_description(self):
        film = product("Film")
        fitment = link(film)
        film.description = f"{fitment.site_name.upper()} — комплект для двух фар"
        film.save(update_fields=["description"])
        data = self.detail(f"/api/v1/cars/aito/m5/i/{film.slug}/")
        self.assertEqual(data["seo"]["description"], film.description)

    def test_vehicle_meta_strips_redundant_lead_sentence_with_extra_word(self):
        film = product("Плёнка для оклейки стоек дверей Volvo XC90 (II)")
        film.description = (
            "Плёнка для оклейки стоек дверей автомобиля Volvo XC90 (II).\n"
            "Комплект вырезанных из полиуретановой плёнки деталей."
        )
        film.save(update_fields=["description"])
        link(film, site_name="Плёнка для оклейки стоек дверей Volvo XC90 (II)")
        data = self.detail(f"/api/v1/cars/aito/m5/i/{film.slug}/")
        self.assertEqual(
            data["seo"]["description"],
            "Плёнка для оклейки стоек дверей Volvo XC90 (II). "
            "Комплект вырезанных из полиуретановой плёнки деталей.",
        )

    def test_vehicle_meta_with_long_copy_is_cut_to_160_after_name(self):
        film = product("Film")
        film.description = " ".join(["Слово"] * 60)
        film.save(update_fields=["description"])
        fitment = link(film)
        description = self.detail(f"/api/v1/cars/aito/m5/i/{film.slug}/")["seo"]["description"]
        self.assertTrue(description.startswith(f"{fitment.site_name}. Слово"))
        self.assertLessEqual(len(description), 160)

    def test_variants_with_shared_copy_have_different_meta(self):
        copy = "Плёнка для оклейки порогов автомобиля. " + "Общий текст комплекта. " * 10
        descriptions = set()
        for name in ("Плёнка для порогов AITO M5 БЕЗ ПОДЪЁМА", "Плёнка для порогов AITO M5 С ПОДЪЁМОМ"):
            film = product(name)
            film.description = copy
            film.save(update_fields=["description"])
            description = self.detail(f"/api/v1/products/{film.slug}/")["seo"]["description"]
            self.assertTrue(description.startswith(f"{name}. Плёнка"), description)
            descriptions.add(description)
        self.assertEqual(len(descriptions), 2)

    def test_meta_has_no_line_breaks(self):
        film = product("Film")
        film.description = "First line.\n\nSecond   line."
        film.save(update_fields=["description"])
        data = self.detail(f"/api/v1/products/{film.slug}/")
        self.assertEqual(data["seo"]["description"], "Film. First line. Second line.")
        self.assertEqual(data["description"], film.description)

    def test_product_with_links_general_card_noindex(self):
        film = product("Плёнка")
        link(film)
        path = f"/cars/aito/m5/i/{film.slug}/"

        general = self.detail(f"/api/v1/products/{film.slug}/")["seo"]
        fitment = self.detail(f"/api/v1{path}")["seo"]

        self.assertIs(general.get("noindex"), True)
        self.assertEqual(general["canonical"], f"/product/{film.slug}/")
        self.assertIs(fitment.get("noindex"), False)
        self.assertEqual(fitment["canonical"], path)

    def test_matching_names_include_generation_in_title_h1_and_description(self):
        film = product("Плёнка")
        link(film)
        link(film, generation="II")
        first, second = [self.detail(f"/api/v1/cars/aito/m5/{slug}/{film.slug}/") for slug in ("i", "ii")]
        self.assertNotEqual(first["name"], second["name"])
        for field in ("title", "description"):
            self.assertNotEqual(first["seo"][field], second["seo"][field])

    def test_generations_of_one_model_share_the_earliest_canonical(self):
        film = product("Плёнка")
        link(film, generation="II", year_from=2025)
        link(film, generation="I", year_from=2020)
        for slug in ("i", "ii"):
            with self.subTest(generation=slug):
                data = self.detail(f"/api/v1/cars/aito/m5/{slug}/{film.slug}/")
                self.assertEqual(data["path"], f"/cars/aito/m5/{slug}/{film.slug}/")
                self.assertEqual(data["seo"]["canonical"], f"/cars/aito/m5/i/{film.slug}/")
                self.assertIs(data["seo"]["noindex"], False)

    def test_other_model_keeps_its_own_canonical(self):
        film = product("Плёнка")
        link(film, model="M5", year_from=2020)
        link(film, model="M7", year_from=2025)
        path = f"/cars/aito/m7/i/{film.slug}/"
        self.assertEqual(self.detail(f"/api/v1{path}")["seo"]["canonical"], path)

    def test_canonical_with_equal_years_is_the_first_generation(self):
        film = product("Плёнка")
        link(film, generation="Первое")
        link(film, generation="Второе")
        data = self.detail(f"/api/v1/cars/aito/m5/vtoroe/{film.slug}/")
        self.assertEqual(data["seo"]["canonical"], f"/cars/aito/m5/pervoe/{film.slug}/")

    def test_cart_item_preserves_the_selected_link(self):
        film = product("Плёнка")
        first = link(film)
        second = link(film, generation="II")
        for path, applicability in (
            (f"/products/{film.slug}/", None),
            (f"/cars/aito/m5/i/{film.slug}/", first.pk),
            (f"/cars/aito/m5/ii/{film.slug}/", second.pk),
        ):
            with self.subTest(path=path):
                self.assertEqual(
                    self.detail(f"/api/v1{path}")["cart_item"],
                    {"product": film.slug, "applicability": applicability},
                )

    def test_analytics_category_is_catalog_path_for_product_and_link(self):
        root = category("Готовые лекала")
        leaf = category("Фары/фонари", parent=category("Лекала оптики", parent=root))
        film = product("Плёнка", category=leaf)
        link(film)

        for path in (f"/products/{film.slug}/", f"/cars/aito/m5/i/{film.slug}/"):
            with self.subTest(path=path):
                data = self.detail(f"/api/v1{path}")
                self.assertEqual(data["analytics_category"], "Готовые лекала/Лекала оптики/Фары-фонари")

    def test_analytics_category_keeps_five_top_levels(self):
        leaf = None
        for index in range(7):
            leaf = category(f"Раздел {index}", parent=leaf)
        film = product("Плёнка", category=leaf)

        data = self.detail(f"/api/v1/products/{film.slug}/")

        self.assertEqual(data["analytics_category"], "Раздел 0/Раздел 1/Раздел 2/Раздел 3/Раздел 4")

    def test_product_without_links_indexable(self):
        film = product("Плёнка")

        seo = self.detail(f"/api/v1/products/{film.slug}/")["seo"]

        self.assertIs(seo.get("noindex"), False)
        self.assertEqual(seo["canonical"], f"/product/{film.slug}/")

    def test_vehicles_list_all_links(self):
        film = product("Плёнка")
        link(film, make="Geely", model="Monjaro")
        link(film, model="M7")
        link(film)
        link(film, generation="II", year_from=2025)
        link(film, generation="Другая", year_from=2025)
        link(product("Другой товар"), model="M9")

        for path in (f"/products/{film.slug}/", f"/cars/aito/m5/i/{film.slug}/"):
            with self.subTest(path=path):
                self.assertEqual(self.detail(f"/api/v1{path}")["vehicles"], [
                    {"title": "AITO M5 II 2025-", "path": "/cars/aito/m5/ii/"},
                    {"title": "AITO M5 Другая 2025-", "path": "/cars/aito/m5/drugaya/"},
                    {"title": "AITO M5 I 2023-", "path": "/cars/aito/m5/i/"},
                    {"title": "AITO M7 I 2023-", "path": "/cars/aito/m7/i/"},
                    {"title": "Geely Monjaro I 2023-", "path": "/cars/geely/monjaro/i/"},
                ])

    def test_attributes_whitelist_and_trim(self):
        film = product("Плёнка")
        self.attribute(film, "Место установки", "Спереди\t\t", show=True)
        self.attribute(film, "Комплектация", " \tЛевая и правая\t ", show=True)
        self.attribute(film, "Вес брутто", "100 г")
        self.attribute(film, "Цвет", " \t ", show=True)
        film.additional_attributes.create(attribute_name=None, value_attribute="Без атрибута")

        data = self.detail(f"/api/v1/products/{film.slug}/")

        self.assertEqual(data["attributes"], [
            {"name": "Место установки", "value": "Спереди"},
            {"name": "Комплектация", "value": "Левая и правая"},
        ])

    def test_videos_product_link_then_nearest_category_instruction(self):
        root = category("Готовые лекала")
        section = category("Фары", parent=root)
        brand = category("AUDI", parent=section)
        section.video_instruction_url = "https://disk.yandex.ru/i/section"
        section.save(update_fields=["video_instruction_url"])
        root.video_instruction_url = "https://rutube.ru/video/fc3248ca03890261c46b7a94363d6f69/"
        root.save(update_fields=["video_instruction_url"])
        film = product("Плёнка", category=brand)
        self.attribute(film, "URL", " 	 ")
        video = self.attribute(film, "URL", " https://youtu.be/G8xaI99OW4Y	")
        self.attribute(film, "URL", "https://dzen.ru/video/watch/676941de2711b2340f07ad43")
        url = f"/api/v1/products/{film.slug}/"
        instruction_link = {
            "kind": "link", "title": "Инструкция по оклейке", "provider": "Яндекс Диск",
            "url": "https://disk.yandex.ru/i/section", "src": None,
        }

        data = self.detail(url)
        self.assertEqual(data["videos"], [
            {"kind": "embed", "title": "Видео", "provider": "YouTube", "url": "https://youtu.be/G8xaI99OW4Y",
             "src": "https://www.youtube-nocookie.com/embed/G8xaI99OW4Y"},
            instruction_link,
        ])
        self.assertEqual(data["attributes"], [])

        film.additional_attributes.filter(attribute_name=video.attribute_name).update(value_attribute=" ")
        self.assertEqual(self.detail(url)["videos"][0]["provider"], "Дзен")

        videos = Path(settings.MEDIA_ROOT, "video")
        videos.mkdir()
        (videos / "lekala_far.mov").write_bytes(b"mov")
        section.file = "media/video/lekala_far.mov"
        section.save(update_fields=["file"])
        film.additional_attributes.all().delete()
        self.assertEqual(self.detail(url)["videos"], [{
            "kind": "file", "title": "Инструкция по оклейке", "provider": "",
            "url": "/media/video/lekala_far.mov", "src": "/media/video/lekala_far.mov",
        }])
        (videos / "lekala_far.mp4").write_bytes(b"mp4")
        self.assertEqual(self.detail(url)["videos"][0]["src"], "/media/video/lekala_far.mp4")

        (videos / "lekala_far.mov").unlink()
        (videos / "lekala_far.mp4").unlink()
        self.assertEqual(self.detail(url)["videos"], [instruction_link])
        section.video_instruction_url = ""
        section.save(update_fields=["video_instruction_url"])
        self.assertEqual(self.detail(url)["videos"][0]["provider"], "Rutube")
        root.video_instruction_url = ""
        root.save(update_fields=["video_instruction_url"])
        self.assertEqual(self.detail(url)["videos"], [])

    def test_production_time_from_settings(self):
        film = product("Плёнка")
        link(film)
        SiteSettings.objects.create(production_time="2–3 рабочих дня")

        for path in (f"/products/{film.slug}/", f"/cars/aito/m5/i/{film.slug}/"):
            with self.subTest(path=path):
                self.assertEqual(self.detail(f"/api/v1{path}")["production_time"], "2–3 рабочих дня")

    def test_archived_product_gone(self):
        film = product("Плёнка", archive=True)
        link(film)

        self.assert_gone(film)

    def test_hidden_category_product_gone(self):
        hidden = category("Удалено(архив)", show=False)
        child = category("Фары", parent=hidden)
        for section in (hidden, child):
            with self.subTest(category=section.name):
                film = product("Плёнка", category=section)
                link(film)

                self.assert_gone(film)

    def assert_gone(self, film):
        for path in (f"/products/{film.slug}/", f"/cars/aito/m5/i/{film.slug}/", f"/cars/unknown/m5/i/{film.slug}/"):
            with self.subTest(path=path):
                response = self.api.get(f"/api/v1{path}")
                self.assertEqual(response.status_code, 410)
                self.assertEqual(response.json(), {"detail": "Товар снят с продажи"})

    def test_removed_link_404_points_to_product(self):
        film = product("Плёнка")
        link(film).delete()
        link(film, make="Geely")
        link(product("Другой товар"))

        for car in ("aito/m5/i", "unknown/m5/i", "aito/unknown/i", "aito/m5/unknown"):
            with self.subTest(car=car):
                response = self.api.get(f"/api/v1/cars/{car}/{film.slug}/")
                self.assertEqual(response.status_code, 404)
                self.assertEqual(response.headers["Content-Type"], "application/json")
                self.assertEqual(response.json(), {"detail": "Не найдено", "product_path": f"/product/{film.slug}/"})

    def test_unknown_product_404(self):
        link(product("Плёнка"))
        for path in ("/products/unknown/", "/cars/aito/m5/i/unknown/"):
            with self.subTest(path=path):
                response = self.api.get(f"/api/v1{path}")
                self.assertEqual(response.status_code, 404)
                self.assertEqual(response.headers["Content-Type"], "application/json")
                self.assertEqual(set(response.json()), {"detail"})

    def test_seo_description_ends_at_word_boundary(self):
        film = product("Плёнка", price=None)
        url = f"/api/v1/products/{film.slug}/"
        prefix = "Плёнка " + ("Текст " * 25).strip()
        for description, expected in (
            (prefix + " описание", prefix),
            ("Плёнка" + "а" * 154 + " конец", "Плёнка" + "а" * 154),
            ("Плёнка" + "а" * 155, "Плёнка" + "а" * 154),
            (" \t ", film.name),
        ):
            with self.subTest(description=description):
                film.description = description
                film.save(update_fields=["description"])

                data = self.detail(url)

                self.assertEqual(data["description"], description)
                self.assertIsNone(data["price"])
                self.assertEqual(data["seo"]["description"], expected)

    def test_card_query_count(self):
        leaf = category("Каталог")
        for index in range(13):
            leaf = category(f"Раздел {index}", parent=leaf)
        film = product("Плёнка", category=leaf, images=3)
        for index in range(16):
            self.attribute(film, f"Атрибут {index}", str(index), show=True)
            link(film, model=f"M{index}", images=2)

        for path in (f"/products/{film.slug}/", f"/cars/aito/m0/i/{film.slug}/"):
            with self.subTest(path=path):
                SiteSettings.objects.all().delete()
                with CaptureQueriesContext(connection) as queries:
                    data = self.detail(f"/api/v1{path}")
                self.assertEqual(len(data["vehicles"]), 16)
                self.assertEqual(len(data["attributes"]), 16)
                # +1 запрос — файлы инструкций разделов (один на любую глубину дерева).
                self.assertLessEqual(len(queries), 15)

    def test_detail_errors_in_schema(self):
        schema = SchemaGenerator().get_schema(public=True)
        for path in (
            "/api/v1/products/{slug}/",
            "/api/v1/cars/{make}/{model}/{generation}/{product_slug}/",
        ):
            with self.subTest(path=path):
                self.assertIn(path, schema["paths"])
                responses = schema["paths"][path]["get"]["responses"]
                self.assertEqual(set(responses), {"200", "404", "410"})
                component = responses["404"]["content"]["application/json"]["schema"]["$ref"].rsplit("/", 1)[-1]
                fields = schema["components"]["schemas"][component]["properties"]
                self.assertIn("detail", fields)
                self.assertEqual("product_path" in fields, "/cars/" in path)
