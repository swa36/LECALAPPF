from urllib.parse import parse_qs, urlsplit

from django.conf import settings
from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from drf_spectacular.generators import SchemaGenerator
from rest_framework.test import APIClient

from shop.models import Customer
from storefront.tests.factories import MediaMixin, category, link, product


CART_URL = "/api/v1/cart/"
ITEMS_URL = CART_URL + "items/"
ACCOUNT_URL = "/api/v1/account/"
PASSWORD = "violin&crimson#7304"


@override_settings(
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
)
class CartApiTests(MediaMixin, TestCase):
    client_class = APIClient

    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)
        self.product = product("Лекало бампера", price="1200.25")

    def add_item(self, item=None, *, client=None, **data):
        return (client or self.client).post(
            ITEMS_URL, {"product": (item or self.product).slug, **data}, format="json",
        )

    def added_item(self):
        response = self.add_item()
        self.assertEqual(response.status_code, 200)
        return response.json()["items"][0]

    def test_empty_guest_cart_does_not_start_session(self):
        response = self.client.get(CART_URL)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"items": [], "total": 0, "count": 0})
        self.assertNotIn(settings.SESSION_COOKIE_NAME, response.cookies)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertIn("Cookie", response.headers["Vary"])

    def test_guest_add_starts_session_even_with_zero_stock_and_ignores_client_price(self):
        self.assertEqual(self.product.stock, 0)
        response = self.add_item(unit_price=1, total=1)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cookies[settings.SESSION_COOKIE_NAME]["httponly"])
        cart = response.json()
        self.assertEqual(cart, {
            "items": [{
                "id": cart["items"][0]["id"],
                "product_slug": self.product.slug,
                "applicability_id": None,
                "name": "Лекало бампера",
                "article": self.product.article_1C,
                "image": None,
                "path": f"/product/{self.product.slug}/",
                "analytics_category": "",
                "unit_price": 1200.25,
                "quantity": 1,
                "line_total": 1200.25,
                "available": True,
            }],
            "total": 1200.25,
            "count": 1,
        })
        self.assertEqual(self.client.get(CART_URL).json(), cart)

    def test_items_carry_catalog_path_for_metrika_in_one_query(self):
        root = category("Готовые лекала")
        optics = category("Лекала оптики", parent=root)
        films = [
            product("Фары", category=category("Фары", parent=optics)),
            product("Пороги", category=category("Пороги", parent=root)),
            product("Пороги 2", category=root),
        ]
        self.add_item(films[0])
        with CaptureQueriesContext(connection) as one:
            self.client.get(CART_URL)
        for film in films[1:]:
            self.add_item(film)

        with CaptureQueriesContext(connection) as three:
            cart = self.client.get(CART_URL).json()

        self.assertEqual([item["analytics_category"] for item in cart["items"]], [
            "Готовые лекала/Лекала оптики/Фары", "Готовые лекала/Пороги", "Готовые лекала",
        ])
        self.assertEqual(len(three), len(one))

    def test_repeated_add_increments_quantity_in_the_same_row(self):
        item = self.added_item()
        response = self.add_item()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "items": [{**item, "quantity": 2, "line_total": 2400.50}],
            "total": 2400.50,
            "count": 2,
        })

    def test_add_and_patch_reject_quantities_outside_range(self):
        item_id = self.added_item()["id"]
        for invalid in (0, 100, 1.5, None):
            with self.subTest(quantity=invalid):
                response = self.add_item(quantity=invalid)
                self.assertEqual(response.status_code, 400)
                self.assertIn("quantity", response.json())
                response = self.client.patch(f"{ITEMS_URL}{item_id}/", {"quantity": invalid}, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertIn("quantity", response.json())
        response = self.client.patch(f"{ITEMS_URL}{item_id}/", {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("quantity", response.json())
        self.assertEqual(self.client.get(CART_URL).json()["count"], 1)

    def test_add_caps_cumulative_quantity_at_99(self):
        self.assertEqual(self.add_item(quantity=98).status_code, 200)
        response = self.add_item(quantity=2)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"][0]["quantity"], 99)

    def test_patch_sets_quantity_and_delete_returns_empty_cart(self):
        item_id = self.added_item()["id"]
        url = f"{ITEMS_URL}{item_id}/"
        response = self.client.patch(url, {"quantity": 4}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"][0]["quantity"], 4)
        self.assertEqual(response.json()["total"], 4801)
        response = self.client.delete(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"items": [], "total": 0, "count": 0})

    def test_link_has_storefront_name_path_and_image_and_its_own_row(self):
        item = product("Лекало двери", images=1)
        fitment = link(item, site_name="Лекало двери для AITO M5", images=1)
        fallback_fitment = link(item, model="M7")
        self.assertEqual(self.add_item(item).status_code, 200)
        self.assertEqual(self.add_item(item, applicability=fitment.pk).status_code, 200)
        response = self.add_item(item, applicability=fallback_fitment.pk)
        self.assertEqual(response.status_code, 200)
        generic, fitted, fallback = response.json()["items"]
        self.assertIsNone(generic["applicability_id"])
        self.assertEqual(fitted["applicability_id"], fitment.pk)
        self.assertEqual(fitted["name"], "Лекало двери для AITO M5")
        self.assertEqual(fitted["path"], f"/cars/aito/m5/i/{item.slug}/")
        self.assertEqual(fitted["image"], fitment.images.get().image.url)
        self.assertEqual(fallback["image"], item.images.get().image.url)
        self.assertEqual(response.json()["count"], 3)

    def test_add_rejects_unknown_product_or_unrelated_link(self):
        response = self.client.post(ITEMS_URL, {"product": "missing"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("product", response.json())
        fitment = link(product("Другое лекало"))
        for applicability in (fitment.pk, fitment.pk + 1):
            with self.subTest(applicability=applicability):
                response = self.add_item(applicability=applicability)
                self.assertEqual(response.status_code, 400)
                self.assertIn("applicability", response.json())
        self.assertNotIn(settings.SESSION_COOKIE_NAME, self.client.cookies)

    def test_price_follows_customer_type_and_falls_back_to_retail(self):
        user = User.objects.create_user(username="buyer@example.ru")
        customer = Customer.objects.create(user=user, type_price="wholesale_price")
        self.product.prices.wholesale_price = "750.05"
        self.product.prices.save()
        self.client.force_login(user)
        response = self.add_item(quantity=2)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"][0]["unit_price"], 750.05)
        self.assertEqual(response.json()["total"], 1500.10)
        customer.type_price = "wholesale_price_2"
        customer.save(update_fields=["type_price"])
        response = self.client.get(CART_URL)
        self.assertEqual(response.json()["items"][0]["unit_price"], 1200.25)
        self.assertEqual(response.json()["total"], 2400.50)

    def test_archived_and_hidden_items_remain_visible_in_cart_but_do_not_total(self):
        parent = category("Кузов")
        hidden = product("Лекало крыла", category(parent=parent, name="Крылья"), price=900)
        fitment = link(hidden)
        self.assertEqual(self.add_item(quantity=2).status_code, 200)
        self.assertEqual(self.add_item(hidden, applicability=fitment.pk).status_code, 200)
        self.assertEqual(self.add_item(product("Активное лекало", price=500)).status_code, 200)
        self.product.is_archive = True
        self.product.save(update_fields=["is_archive"])
        parent.show_on_site = False
        parent.save(update_fields=["show_on_site"])

        response = self.client.get(CART_URL)
        self.assertEqual(response.status_code, 200)
        cart = response.json()
        self.assertEqual([item["available"] for item in cart["items"]], [False, False, True])
        self.assertEqual([item["line_total"] for item in cart["items"]], [0, 0, 500])
        self.assertEqual(cart["total"], 500)
        self.assertEqual(cart["count"], 4)
        self.assertEqual(self.add_item().status_code, 400)
        self.assertEqual(self.add_item(hidden, applicability=fitment.pk).status_code, 400)

    def test_without_positive_price_item_cannot_be_added_or_included_in_total(self):
        for price in (None, 0, -100):
            with self.subTest(price=price):
                self.assertEqual(self.add_item(product("Лекало без цены", price=price)).status_code, 400)
        self.assertEqual(self.add_item().status_code, 200)
        self.product.prices.delete()
        cart = self.client.get(CART_URL).json()
        self.assertFalse(cart["items"][0]["available"])
        self.assertEqual(cart["items"][0]["unit_price"], 0)
        self.assertEqual(cart["total"], 0)

    def test_link_moved_to_another_product_does_not_change_item_or_total(self):
        fitment = link(self.product)
        self.assertEqual(self.add_item(applicability=fitment.pk).status_code, 200)
        fitment.product = product("Другое лекало", price=2000)
        fitment.save(update_fields=["product"])

        cart = self.client.get(CART_URL).json()
        item = cart["items"][0]
        self.assertFalse(item["available"])
        self.assertEqual(item["product_slug"], self.product.slug)
        self.assertEqual(item["name"], "Лекало бампера")
        self.assertEqual(item["path"], f"/product/{self.product.slug}/")
        self.assertEqual(cart["total"], 0)

    def test_foreign_item_cannot_be_patched_or_deleted(self):
        item_id = self.added_item()["id"]
        stranger = APIClient()
        self.assertEqual(self.add_item(client=stranger).status_code, 200)
        url = f"{ITEMS_URL}{item_id}/"
        for response in (stranger.patch(url, {"quantity": 50}, format="json"), stranger.delete(url)):
            self.assertEqual(response.status_code, 404)
            self.assertEqual(response.json(), {"detail": "Позиция корзины не найдена."})
        self.assertEqual(self.client.get(CART_URL).json()["count"], 1)

    def test_login_merges_guest_and_account_carts_and_caps_duplicate_quantity(self):
        email = "buyer@example.ru"
        user = User.objects.create_user(username=email, email=email, password=PASSWORD)
        account_client = APIClient()
        account_client.force_login(user)
        self.assertEqual(self.add_item(client=account_client, quantity=98).status_code, 200)
        self.assertEqual(self.add_item(quantity=3).status_code, 200)
        fitment = link(self.product)
        self.assertEqual(self.add_item(applicability=fitment.pk, quantity=2).status_code, 200)
        guest_cookie = self.client.cookies[settings.SESSION_COOKIE_NAME].value
        response = self.client.post(ACCOUNT_URL + "login/", {"email": email, "password": PASSWORD}, format="json")
        self.assertEqual(response.status_code, 200)
        cart = self.client.get(CART_URL).json()
        self.assertEqual([(item["applicability_id"], item["quantity"]) for item in cart["items"]], [
            (None, 99), (fitment.pk, 2),
        ])
        self.assertEqual(account_client.get(CART_URL).json(), cart)
        self.assertNotIn("cart_token", self.client.session)
        previous_guest = APIClient()
        previous_guest.cookies[settings.SESSION_COOKIE_NAME] = guest_cookie
        self.assertEqual(previous_guest.get(CART_URL).json()["count"], 0)
        self.assertEqual(self.client.post(ACCOUNT_URL + "logout/").status_code, 204)
        self.assertEqual(self.client.get(CART_URL).json()["count"], 0)

    def test_registration_merges_guest_cart(self):
        self.assertEqual(self.add_item(quantity=2).status_code, 200)
        response = self.client.post(ACCOUNT_URL + "register/", {
            "email": "new-buyer@example.ru", "password": PASSWORD,
            "first_name": "Иван", "last_name": "Иванов", "phone": "+79001234567",
            "personal_data_consent": True,
        }, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertNotIn("cart_token", self.client.session)
        account_client = APIClient()
        account_client.force_login(User.objects.get(username="new-buyer@example.ru"))
        self.assertEqual(account_client.get(CART_URL).json()["count"], 2)

    def test_password_reset_link_brings_guest_cart_and_return_path_to_other_browser(self):
        # Корзина → «почта уже зарегистрирована» → сброс пароля, а письмо открыто в другом браузере.
        user = User.objects.create_user(username="admin", email="buyer@example.ru", password=PASSWORD)
        self.assertEqual(self.add_item(quantity=2).status_code, 200)
        guest_token = self.client.session["cart_token"]
        response = self.client.post(
            ACCOUNT_URL + "password/reset/", {"email": "buyer@example.ru", "next": "/cart/"}, format="json",
        )
        self.assertEqual(response.status_code, 204)
        link = next(line for line in mail.outbox[0].body.splitlines() if "/password-reset/confirm/" in line)
        params = {name: values[0] for name, values in parse_qs(urlsplit(link).query).items()}
        self.assertEqual((params["next"], params["cart"]), ("/cart/", guest_token))

        other_browser = APIClient()
        response = other_browser.post(ACCOUNT_URL + "password/reset/confirm/", {
            "uid": params["uid"], "token": params["token"], "cart": params["cart"],
            "new_password": "glacier&silver#8321",
        }, format="json")
        self.assertEqual(response.status_code, 204, response.content)
        # После смены пароля покупатель уже вошёл, а товары гостя — в его корзине.
        self.assertEqual(other_browser.get(ACCOUNT_URL + "me/").json()["email"], user.email)
        self.assertEqual(other_browser.get(CART_URL).json()["count"], 2)
        self.assertEqual(self.client.get(CART_URL).json()["count"], 0)

    def test_password_reset_link_drops_foreign_return_path(self):
        User.objects.create_user(username="buyer@example.ru", email="buyer@example.ru", password=PASSWORD)
        for unsafe in ("//evil.example/", "https://evil.example/", "/\\evil.example"):
            with self.subTest(next=unsafe):
                mail.outbox.clear()
                response = self.client.post(
                    ACCOUNT_URL + "password/reset/", {"email": "buyer@example.ru", "next": unsafe}, format="json",
                )
                self.assertEqual(response.status_code, 204)
                link = next(line for line in mail.outbox[0].body.splitlines() if "/password-reset/confirm/" in line)
                query = parse_qs(urlsplit(link).query)
                self.assertNotIn("next", query)
                self.assertNotIn("cart", query)

    def test_guest_cart_changes_require_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        self.assertEqual(self.add_item(client=client).status_code, 403)
        csrf = client.get(ACCOUNT_URL + "csrf/").cookies[settings.CSRF_COOKIE_NAME].value
        response = client.post(
            ITEMS_URL, {"product": self.product.slug}, format="json", HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(response.status_code, 200)
        url = f'{ITEMS_URL}{response.json()["items"][0]["id"]}/'
        self.assertEqual(client.patch(url, {"quantity": 2}, format="json").status_code, 403)
        self.assertEqual(client.delete(url).status_code, 403)
        self.assertEqual(client.delete(url, HTTP_X_CSRFTOKEN=csrf).json()["count"], 0)

    def test_cart_schema_describes_payloads_and_statuses_for_frontend(self):
        schema = SchemaGenerator().get_schema(public=True)
        paths = schema["paths"]
        for url, method, statuses in (
            (CART_URL, "get", {"200"}),
            (ITEMS_URL, "post", {"200", "400"}),
            (ITEMS_URL + "{id}/", "patch", {"200", "400", "404"}),
            (ITEMS_URL + "{id}/", "delete", {"200", "404"}),
        ):
            with self.subTest(url=url, method=method):
                self.assertIn(url, paths)
                responses = paths[url][method]["responses"]
                self.assertTrue(statuses <= responses.keys(), statuses - responses.keys())
                self.assertEqual(responses["200"]["content"]["application/json"]["schema"], {
                    "$ref": "#/components/schemas/CartView",
                })

    def test_cart_schema_requires_quantity_for_patch_and_accepts_default_for_add(self):
        schema = SchemaGenerator().get_schema(public=True)
        add = schema["paths"][ITEMS_URL]["post"]["requestBody"]
        patch = schema["paths"][ITEMS_URL + "{id}/"]["patch"]["requestBody"]
        schemas = schema["components"]["schemas"]
        add_ref = add["content"]["application/json"]["schema"]["$ref"].rsplit("/", 1)[-1]
        patch_ref = patch["content"]["application/json"]["schema"]["$ref"].rsplit("/", 1)[-1]
        self.assertEqual(schemas[add_ref]["required"], ["product"])
        self.assertTrue(patch.get("required"))
        self.assertEqual(schemas[patch_ref]["required"], ["quantity"])
