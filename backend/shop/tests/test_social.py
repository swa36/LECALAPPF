import re
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

import requests
from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from shop.cart import CART_TOKEN
from shop.models import Cart, Customer, SocialAccount


API = "/api/v1/account/"
OAUTH = API + "oauth/"
CALLBACK = OAUTH + "yandex/callback/"
PASSWORD = "violin&crimson#7304"
NEW_PASSWORD = "glacier&silver#8321"
PROFILE = {
    "id": "1000034426", "default_email": "Buyer@Yandex.ru", "first_name": "Иван", "last_name": "Иванов",
    "default_phone": {"id": 1, "number": "+79037659418"},
}


def reply(data, status=200):
    return Mock(status_code=status, ok=status < 400, json=Mock(return_value=data))


@override_settings(
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    SITE_URL="https://shop.example.com/",
    YANDEX_ID_CLIENT_ID="client", YANDEX_ID_CLIENT_SECRET="secret", VK_ID_CLIENT_ID="",
)
class SocialLoginTests(TestCase):
    client_class = APIClient

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.token = self.enterContext(patch("shop.oauth.requests.post", return_value=reply({"access_token": "t"})))
        self.sleep = self.enterContext(patch("shop.oauth.time.sleep"))
        self.info = self.enterContext(patch("shop.oauth.requests.get", return_value=reply(PROFILE)))

    def start(self, next_path="/cart/"):
        response = self.client.get(OAUTH + "yandex/start/", {"next": next_path})
        self.assertEqual(response.status_code, 302)
        return {name: values[0] for name, values in parse_qs(urlsplit(response["Location"]).query).items()}

    def sign_in(self, next_path="/cart/", **profile):
        self.info.return_value = reply({**PROFILE, **profile})
        state = self.start(next_path)["state"]
        return self.client.get(CALLBACK, {"code": "abc", "state": state})

    def post(self, path, **data):
        return self.client.post(OAUTH + path, data, format="json")

    def complete(self, **data):
        """Форма нового покупателя: данные сервиса, проверенные и исправленные покупателем."""
        form = {"first_name": "Иван", "last_name": "Иванов", "phone": "+7 903 765-94-18", "personal_data_consent": True}
        return self.post("complete/", **{**form, **data})

    def pending(self):
        return self.client.get(OAUTH + "pending/")

    def signed_in(self):
        return self.client.get(API + "me/").status_code == 200

    def buyer(self, email="buyer@yandex.ru", **fields):
        return User.objects.create_user(email, email, PASSWORD, **fields)

    # --- переход на сервис и обратно ---

    def test_providers_listed_only_with_keys(self):
        self.assertEqual(self.client.get(OAUTH + "providers/").json(), [{"id": "yandex", "name": "Яндекс ID"}])
        with override_settings(YANDEX_ID_CLIENT_SECRET=""):
            self.assertEqual(self.client.get(OAUTH + "providers/").json(), [])
            self.assertEqual(self.client.get(OAUTH + "yandex/start/").status_code, 404)
        self.assertEqual(self.client.get(OAUTH + "google/start/").status_code, 404)

    def test_start_sends_buyer_to_yandex_with_pkce(self):
        response = self.client.get(OAUTH + "yandex/start/")
        self.assertTrue(response["Location"].startswith("https://oauth.yandex.ru/authorize?"))
        self.assertIn("no-store", response["Cache-Control"])
        params = self.start()
        self.assertEqual(params["redirect_uri"], "https://shop.example.com" + CALLBACK)
        self.assertEqual((params["response_type"], params["client_id"]), ("code", "client"))
        self.assertEqual(params["code_challenge_method"], "S256")
        self.assertGreaterEqual(len(params["state"]), 32)
        self.assertNotIn("secret", response["Location"])

    def test_wrong_reused_or_missing_state_does_not_sign_in(self):
        failed = "/login/?social_error=failed"
        self.assertEqual(self.client.get(CALLBACK, {"code": "abc", "state": "x"})["Location"], failed)
        self.start()
        self.assertEqual(self.client.get(CALLBACK, {"code": "abc", "state": "x"})["Location"], failed)
        self.token.assert_not_called()
        state = self.start()["state"]
        self.assertEqual(self.client.get(CALLBACK, {"code": "abc", "state": state})["Location"], "/login/social/")
        # «Назад» в браузере: тот же адрес второй раз.
        self.assertEqual(self.client.get(CALLBACK, {"code": "abc", "state": state})["Location"], failed)
        self.assertEqual(self.token.call_count, 1)

    def test_cancel_and_service_failures_return_to_login_page(self):
        state = self.start()["state"]
        response = self.client.get(CALLBACK, {"error": "access_denied", "state": state})
        self.assertEqual(response["Location"], "/login/?social_error=denied&next=%2Fcart%2F")
        bad_json = Mock(ok=True, status_code=200, json=Mock(side_effect=ValueError))
        for post, get in (
            ({"side_effect": requests.Timeout}, {}),
            ({"return_value": reply({"error": "invalid_grant"}, 400)}, {}),
            ({"return_value": bad_json}, {}),
            ({"return_value": reply([])}, {}),
            ({}, {"side_effect": requests.ConnectionError}),
            ({}, {"return_value": bad_json}),
            ({}, {"return_value": reply({"login": "без id"})}),
        ):
            with self.subTest(post=post, get=get):
                state = self.start()["state"]
                with (
                    patch("shop.oauth.requests.post", **(post or {"return_value": reply({"access_token": "t"})})),
                    patch("shop.oauth.requests.get", **(get or {"return_value": reply(PROFILE)})),
                ):
                    response = self.client.get(CALLBACK, {"code": "abc", "state": state})
                self.assertEqual(response["Location"], "/login/?social_error=failed&next=%2Fcart%2F")
        self.assertFalse(self.signed_in())

    def test_temporary_failure_is_retried_once(self):
        # newVDF, 09.12.2026: Яндекс и VK изредка отвечают 5xx или страницей вместо JSON.
        page = Mock(ok=True, status_code=200, json=Mock(side_effect=ValueError))
        for failure in (reply({}, 503), page, requests.ConnectionError()):
            with self.subTest(failure=failure):
                self.token.side_effect = [failure, reply({"access_token": "t"})]
                self.assertEqual(self.sign_in()["Location"], "/login/social/")
        self.token.side_effect = [reply({}, 503), reply({}, 503)]
        with self.assertLogs("shop.social", "ERROR") as logs:
            self.assertIn("social_error=failed", self.sign_in()["Location"])
        self.assertIn("503", logs.output[0])
        # Отказ с понятным ответом не повторяем: код уже недействителен.
        self.token.reset_mock(side_effect=True)
        self.token.return_value = reply({"error": "invalid_grant"}, 400)
        self.sign_in()
        self.assertEqual(self.token.call_count, 1)

    def test_external_next_is_ignored(self):
        self.sign_in("https://evil.example/")
        self.assertEqual(self.pending().json()["next"], "/account/")

    def test_start_rate_limit_returns_to_login_page(self):
        for _ in range(30):
            self.start()
        response = self.client.get(OAUTH + "yandex/start/")
        self.assertEqual((response.status_code, response["Location"]), (302, "/login/?social_error=busy"))

    # --- новый покупатель ---

    def test_new_buyer_confirms_consent_and_gets_account_with_cart(self):
        cart = Cart.objects.create()
        session = self.client.session
        session[CART_TOKEN] = str(cart.token)
        session.save()
        self.assertEqual(self.sign_in()["Location"], "/login/social/")
        self.assertEqual(self.pending().json(), {
            "provider": "yandex", "provider_name": "Яндекс ID", "mode": "register", "email": "buyer@yandex.ru",
            "first_name": "Иван", "last_name": "Иванов", "phone": "+79037659418", "next": "/cart/",
        })
        self.assertEqual(self.complete(personal_data_consent=False).status_code, 400)
        self.assertFalse(User.objects.exists())

        response = self.complete()
        self.assertEqual(response.status_code, 201)
        self.assertFalse(response.json()["has_password"])
        user = User.objects.get()
        self.assertEqual((user.username, user.email), ("buyer@yandex.ru", "buyer@yandex.ru"))
        self.assertFalse(user.has_usable_password())
        self.assertEqual(user.customer.phone, "+79037659418")
        self.assertIsNotNone(user.customer.personal_data_consent_at)
        self.assertTrue(user.social_accounts.filter(provider="yandex", uid="1000034426").exists())
        self.assertTrue(self.signed_in())
        self.assertTrue(Cart.objects.filter(user=user).exists())
        self.assertFalse(Cart.objects.filter(token=cart.token).exists())
        self.assertEqual(self.pending().status_code, 404)
        self.assertEqual(mail.outbox[0].to, ["buyer@yandex.ru"])
        self.assertIn("Яндекс ID", mail.outbox[0].body)
        self.assertNotIn("Пароль: ", mail.outbox[0].body)

    def test_linked_buyer_signs_in_at_once(self):
        SocialAccount.objects.create(user=self.buyer("other@example.ru"), provider="yandex", uid="1000034426")
        self.assertEqual(self.sign_in("/checkout/?a=1")["Location"], "/checkout/?a=1")
        self.assertEqual(self.client.get(API + "me/").json()["email"], "other@example.ru")

    def test_buyer_corrects_name_and_phone(self):
        # Яндекс присылает пустые поля как null; номер не РФ/КЗ/РБ в форму не подставляем.
        self.sign_in(default_phone={"number": "+12025550123"}, last_name=None)
        self.assertEqual((self.pending().json()["phone"], self.pending().json()["last_name"]), ("", ""))
        response = self.complete(phone="", last_name="")
        self.assertEqual((response.status_code, set(response.json())), (400, {"phone", "last_name"}))
        self.assertEqual(self.complete(phone="+375 29 123-45-67", last_name="Петров").status_code, 201)
        customer = Customer.objects.get()
        self.assertEqual((customer.phone, customer.user.last_name), ("+375291234567", "Петров"))

    def test_null_phone_from_yandex(self):
        self.assertEqual(self.sign_in(default_phone=None)["Location"], "/login/social/")

    def test_foreign_mailbox_must_be_replaced_for_registration(self):
        # 406-ФЗ, как в newVDF: ограничена регистрация, в готовый кабинет входят с любой почтой.
        self.sign_in(default_email="buyer@gmail.com")
        pending = self.pending().json()
        self.assertEqual((pending["mode"], pending["email"]), ("email", "buyer@gmail.com"))
        self.assertEqual(self.complete().status_code, 409)
        response = self.post("email/", email="other@gmail.com")
        self.assertEqual(response.status_code, 400)
        self.assertIn("406-ФЗ", response.json()["email"][0])
        self.assertEqual(self.post("email/", email="buyer@example.ru").json()["mode"], "code")

    def test_foreign_mailbox_of_existing_account_is_linked(self):
        self.buyer("buyer@gmail.com")
        self.sign_in(default_email="buyer@gmail.com")
        self.assertEqual(self.pending().json()["mode"], "link")
        self.assertEqual(self.post("link/", password=PASSWORD).status_code, 200)

    # --- почта уже есть на сайте ---

    def test_registered_email_is_linked_only_after_password(self):
        user = self.buyer()
        self.sign_in()
        self.assertFalse(self.signed_in())
        self.assertEqual(self.pending().json()["mode"], "link")
        self.assertEqual(self.complete().status_code, 409)
        self.assertEqual(self.post("link/", password="wrong").status_code, 400)
        self.assertFalse(SocialAccount.objects.exists())
        self.assertEqual(self.post("link/", password=PASSWORD).status_code, 200)
        self.assertEqual(SocialAccount.objects.get().user, user)
        # Пустые поля профиля берём из сервиса, заполненные не трогаем.
        user.refresh_from_db()
        self.assertEqual((user.first_name, user.customer.phone), ("Иван", "+79037659418"))
        self.assertTrue(self.signed_in())
        self.client.post(API + "logout/")
        self.assertEqual(self.sign_in()["Location"], "/cart/")
        self.assertTrue(self.signed_in())

    def test_email_registered_while_form_is_open(self):
        self.sign_in()
        self.assertEqual(self.pending().json()["mode"], "register")
        self.buyer()
        self.assertEqual(self.complete().status_code, 409)
        self.assertEqual(self.pending().json()["mode"], "link")

    def test_staff_and_inactive_accounts_cannot_use_service(self):
        for number, fields in enumerate(({"is_staff": True}, {"is_superuser": True}, {"is_active": False})):
            with self.subTest(fields=fields):
                user = self.buyer(f"user{number}@example.ru", **fields)
                forbidden = "/login/?social_error=forbidden&next=%2Fcart%2F"
                # Почта от сервиса: отказ сразу, пароль не спрашиваем.
                self.assertEqual(self.sign_in(id=f"new{number}", default_email=user.email)["Location"], forbidden)
                # Почта вписана вручную: до верного пароля о кабинете ничего не говорим.
                self.sign_in(id=f"new{number}", default_email="")
                self.assertEqual(self.post("email/", email=user.email).json()["mode"], "link")
                self.assertEqual(self.post("link/", password=PASSWORD).status_code, 400)
                self.assertFalse(user.social_accounts.exists())
                SocialAccount.objects.create(user=user, provider="yandex", uid=f"old{number}")
                self.assertEqual(self.sign_in(id=f"old{number}")["Location"], forbidden)
                self.assertFalse(self.signed_in())

    # --- сервис не вернул почту ---

    def test_missing_email_is_confirmed_by_code(self):
        self.sign_in(default_email=None)
        self.assertEqual(self.pending().json()["mode"], "email")
        self.assertEqual(self.complete().status_code, 409)
        self.assertEqual(self.post("email/", email="не почта").status_code, 400)
        response = self.post("email/", email="Buyer@Example.ru")
        self.assertEqual((response.status_code, response.json()["mode"]), (200, "code"))
        self.assertEqual(mail.outbox[0].to, ["buyer@example.ru"])
        code = re.search(r"\b\d{6}\b", mail.outbox[0].body).group()
        self.assertNotIn(code, response.content.decode())
        wrong = "000000" if code != "000000" else "111111"
        self.assertEqual(self.complete().status_code, 400)
        self.assertEqual(self.complete(code=wrong).status_code, 400)
        self.assertEqual(self.complete(code=code).status_code, 201)
        self.assertTrue(User.objects.filter(username="buyer@example.ru").exists())

    def test_code_stops_working_after_five_mistakes(self):
        self.sign_in(default_email="")
        self.post("email/", email="buyer@example.ru")
        code = re.search(r"\b\d{6}\b", mail.outbox[0].body).group()
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(5):
            self.assertEqual(self.complete(code=wrong).status_code, 400)
        self.assertEqual(self.complete(code=code).status_code, 400)
        self.assertFalse(User.objects.exists())

    def test_typed_email_of_existing_account_asks_password_without_letter(self):
        self.buyer("buyer@example.ru")
        self.sign_in(default_email="")
        self.assertEqual(self.post("email/", email="buyer@example.ru").json()["mode"], "link")
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(self.post("link/", password=PASSWORD).status_code, 200)

    def test_replaced_email_needs_code_and_original_does_not(self):
        # newVDF, 25.11.2026: почта из формы не подтверждена, по ней нельзя ни войти, ни создать кабинет.
        self.sign_in()
        self.assertEqual(self.post("email/", email="other@example.ru").json()["mode"], "code")
        self.assertEqual(self.complete().status_code, 400)
        self.assertEqual(self.post("email/", email="buyer@yandex.ru").json()["mode"], "register")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(self.complete().status_code, 201)

    def test_expired_or_absent_attempt(self):
        for path in ("complete/", "link/", "email/"):
            self.assertEqual(self.post(path, email="a@example.ru", password="x").status_code, 404)
        self.sign_in()
        with patch("shop.social.time.time", return_value=9_999_999_999):
            self.assertEqual(self.pending().status_code, 404)

    def test_writes_need_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        for path in ("complete/", "link/", "email/"):
            self.assertEqual(client.post(OAUTH + path, {}, format="json").status_code, 403)

    # --- VK ID ---

    @override_settings(VK_ID_CLIENT_ID="777")
    def test_vk_sign_in(self):
        self.assertEqual(
            [provider["id"] for provider in self.client.get(OAUTH + "providers/").json()], ["yandex", "vk"],
        )
        params = {}

        def sign_in(profile, **query):
            location = self.client.get(OAUTH + "vk/start/", {"next": "/cart/"})["Location"]
            self.assertTrue(location.startswith("https://id.vk.ru/authorize?"))
            params.update({name: values[0] for name, values in parse_qs(urlsplit(location).query).items()})
            self.token.reset_mock()
            self.token.side_effect = [reply({"access_token": "t", "user_id": 42}), profile]
            return self.client.get(
                OAUTH + "vk/callback/", {"code": "abc", "state": params["state"], "device_id": "dev", **query},
            )

        info = {"user_id": "42", "first_name": "Анна", "last_name": "Смирнова", "email": "anna@mail.ru", "phone": "79037659418"}
        self.assertEqual(sign_in(reply({"user": info}))["Location"], "/login/social/")
        self.assertEqual((params["scope"], params["code_challenge_method"]), ("email phone", "S256"))
        exchange = self.token.call_args_list[0].kwargs["data"]
        self.assertEqual((exchange["device_id"], exchange["state"]), ("dev", params["state"]))
        self.assertEqual(exchange["redirect_uri"], "https://shop.example.com" + OAUTH + "vk/callback/")
        pending = self.pending().json()
        self.assertEqual((pending["provider_name"], pending["mode"]), ("VK ID", "register"))
        self.assertEqual((pending["email"], pending["phone"]), ("anna@mail.ru", "+79037659418"))

        # Служебный адрес @vk.com — не почта покупателя; профиль может и не прийти.
        sign_in(reply({"user": {**info, "email": "id42@vk.com"}}))
        self.assertEqual((self.pending().json()["mode"], self.pending().json()["email"]), ("email", ""))
        for broken in (reply({"user": None}), reply({"error": "invalid_token"}, 401)):
            self.assertEqual(sign_in(broken, phone="79037659418")["Location"], "/login/social/")
            self.assertEqual(
                (self.pending().json()["mode"], self.pending().json()["phone"]), ("email", "+79037659418"),
            )
        SocialAccount.objects.create(user=self.buyer(), provider="vk", uid="42")
        self.assertEqual(sign_in(reply({"user": info}))["Location"], "/cart/")
        self.assertTrue(self.signed_in())

    # --- пароль покупателя без пароля ---

    def test_buyer_without_password_sets_it_by_reset_link(self):
        self.sign_in()
        self.complete()
        self.client.post(API + "logout/")
        mail.outbox.clear()
        self.client.post(API + "password/reset/", {"email": "buyer@yandex.ru"}, format="json")
        link = next(line for line in mail.outbox[0].body.splitlines() if line.startswith("https://"))
        params = {name: values[0] for name, values in parse_qs(urlsplit(link).query).items()}
        response = self.client.post(
            API + "password/reset/confirm/", {**params, "new_password": NEW_PASSWORD}, format="json",
        )
        self.assertEqual(response.status_code, 204)
        self.assertTrue(self.client.get(API + "me/").json()["has_password"])

    def test_reset_stays_closed_for_passwordless_account_without_service(self):
        User.objects.create_user("robot@example.ru", "robot@example.ru")
        self.client.post(API + "password/reset/", {"email": "robot@example.ru"}, format="json")
        self.assertEqual(len(mail.outbox), 0)
