from html import unescape
from smtplib import SMTPException
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from drf_spectacular.generators import SchemaGenerator
from rest_framework.test import APIClient

from pages.models import StaticPage
from shop.models import Customer


ACCOUNT_API = "/api/v1/account/"
PASSWORD = "violin&crimson#7304"
NEW_PASSWORD = "glacier&silver#8321"


@override_settings(
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    SITE_URL="https://shop.example.com/",
)
class AccountApiTests(TestCase):
    client_class = APIClient

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def registration(self, **fields):
        return {
            "email": "Buyer@EXAMPLE.ru",
            "password": PASSWORD,
            "first_name": "Иван",
            "last_name": "Иванов",
            "phone": "+7 (900) 123-45-67",
            "personal_data_consent": True,
            **fields,
        }

    def buyer(self, **fields):
        return User.objects.create_user(
            username="buyer@example.ru", email="buyer@example.ru", password=PASSWORD, **fields,
        )

    def test_registration_creates_customer_and_logs_in(self):
        response = self.client.post(
            ACCOUNT_API + "register/", self.registration(inn=" ", organization=" "), format="json",
        )
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(username="buyer@example.ru")
        self.assertEqual(user.email, user.username)
        self.assertTrue(user.check_password(PASSWORD))
        customer = user.customer
        self.assertIsNotNone(customer.personal_data_consent_at)
        self.assertEqual(
            customer.policy_revision, StaticPage.objects.get(slug="policy").updated_at.isoformat(),
        )
        self.assertIsNone(customer.inn)
        self.assertIsNone(customer.organization)
        self.assertEqual(response.json(), {
            "email": user.email,
            "first_name": "Иван",
            "last_name": "Иванов",
            "phone": "+79001234567",
            "inn": None,
            "organization": None,
            "price_type": "retail_price",
            "price_type_label": "Розничный", "has_password": True, "personal_data_consent": True, "can_edit_articles": False, "can_open_reviews_admin": False,
        })
        self.assertEqual(self.client.get(ACCOUNT_API + "me/").json(), response.json())
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [user.email])
        # Владелец магазина решил присылать логин и пароль в приветственном письме.
        for content in (message.body, unescape(message.alternatives[0].content)):
            self.assertIn(PASSWORD, content)
            self.assertIn("buyer@example.ru", content)

    def test_registration_needs_russian_mailbox_but_login_accepts_any(self):
        # 406-ФЗ: регистрация только с почтой .ru, .рф или из списка разрешённых доменов.
        for email in ("buyer@gmail.com", "buyer@mail.kz", "buyer@ru.example.com"):
            with self.subTest(email=email):
                response = self.client.post(
                    ACCOUNT_API + "register/", self.registration(email=email), format="json",
                )
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn("406-ФЗ", response.json()["email"][0])
        self.assertFalse(User.objects.exists())
        for email in ("buyer@почта.рф", "buyer@yandex.com", "buyer@list.ru"):
            with self.subTest(email=email):
                response = self.client.post(
                    ACCOUNT_API + "register/", self.registration(email=email), format="json",
                )
                self.assertEqual(response.status_code, 201, response.content)
                self.client.post(ACCOUNT_API + "logout/")
        # Кабинет, заведённый раньше с иностранной почтой, остаётся доступен.
        User.objects.create_user(username="old@gmail.com", email="old@gmail.com", password=PASSWORD)
        response = self.client.post(
            ACCOUNT_API + "login/", {"email": "old@gmail.com", "password": PASSWORD}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)

    def test_registration_accepts_russian_kazakh_and_belarusian_phones(self):
        cases = (
            ("+7 (900) 123-45-67", "+79001234567"),
            ("+7 (701) 123-45-67", "+77011234567"),
            ("+375 (29) 123-45-67", "+375291234567"),
        )
        for index, (phone, stored) in enumerate(cases):
            with self.subTest(phone=phone):
                response = self.client.post(
                    ACCOUNT_API + "register/", self.registration(email=f"buyer{index}@example.ru", phone=phone),
                    format="json",
                )
                self.assertEqual(response.status_code, 201, response.content)
                self.assertEqual(response.json()["phone"], stored)
                self.client.post(ACCOUNT_API + "logout/")

    def test_registration_rejects_incomplete_or_foreign_phones(self):
        for phone in ("+7 (900) 123-45", "+375 (29) 123-45-6", "+380 50 123 45 67", "89001234567"):
            with self.subTest(phone=phone):
                response = self.client.post(ACCOUNT_API + "register/", self.registration(phone=phone), format="json")
                self.assertEqual(response.status_code, 400)
                self.assertIn("phone", response.json())

    def test_checkout_email_status_tells_guest_to_log_in(self):
        self.buyer()
        url = ACCOUNT_API + "checkout-email-status/"
        self.assertEqual(
            self.client.post(url, {"email": " BUYER@example.ru "}, format="json").json(),
            {"registered": True, "can_register": True},
        )
        self.assertEqual(
            self.client.post(url, {"email": "new@example.ru"}, format="json").json(),
            {"registered": False, "can_register": True},
        )
        self.assertEqual(
            self.client.post(url, {"email": "new@gmail.com"}, format="json").json(),
            {"registered": False, "can_register": False},
        )
        self.assertEqual(self.client.post(url, {"email": "не почта"}, format="json").status_code, 400)

    def test_checkout_email_status_requires_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        response = client.post(ACCOUNT_API + "checkout-email-status/", {"email": "new@example.ru"}, format="json")
        self.assertEqual(response.status_code, 403)

    def test_registration_rejects_missing_or_denied_consent(self):
        missing = self.registration()
        del missing["personal_data_consent"]
        for data in (missing, self.registration(personal_data_consent=False)):
            with self.subTest(data=data):
                response = self.client.post(ACCOUNT_API + "register/", data, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertIn("personal_data_consent", response.json())
        self.assertFalse(User.objects.filter(username="buyer@example.ru").exists())

    def test_registration_rejects_existing_email_case_insensitively(self):
        User.objects.create_user(username="legacy", email="BUYER@example.ru")
        response = self.client.post(ACCOUNT_API + "register/", self.registration(), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {
            "email": ["Этот e-mail уже зарегистрирован, войдите или восстановите пароль"],
        })

    def test_registration_uses_django_password_validators(self):
        for password in ("12345678", "Buyer@EXAMPLE.ru"):
            with self.subTest(password=password):
                response = self.client.post(
                    ACCOUNT_API + "register/", self.registration(password=password), format="json",
                )
                self.assertEqual(response.status_code, 400)
                self.assertIn("password", response.json())

    def test_profile_validates_inn_and_can_clear_organization_details(self):
        user = self.buyer()
        self.client.force_login(user)
        for inn in ("123456789", "12345678901", "123456789x", "１２３４５６７８９０", "1234567890", "123456789012"):
            with self.subTest(inn=inn):
                response = self.client.patch(ACCOUNT_API + "me/", {"inn": inn}, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertIn("inn", response.json())
        for inn in ("4028001234", "402800123479"):
            with self.subTest(inn=inn):
                response = self.client.patch(
                    ACCOUNT_API + "me/", {"inn": inn, "organization": " ООО Лекало "}, format="json",
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["inn"], inn)
                self.assertEqual(response.json()["organization"], "ООО Лекало")
        response = self.client.patch(ACCOUNT_API + "me/", {"inn": "", "organization": None}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["inn"])
        self.assertIsNone(response.json()["organization"])
        customer = Customer.objects.get(user=user)
        self.assertIsNone(customer.inn)
        self.assertIsNone(customer.organization)

    def test_login_returns_same_error_for_unknown_email_and_bad_password(self):
        self.buyer()
        for email in ("buyer@example.ru", "absent@example.ru", "invalid-email"):
            with self.subTest(email=email):
                response = self.client.post(
                    ACCOUNT_API + "login/", {"email": email, "password": "ошибка"}, format="json",
                )
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {"detail": "Неверный e-mail или пароль"})

    def test_login_by_email_of_account_with_other_username(self):
        # Учётная запись admin: логин не почта, но сброс пароля и оформление заказа находят её по e-mail.
        User.objects.create_user(username="admin", email="Boss@Example.ru", password=PASSWORD)
        response = self.client.post(
            ACCOUNT_API + "login/", {"email": "boss@example.ru", "password": PASSWORD}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["email"], "Boss@example.ru")
        response = self.client.post(
            ACCOUNT_API + "login/", {"email": "boss@example.ru", "password": "ошибка"}, format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_me_requires_session_and_logout_clears_it(self):
        self.buyer()
        self.assertEqual(self.client.get(ACCOUNT_API + "me/").status_code, 401)
        response = self.client.post(
            ACCOUNT_API + "login/", {"email": " BUYER@example.ru ", "password": PASSWORD}, format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cookies["sessionid"]["httponly"])
        self.assertEqual(response.json()["price_type"], "retail_price")
        self.assertEqual(response.json()["phone"], "")
        self.assertEqual(self.client.post(ACCOUNT_API + "logout/").status_code, 204)
        self.assertEqual(self.client.get(ACCOUNT_API + "me/").status_code, 401)

    def test_profile_patch_cannot_change_price_type_or_email(self):
        user = self.buyer()
        Customer.objects.create(user=user, type_price="wholesale_price_2")
        self.client.force_login(user)
        response = self.client.patch(ACCOUNT_API + "me/", {
            "first_name": "Мария", "last_name": "Петрова", "phone": "+79001230000",
            "price_type": "retail_price", "type_price": "wholesale_price",
            "email": "other@example.ru",
        }, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "email": user.email,
            "first_name": "Мария",
            "last_name": "Петрова",
            "phone": "+79001230000",
            "inn": None,
            "organization": None,
            "price_type": "wholesale_price_2",
            "price_type_label": "Оптовый 2", "has_password": True, "personal_data_consent": False, "can_edit_articles": False, "can_open_reviews_admin": False,
        })
        user.refresh_from_db()
        self.assertEqual(user.first_name, "Мария")
        self.assertEqual(user.customer.type_price, "wholesale_price_2")

    def test_password_change_checks_old_password_and_keeps_session(self):
        user = self.buyer()
        self.client.force_login(user)
        url = ACCOUNT_API + "password/change/"
        for old_password, new_password, error_field in (
            ("ошибка", NEW_PASSWORD, "old_password"),
            (PASSWORD, "12345678", "new_password"),
        ):
            with self.subTest(error_field=error_field):
                response = self.client.post(url, {
                    "old_password": old_password, "new_password": new_password,
                }, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertIn(error_field, response.json())
        response = self.client.post(url, {
            "old_password": PASSWORD, "new_password": NEW_PASSWORD,
        }, format="json")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.client.get(ACCOUNT_API + "me/").status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.check_password(NEW_PASSWORD))

    def test_password_reset_sends_one_message_with_single_use_link(self):
        user = self.buyer()
        User.objects.create_user("inactive@example.ru", "inactive@example.ru", PASSWORD, is_active=False)
        url = ACCOUNT_API + "password/reset/"
        for email in ("absent@example.ru", "inactive@example.ru"):
            response = self.client.post(url, {"email": email}, format="json")
            self.assertEqual((response.status_code, response.content), (204, b""))
            self.assertEqual(len(mail.outbox), 0)
        response = self.client.post(url, {"email": "BUYER@example.ru"}, format="json")
        self.assertEqual((response.status_code, response.content), (204, b""))
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [user.email])
        link = next(line for line in message.body.splitlines() if line.startswith("https://"))
        parsed = urlsplit(link)
        self.assertEqual((parsed.scheme, parsed.netloc, parsed.path), (
            "https", "shop.example.com", "/password-reset/confirm/",
        ))
        self.assertIn(link.replace("&", "&amp;"), message.alternatives[0].content)
        params = {name: values[0] for name, values in parse_qs(parsed.query).items()}
        confirmation = ACCOUNT_API + "password/reset/confirm/"
        data = {**params, "new_password": NEW_PASSWORD}
        for invalid in ({"token": "неверный"}, {"uid": "!"}, {"new_password": "12345678"}):
            with self.subTest(invalid=invalid):
                response = self.client.post(confirmation, {**data, **invalid}, format="json")
                self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.post(confirmation, data, format="json").status_code, 204)
        self.assertEqual(self.client.post(confirmation, data, format="json").status_code, 400)
        for password, status_code in ((PASSWORD, 400), (NEW_PASSWORD, 200)):
            response = self.client.post(
                ACCOUNT_API + "login/", {"email": user.email, "password": password}, format="json",
            )
            self.assertEqual(response.status_code, status_code)

    def test_password_reset_response_stays_204_when_mail_fails(self):
        user = self.buyer()
        with patch("django.core.mail.EmailMultiAlternatives.send", side_effect=SMTPException("сбой почты")):
            response = self.client.post(
                ACCOUNT_API + "password/reset/", {"email": user.email}, format="json",
            )
        self.assertEqual((response.status_code, response.content), (204, b""))

    def test_login_and_password_reset_have_separate_rate_limits_per_ip(self):
        for endpoint, data, status_code in (
            ("login/", {"email": "absent@example.ru", "password": PASSWORD}, 400),
            ("password/reset/", {"email": "absent@example.ru"}, 204),
        ):
            with self.subTest(endpoint=endpoint):
                url = ACCOUNT_API + endpoint
                for _ in range(10):
                    response = self.client.post(url, data, format="json", REMOTE_ADDR="192.0.2.1")
                    self.assertEqual(response.status_code, status_code)
                self.assertEqual(
                    self.client.post(url, data, format="json", REMOTE_ADDR="192.0.2.1").status_code, 429,
                )
                self.assertEqual(
                    self.client.post(url, data, format="json", REMOTE_ADDR="192.0.2.2").status_code,
                    status_code,
                )

    def test_csrf_cookie_is_required_for_anonymous_and_authenticated_writes(self):
        client = APIClient(enforce_csrf_checks=True)
        for endpoint in ("register/", "login/", "logout/", "password/reset/", "password/reset/confirm/"):
            with self.subTest(endpoint=endpoint):
                self.assertEqual(client.post(ACCOUNT_API + endpoint, {}, format="json").status_code, 403)

        csrf = client.get(ACCOUNT_API + "csrf/")
        self.assertEqual(csrf.status_code, 204)
        self.assertIn("csrftoken", csrf.cookies)
        token = csrf.cookies["csrftoken"].value
        response = client.post(
            ACCOUNT_API + "register/", self.registration(), format="json", HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(response.status_code, 201)
        self.assertNotEqual(response.cookies["csrftoken"].value, token)
        self.assertEqual(client.patch(ACCOUNT_API + "me/", {"first_name": "Олег"}, format="json").status_code, 403)
        self.assertEqual(client.post(ACCOUNT_API + "logout/", HTTP_X_CSRFTOKEN=token).status_code, 403)
        fresh_token = response.cookies["csrftoken"].value
        self.assertEqual(client.post(ACCOUNT_API + "logout/", HTTP_X_CSRFTOKEN=fresh_token).status_code, 204)

    def test_account_schema_exposes_statuses_used_by_client(self):
        paths = SchemaGenerator().get_schema(public=True)["paths"]
        for endpoint, method, statuses in (
            ("register/", "post", {"201", "400"}),
            ("login/", "post", {"200", "400", "429"}),
            ("me/", "get", {"200", "401"}),
            ("me/", "patch", {"200", "400", "401"}),
            ("password/change/", "post", {"204", "400", "401"}),
            ("password/reset/", "post", {"204", "429"}),
            ("password/reset/confirm/", "post", {"204", "400"}),
        ):
            with self.subTest(endpoint=endpoint, method=method):
                responses = paths[ACCOUNT_API + endpoint][method]["responses"]
                self.assertTrue(statuses <= responses.keys(), statuses - responses.keys())
