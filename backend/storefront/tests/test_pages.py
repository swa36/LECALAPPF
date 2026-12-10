from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APIClient

from pages.models import Banner, SiteSettings, StaticPage
from storefront.paths import page_path
from storefront.tests.factories import category, link, product


class InitialPageTests(TestCase):
    menu_pages = (
        ("delivery", "Доставка и возврат", 10),
        ("payment", "Заказ и оплата", 20),
        ("wholesale", "Оптовикам", 30),
        ("about", "О компании", 40),
        ("contact", "Контакты", 50),
    )
    legal_pages = (
        ("rules", "Договор-оферта", 100),
        ("policy", "Политика в отношении обработки персональных данных", 100),
    )

    def test_page_paths(self):
        self.assertEqual(page_path(SimpleNamespace(slug="delivery")), "/delivery/")
        self.assertEqual(page_path(SimpleNamespace(slug="foo")), "/info/foo/")

    def test_migration_creates_published_pages_with_clean_content(self):
        client = APIClient()
        for slug, title, order in self.menu_pages + self.legal_pages:
            with self.subTest(slug=slug):
                page = StaticPage.objects.get(slug=slug)
                self.assertEqual(page.title, title)
                self.assertEqual(page.menu_order, order)
                self.assertTrue(page.is_published)
                self.assertEqual(page.show_in_menu, slug not in {"rules", "policy"})
                self.assertTrue(page.content.strip())
                # ApiShip как получатель данных о доставке назван только в политике ПДн.
                forbidden = ("jootoon", "доводчик", "<script", "под заказ") + (() if slug == "policy" else ("apiship",))
                for forbidden in forbidden:
                    self.assertNotIn(forbidden, page.content.lower())
                self.assertNotIn("под заказ", page.meta_description.lower())
                if slug in {"rules", "policy"}:
                    self.assertIn("Прокопов", page.content)
                    self.assertIn("402916149469", page.content)

                response = client.get(f"/api/v1/pages/{slug}/")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["seo"]["canonical"], f"/{slug}/")

    def test_menu_lists_initial_pages_in_order(self):
        response = APIClient().get("/api/v1/pages/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [
            {"slug": slug, "title": title, "path": f"/{slug}/"}
            for slug, title, _ in self.menu_pages
        ])

    def test_sitemap_uses_top_level_paths(self):
        response = APIClient().get("/api/v1/sitemap/")

        self.assertEqual(response.status_code, 200)
        paths = response.json()["pages"]
        for slug, _, _ in self.menu_pages + self.legal_pages:
            with self.subTest(slug=slug):
                self.assertIn(f"/{slug}/", paths)
                self.assertNotIn(f"/info/{slug}/", paths)


class StaticPageTests(TestCase):
    def test_page_detail(self):
        StaticPage.objects.create(
            slug="dostavka",
            title="Доставка",
            content="<p>Отправляем по России.</p>",
            meta_description="Условия доставки",
        )

        response = APIClient().get("/api/v1/pages/dostavka/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "slug": "dostavka",
            "title": "Доставка",
            "content": "<p>Отправляем по России.</p>",
            "seo": {
                "title": "Доставка",
                "description": "Условия доставки",
                "canonical": "/info/dostavka/",
                "noindex": False,
                "image": None,
            },
        })

    def test_unpublished_page_404(self):
        StaticPage.objects.create(slug="draft", title="Черновик", is_published=False)

        response = APIClient().get("/api/v1/pages/draft/")

        self.assertEqual(response.status_code, 404)

    def test_page_html_is_sanitized_for_info_and_home(self):
        content = (
            '<p class="custom" onclick="alert(1)">Текст</p>'
            '<script>alert(2)</script>'
            '<a href="javascript:alert(3)">Ссылка</a>'
            '<a href="/catalog/">Каталог</a>'
        )
        for slug in ("dostavka", "home"):
            with self.subTest(slug=slug):
                StaticPage.objects.create(slug=slug, title="Страница", content=content)
                response = APIClient().get(f"/api/v1/pages/{slug}/")
                self.assertEqual(response.status_code, 200)
                html = response.json()["content"]
                for forbidden in ("<script", "alert(", "onclick", "javascript:", 'class="custom"'):
                    self.assertNotIn(forbidden, html)
                self.assertIn("<p>Текст</p>", html)
                self.assertIn('href="/catalog/"', html)

    @override_settings(DEBUG=True)
    def test_schema_describes_page_not_found(self):
        response = APIClient().get("/api/v1/schema/")

        self.assertEqual(response.status_code, 200)
        responses = response.json()["paths"]["/api/v1/pages/{slug}/"]["get"]["responses"]
        self.assertIn("404", responses)

    def test_menu_lists_only_menu_pages_in_order(self):
        StaticPage.objects.update(show_in_menu=False)
        StaticPage.objects.create(slug="oplata", title="Оплата", show_in_menu=True, menu_order=10)
        StaticPage.objects.create(slug="dostavka", title="Доставка", show_in_menu=True, menu_order=10)
        StaticPage.objects.create(slug="company", title="Компания", show_in_menu=True, menu_order=20)
        StaticPage.objects.create(slug="other", title="Вне меню", menu_order=1)
        StaticPage.objects.create(
            slug="draft", title="Черновик", show_in_menu=True, is_published=False, menu_order=1,
        )

        response = APIClient().get("/api/v1/pages/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [
            {"slug": "dostavka", "title": "Доставка", "path": "/info/dostavka/"},
            {"slug": "oplata", "title": "Оплата", "path": "/info/oplata/"},
            {"slug": "company", "title": "Компания", "path": "/info/company/"},
        ])


