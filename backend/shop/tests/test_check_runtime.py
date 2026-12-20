import io
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, SimpleTestCase, TestCase, override_settings

from shop.management.commands.check_runtime import Command

STRONG_KEY = "k" * 40 + "0123456789abcdef"


def live_fetch(self, path):
    """Ответ «работающего сервера» — те же view через тестовый клиент."""
    response = Client().get(path, HTTP_X_FORWARDED_PROTO="https")
    cookies = [morsel.OutputString() for morsel in response.cookies.values()]
    return response.status_code, cookies, response.content.decode()


@override_settings(SECRET_KEY=STRONG_KEY, CLOUDPAYMENTS_API_SECRET="cp-secret-value", CLOUDPAYMENTS_PUBLIC_ID="pk")
@patch.object(Command, "fetch", live_fetch)
class CheckRuntimeTests(TestCase):
    def run_command(self):
        out = io.StringIO()
        call_command("check_runtime", stdout=out)
        return out.getvalue()

    def test_applied_settings_pass_and_secrets_are_not_printed(self):
        with patch("shop.management.commands.check_runtime.container_started_at", return_value=None):
            output = self.run_command()
        self.assertIn("ADMIN_REQUIRE_OTP", output)
        self.assertIn("надёжный", output)
        self.assertNotIn(STRONG_KEY, output)
        self.assertNotIn("cp-secret-value", output)

    def test_otp_in_file_but_not_on_running_server_fails(self):
        with (
            override_settings(ADMIN_REQUIRE_OTP=not settings.ADMIN_REQUIRE_OTP),
            patch("shop.management.commands.check_runtime.container_started_at", return_value=None),
            self.assertRaisesMessage(CommandError, "ADMIN_REQUIRE_OTP"),
        ):
            self.run_command()

    def test_insecure_cookie_and_debug_page_are_detected(self):
        def stale_server(_self, path):
            if path == "/admin/login/":
                return 200, ["csrftoken=abc; Path=/; SameSite=Lax"], '<input name="username">'
            return 404, [], "Using the URLconf defined in lekala_ppf.urls"

        with (
            override_settings(DEBUG=False, CSRF_COOKIE_SECURE=True, ADMIN_REQUIRE_OTP=False),
            patch.object(Command, "fetch", stale_server),
            patch("shop.management.commands.check_runtime.container_started_at", return_value=None),
            self.assertRaises(CommandError) as raised,
        ):
            self.run_command()
        self.assertIn("CSRF_COOKIE_SECURE", str(raised.exception))
        self.assertIn("DEBUG", str(raised.exception))

    def test_env_changed_after_container_start_fails(self):
        with tempfile.TemporaryDirectory() as base:
            env_file = Path(base) / "lekala_ppf" / ".env"
            env_file.parent.mkdir()
            env_file.write_text("DEBUG=False\n", encoding="utf8")
            changed = env_file.stat().st_mtime
            with override_settings(BASE_DIR=Path(base)):
                with patch("shop.management.commands.check_runtime.container_started_at", return_value=changed + 60):
                    self.run_command()
                with (
                    patch("shop.management.commands.check_runtime.container_started_at", return_value=changed - 60),
                    self.assertRaisesMessage(CommandError, "--force-recreate"),
                ):
                    self.run_command()

    @override_settings(DEBUG=False, SECRET_KEY="django-insecure-short")
    def test_weak_secret_key_fails_without_printing_it(self):
        with (
            patch("shop.management.commands.check_runtime.container_started_at", return_value=None),
            self.assertRaises(CommandError) as raised,
        ):
            self.run_command()
        self.assertIn("SECRET_KEY", str(raised.exception))
        self.assertNotIn("django-insecure-short", str(raised.exception))

    def test_unreachable_server_fails(self):
        def down(_self, path):
            raise ConnectionRefusedError

        with (
            patch.object(Command, "fetch", down),
            patch("shop.management.commands.check_runtime.container_started_at", return_value=None),
            self.assertRaisesMessage(CommandError, "не отвечает"),
        ):
            self.run_command()



class _CannedHandler(BaseHTTPRequestHandler):
    seen = []

    def do_GET(self):
        self.seen.append((self.path, self.headers["Host"], self.headers["X-Forwarded-Proto"]))
        status = 200 if self.path == "/admin/login/" else 404
        self.send_response(status)
        if status == 200:
            self.send_header("Set-Cookie", "csrftoken=abc; Secure; Path=/")
        self.end_headers()
        self.wfile.write(b'<link href="/static/django_otp/css/login.css">' if status == 200 else b"Not found")

    def log_message(self, *args):
        pass


class CheckRuntimeHttpTests(SimpleTestCase):
    """Настоящий HTTP-запрос urllib: адрес, Host из ALLOWED_HOSTS, X-Forwarded-Proto, Set-Cookie."""

    def test_fetch_reads_running_server_over_http(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _CannedHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            command = Command()
            command.base_url = f"http://127.0.0.1:{server.server_port}"
            with override_settings(SITE_URL="https://lpff.ru", ALLOWED_HOSTS=["lpff.ru"]):
                status, cookies, body = command.fetch("/admin/login/")
                missing_status, _, _ = command.fetch("/nope/")
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual((status, missing_status), (200, 404))
        self.assertEqual(cookies, ["csrftoken=abc; Secure; Path=/"])
        self.assertIn("django_otp/css/login", body)
        self.assertEqual(_CannedHandler.seen[0], ("/admin/login/", "lpff.ru", "https"))
