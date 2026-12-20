from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from lekala_ppf.testing import force_admin_login
from shop.models import Inquiry


URL = "/api/v1/inquiries/"
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


@override_settings(
    CACHES=CACHES,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    SHOP_MANAGER_EMAILS=["manager@example.com"],
)
class InquiryTests(TestCase):
    client_class = APIClient

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.payload = {
            "kind": "wholesale", "name": "Иван", "phone": "+7 900 123-45-67", "email": "",
            "company": "ООО Ромашка", "city": "Калуга", "message": "Нужен прайс для студии",
            "personal_data_consent": True, "website": "",
        }

    def post(self, ip="192.0.2.10", **data):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(URL, {**self.payload, **data}, format="json", REMOTE_ADDR=ip)

    def test_wholesale_inquiry_is_saved_and_managers_get_an_email(self):
        response = self.post()
        self.assertEqual(response.status_code, 201, response.content)
        inquiry = Inquiry.objects.get()
        self.assertEqual(
            (inquiry.kind, inquiry.name, inquiry.phone, inquiry.company, inquiry.city, inquiry.message),
            ("wholesale", "Иван", "+7 900 123-45-67", "ООО Ромашка", "Калуга", "Нужен прайс для студии"),
        )
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["manager@example.com"])
        self.assertIn("Оптовикам", mail.outbox[0].subject)
        self.assertIn("Нужен прайс для студии", mail.outbox[0].body)

    def test_feedback_subject_names_the_kind(self):
        self.assertEqual(self.post(kind="feedback", company="", city="").status_code, 201)
        self.assertIn("Обратная связь", mail.outbox[0].subject)

    def test_phone_or_email_is_required(self):
        response = self.post(phone="", email="")
        self.assertEqual(response.status_code, 400)
        self.assertIn("phone", response.json())
        self.assertEqual(self.post(phone="", email="ivan@example.com").status_code, 201)

    def test_consent_and_message_are_required(self):
        response = self.post(personal_data_consent=False)
        self.assertEqual(response.status_code, 400)
        self.assertIn("personal_data_consent", response.json())
        self.assertIn("message", self.post(message=" ").json())
        self.assertFalse(Inquiry.objects.exists())

    def test_unknown_kind_is_rejected(self):
        self.assertEqual(self.post(kind="spam").status_code, 400)

    def test_filled_honeypot_looks_accepted_but_saves_and_sends_nothing(self):
        response = self.post(website="http://spam.example")
        self.assertEqual(response.status_code, 201)
        self.assertFalse(Inquiry.objects.exists())
        self.assertEqual(mail.outbox, [])

    def test_five_inquiries_per_hour_per_ip(self):
        for _ in range(5):
            self.assertEqual(self.post().status_code, 201)
        self.assertEqual(self.post().status_code, 429)
        self.assertEqual(self.post(ip="192.0.2.11").status_code, 201)

    def test_mail_failure_keeps_the_inquiry(self):
        with self.settings(EMAIL_BACKEND="shop.tests.test_inquiries.BrokenBackend"):
            self.assertEqual(self.post().status_code, 201)
        self.assertTrue(Inquiry.objects.exists())

    def test_admin_lists_inquiries_read_only(self):
        self.post()
        admin = User.objects.create_superuser("admin", "admin@example.com", "pass")
        force_admin_login(self.client, admin)
        self.assertEqual(self.client.get("/admin/shop/inquiry/").status_code, 200)
        inquiry = Inquiry.objects.get()
        self.assertEqual(self.client.get(f"/admin/shop/inquiry/{inquiry.pk}/change/").status_code, 200)
        self.assertEqual(self.client.get("/admin/shop/inquiry/add/").status_code, 403)


class BrokenBackend:
    def __init__(self, *args, **kwargs):
        pass

    def send_messages(self, messages):
        raise OSError("SMTP недоступен")