class HomeAndSitemapTests(TestCase):
    def test_home_banners_and_makes(self):
        Banner.objects.create(title="Каталог", image="pages/banners/catalog.webp", link="/catalog/", order=20)
        Banner.objects.create(title="Подбор", subtitle="По марке", image="pages/banners/cars.webp", order=10)
        Banner.objects.create(title="Оплата", image="pages/banners/payment.webp", link="/info/pay/", order=10)
        Banner.objects.create(title="Черновик", image="pages/banners/draft.webp", order=1, is_active=False)
        link(product("Пленка на фары"), make="AITO")
        fitment = link(product("Пленка на пороги"), make="Chery", model="Tiggo")
        make = fitment.generation.car_model.make
        make.sort_order = 1
        make.logo = "vehicles/makes/chery.webp"
        make.save(update_fields=["sort_order", "logo"])
        link(product("Архив", archive=True), make="Lada")
        client = APIClient()

        response = client.get("/api/v1/home/")

        self.assertEqual(response.status_code, 200)
        makes = client.get("/api/v1/cars/").json()
        self.assertEqual([make["name"] for make in makes], ["Chery", "AITO"])
        self.assertEqual(response.json(), {
            "banners": [
                {"title": "Подбор", "subtitle": "По марке", "image": "/media/pages/banners/cars.webp", "link": None},
                {"title": "Оплата", "subtitle": "", "image": "/media/pages/banners/payment.webp",
                 "link": "/info/pay/"},
                {"title": "Каталог", "subtitle": "", "image": "/media/pages/banners/catalog.webp", "link": "/catalog/"},
            ],
            "makes": makes,
        })

    @override_settings(DEBUG=True)
    def test_schema_describes_relative_banner_image(self):
        response = APIClient().get("/api/v1/schema/")

        self.assertEqual(response.status_code, 200)
        banner = response.json()["components"]["schemas"]["Banner"]
        image = banner["properties"]["image"]
        self.assertEqual(image["type"], "string")
        self.assertNotIn("format", image)
        self.assertTrue(image["nullable"])
        self.assertTrue(banner["properties"]["link"]["nullable"])
        self.assertCountEqual(banner["required"], ["title", "subtitle", "image", "link"])

    def test_banner_links_use_same_validation_in_model_and_api(self):
        cases = (
            ("/catalog/", True),
            ("http://example.test/offer", True),
            ("https://example.test/offer", True),
            ("", False),
            ("catalog/", False),
            ("//example.test/offer", False),
            ("/" + chr(92) + "example.test", False),
            ("/\t/example.test/offer", False),
            ("https://", False),
            ("javascript:alert(1)", False),
        )
        for index, (url, allowed) in enumerate(cases):
            with self.subTest(url=url):
                banner = Banner(title=str(index), image="pages/banners/offer.webp", link=url, order=index)
                if allowed or not url:
                    banner.clean()
                else:
                    with self.assertRaises(ValidationError) as error:
                        banner.clean()
                    self.assertIn("link", error.exception.message_dict)
                banner.save()

        response = APIClient().get("/api/v1/home/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [banner["link"] for banner in response.json()["banners"]],
            [url if allowed else None for url, allowed in cases],
        )

    def test_sitemap_contains_visible_only(self):
        root = category("Kits")
        lamps = category("Lamps", parent=root)
        category("Empty", parent=root)
        archived_category = category("Archived")
        hidden = category("Hidden", parent=root, show=False)
        hidden_child = category("Child", parent=hidden)
        link(product("Front", lamps, price=None))
        link(product("Rear", lamps, price=None))
        product("Screen", price=None)
        archived = product("Old", archived_category, price=None, archive=True)
        link(archived, make="Lada")
        link(archived, generation="II")
        link(product("Hidden item", hidden_child, price=None), model="M7")
        StaticPage.objects.update(is_published=False)
        StaticPage.objects.create(slug="dostavka", title="Доставка", show_in_menu=False)
        StaticPage.objects.create(slug="home", title="О магазине", content="<p>О магазине</p>")
        StaticPage.objects.create(slug="draft", title="Черновик", is_published=False)

        response = APIClient().get("/api/v1/sitemap/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "categories": ["/catalog/kits/", "/catalog/kits/lamps/"],
            "cars": ["/cars/aito/", "/cars/aito/m5/", "/cars/aito/m5/i/"],
            "products": ["/product/screen/"],
            "links": ["/cars/aito/m5/i/front/", "/cars/aito/m5/i/rear/"],
            "pages": ["/info/dostavka/"],
        })

    def test_sitemap_query_count(self):
        lamps = category("Lamps")
        client = APIClient()
        for first, count in ((0, 1), (1, 25)):
            with self.subTest(count=count):
                for index in range(first, count):
                    link(product(f"Item {index}", lamps, price=None))

                with CaptureQueriesContext(connection) as queries:
                    response = client.get("/api/v1/sitemap/")

                self.assertEqual(response.status_code, 200)
                self.assertEqual(len(response.json()["links"]), count)
                self.assertLessEqual(len(queries), 10, queries.captured_queries)

    def test_sitemap_products_only_without_links(self):
        linked = product("Фары")
        link(linked)
        link(linked, model="M7")
        standalone = product("Экран")
        product("Архив", archive=True)
        product("Скрытый", category=category("Скрытая категория", show=False))

        response = APIClient().get("/api/v1/sitemap/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["products"], [f"/product/{standalone.slug}/"])
        self.assertEqual(response.json()["links"], [
            f"/cars/aito/m5/i/{linked.slug}/",
            f"/cars/aito/m7/i/{linked.slug}/",
        ])


class SiteSettingsTests(TestCase):
    def test_site_settings_singleton(self):
        settings = SiteSettings.load()
        self.assertEqual(settings.pk, 1)
        self.assertEqual(settings.production_time, "В наличии")
        settings.production_time = "Три рабочих дня"
        settings.save(update_fields=["production_time"])

        self.assertEqual(SiteSettings.load().production_time, "Три рабочих дня")
        self.assertEqual(SiteSettings.objects.count(), 1)

    def test_site_settings_admin_allows_first_add_and_forbids_second_add_and_delete(self):
        admin = get_user_model().objects.create_superuser(username="admin", password="test-password")
        self.client.force_login(admin)
        add_url = reverse("admin:pages_sitesettings_add")
        delete_url = reverse("admin:pages_sitesettings_delete", args=[1])

        response = self.client.post(add_url, {"production_time": "Три рабочих дня"})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(SiteSettings.objects.get(pk=1).production_time, "Три рабочих дня")
        self.assertEqual(self.client.post(add_url, {"production_time": "Четыре дня"}).status_code, 403)
        self.assertEqual(self.client.post(delete_url, {"post": "yes"}).status_code, 403)
        self.assertEqual(SiteSettings.objects.count(), 1)
        self.assertEqual(SiteSettings.load().production_time, "Три рабочих дня")
