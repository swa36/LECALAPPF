import io
import logging
from base64 import b32encode
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django_otp.oath import totp
from django_otp.plugins.otp_static.models import StaticDevice, StaticToken
from django_otp.plugins.otp_totp.models import TOTPDevice

from lekala_ppf.testing import force_admin_login

PASSWORD = "admin-password-for-tests"


def current_code(device):
    return f"{totp(device.bin_key, step=device.step, t0=device.t0, digits=device.digits):0{device.digits}d}"


@override_settings(ROOT_URLCONF="shop.tests.otp_admin_urls")
class VerifiedAdminTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("boss", "boss@example.com", PASSWORD)
        self.phone = TOTPDevice.objects.create(user=self.admin, name="Телефон")

    def login(self, device=None, token=""):
        return self.client.post("/admin/login/", {
            "username": "boss", "password": PASSWORD,
            "otp_device": device.persistent_id if device else "", "otp_token": token,
        })

    def test_password_session_without_code_has_no_access(self):
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.get("/admin/"), "/admin/login/?next=/admin/", fetch_redirect_response=False)

    def test_password_alone_is_rejected(self):
        response = self.login()
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_wrong_code_is_rejected(self):
        wrong = f"{(int(current_code(self.phone)) + 1) % 10**6:06d}"
        self.assertEqual(self.login(self.phone, wrong).status_code, 200)

    def test_browser_flow_asks_for_code_after_password(self):
        first = self.client.get("/admin/login/")
        self.assertNotContains(first, 'name="otp_token"')
        # Шаг 1: верный пароль без кода — форма просит выбрать устройство и ввести код.
        second = self.client.post("/admin/login/", {"username": "boss", "password": PASSWORD})
        self.assertContains(second, 'name="otp_device"')
        self.assertContains(second, 'name="otp_token"')
        self.assertContains(second, "Телефон")
        # Шаг 2: код из приложения — админка открыта.
        self.assertEqual(self.login(self.phone, current_code(self.phone)).status_code, 302)
        self.assertEqual(self.client.get("/admin/").status_code, 200)

    def test_password_and_phone_code_open_admin(self):
        self.assertEqual(self.login(self.phone, current_code(self.phone)).status_code, 302)
        self.assertEqual(self.client.get("/admin/").status_code, 200)

    def enroll(self, *args):
        def answer(_prompt):
            return current_code(TOTPDevice.objects.filter(user=self.admin).latest("pk"))
        with patch("builtins.input", answer):
            call_command("otp_enroll", "boss", *args, stdout=io.StringIO(), stderr=io.StringIO())

    def test_replaced_phone_ends_sessions_verified_by_it(self):
        self.assertEqual(self.login(self.phone, current_code(self.phone)).status_code, 302)
        self.assertEqual(self.client.get("/admin/").status_code, 200)
        self.enroll("--replace")
        # Сессия подтверждена удалённым телефоном: админка снова просит вход.
        self.assertEqual(self.client.get("/admin/").status_code, 302)

    def test_new_backup_codes_revoke_old_ones(self):
        self.enroll("--replace")
        old = StaticToken.objects.filter(device__user=self.admin).first().token
        self.enroll("--codes-only")
        backup = StaticDevice.objects.get(user=self.admin)
        self.assertEqual(self.login(backup, old).status_code, 200)
        # Неверный код включает паузу против подбора (1 с, затем дольше) — в тесте не ждём её.
        backup.refresh_from_db()
        backup.throttle_reset()
        fresh = backup.token_set.first().token
        self.assertEqual(self.login(backup, fresh).status_code, 302)

    def test_backup_code_works_once(self):
        backup = StaticDevice.objects.create(user=self.admin, name="Резервные коды")
        backup.token_set.create(token="abcd2345")
        self.assertEqual(self.login(backup, "abcd2345").status_code, 302)
        self.client.logout()
        self.assertEqual(self.login(backup, "abcd2345").status_code, 200)


class OtpEnrollCommandTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("boss", "boss@example.com", PASSWORD)

    def enroll(self, *args, codes=None):
        """Команда с ответом «код из приложения»: по умолчанию верный код только что созданного телефона."""
        def answer(_prompt):
            return codes.pop(0) if codes else current_code(TOTPDevice.objects.get(user=self.admin))
        out = io.StringIO()
        with patch("builtins.input", answer):
            call_command("otp_enroll", "boss", *args, stdout=out, stderr=io.StringIO())
        return out.getvalue()

    def test_enroll_confirms_phone_and_issues_backup_codes(self):
        output = self.enroll()
        phone = TOTPDevice.objects.get(user=self.admin)
        self.assertTrue(phone.confirmed)
        tokens = list(StaticToken.objects.filter(device__user=self.admin).values_list("token", flat=True))
        self.assertEqual(len(tokens), 10)
        for token in tokens:
            self.assertIn(token, output)

    def test_wrong_codes_save_nothing(self):
        with self.assertRaises(CommandError):
            self.enroll(codes=["000000", "000000", "000000"])
        self.assertFalse(TOTPDevice.objects.exists())
        self.assertFalse(StaticDevice.objects.exists())

    def test_existing_phone_needs_replace(self):
        self.enroll()
        old = TOTPDevice.objects.get(user=self.admin)
        with self.assertRaises(CommandError):
            self.enroll()
        self.enroll("--replace")
        self.assertFalse(TOTPDevice.objects.filter(pk=old.pk).exists())
        self.assertEqual(TOTPDevice.objects.filter(user=self.admin, confirmed=True).count(), 1)

    def test_failed_replace_keeps_old_phone(self):
        self.enroll()
        old = TOTPDevice.objects.get(user=self.admin)
        with self.assertRaises(CommandError):
            self.enroll("--replace", codes=["000000", "000000", "000000"])
        self.assertTrue(TOTPDevice.objects.filter(pk=old.pk, confirmed=True).exists())

    def test_codes_only_replaces_backup_codes(self):
        self.enroll()
        old = set(StaticToken.objects.values_list("token", flat=True))
        self.enroll("--codes-only", "--codes", "5")
        new = set(StaticToken.objects.values_list("token", flat=True))
        self.assertEqual(len(new), 5)
        self.assertFalse(old & new)

    def test_codes_only_requires_phone_and_staff_is_required(self):
        with self.assertRaises(CommandError):
            self.enroll("--codes-only")
        User.objects.create_user("buyer")
        with self.assertRaises(CommandError):
            call_command("otp_enroll", "buyer")


class SensitiveDataTests(TestCase):
    """Ключи, QR и резервные коды не видны в админке при любом ADMIN_REQUIRE_OTP."""

    def setUp(self):
        self.admin = User.objects.create_superuser("boss", "boss@example.com", PASSWORD)
        force_admin_login(self.client, self.admin)
        self.phone = TOTPDevice.objects.create(user=self.admin, name="Телефон")

    def test_setting_does_not_depend_on_otp_requirement(self):
        self.assertIs(settings.OTP_ADMIN_HIDE_SENSITIVE_DATA, True)

    def test_totp_key_and_qr_are_hidden(self):
        changelist = self.client.get("/admin/otp_totp/totpdevice/")
        self.assertEqual(changelist.status_code, 200)
        self.assertNotContains(changelist, "qrcode")
        change = self.client.get(f"/admin/otp_totp/totpdevice/{self.phone.pk}/change/")
        self.assertEqual(change.status_code, 200)
        self.assertNotContains(change, self.phone.key)
        self.assertNotContains(change, b32encode(self.phone.bin_key).decode())
        for view in ("config", "qrcode"):
            with self.subTest(view=view):
                self.assertEqual(self.client.get(f"/admin/otp_totp/totpdevice/{self.phone.pk}/{view}/").status_code, 403)

    def test_backup_codes_are_hidden(self):
        backup = StaticDevice.objects.create(user=self.admin, name="Резервные коды")
        backup.token_set.create(token="secret77")
        change = self.client.get(f"/admin/otp_static/staticdevice/{backup.pk}/change/")
        self.assertEqual(change.status_code, 200)
        self.assertNotContains(change, "secret77")

    def test_enroll_does_not_log_secrets(self):
        records = []

        class Collect(logging.Handler):
            def emit(self, record):
                records.append(record.getMessage())

        handler = Collect(level=logging.DEBUG)
        loggers = [logging.getLogger(), *(
            item for item in logging.Logger.manager.loggerDict.values() if isinstance(item, logging.Logger)
        )]
        for logger in loggers:
            logger.addHandler(handler)
        try:
            def answer(_prompt):
                return current_code(TOTPDevice.objects.filter(user=self.admin).latest("pk"))
            with patch("builtins.input", answer):
                call_command("otp_enroll", "boss", "--replace", stdout=io.StringIO(), stderr=io.StringIO())
        finally:
            for logger in loggers:
                logger.removeHandler(handler)
        phone = TOTPDevice.objects.get(user=self.admin)
        secrets = [phone.key, b32encode(phone.bin_key).decode(), *StaticToken.objects.values_list("token", flat=True)]
        for message in records:
            for secret in secrets:
                self.assertNotIn(secret, message)
