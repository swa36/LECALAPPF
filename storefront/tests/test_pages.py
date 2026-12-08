from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from pages.models import SiteSettings, StaticPage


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
            },
        })

    def test_unpublished_page_404(self):
        StaticPage.objects.create(slug="draft", title="Черновик", is_published=False)

        response = APIClient().get("/api/v1/pages/draft/")

        self.assertEqual(response.status_code, 404)

    @override_settings(DEBUG=True)
    def test_schema_describes_page_not_found(self):
        response = APIClient().get("/api/v1/schema/")

        self.assertEqual(response.status_code, 200)
        responses = response.json()["paths"]["/api/v1/pages/{slug}/"]["get"]["responses"]
        self.assertIn("404", responses)

    def test_menu_lists_only_menu_pages_in_order(self):
        StaticPage.objects.create(slug="payment", title="Оплата", show_in_menu=True, menu_order=10)
        StaticPage.objects.create(slug="delivery", title="Доставка", show_in_menu=True, menu_order=10)
        StaticPage.objects.create(slug="about", title="Компания", show_in_menu=True, menu_order=20)
        StaticPage.objects.create(slug="other", title="Вне меню", menu_order=1)
        StaticPage.objects.create(
            slug="draft", title="Черновик", show_in_menu=True, is_published=False, menu_order=1,
        )

        response = APIClient().get("/api/v1/pages/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [
            {"slug": "delivery", "title": "Доставка", "path": "/info/delivery/"},
            {"slug": "payment", "title": "Оплата", "path": "/info/payment/"},
            {"slug": "about", "title": "Компания", "path": "/info/about/"},
        ])


class SiteSettingsTests(TestCase):
    def test_site_settings_singleton(self):
        settings = SiteSettings.load()
        self.assertEqual(settings.pk, 1)
        self.assertEqual(settings.production_time, "Изготавливаем под заказ")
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
