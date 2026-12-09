"""За nginx с HTTPS Django получает запрос по HTTP: схема берётся из X-Forwarded-Proto."""
from django.test import Client, TestCase


class HttpsBehindProxyTest(TestCase):
    def test_csrf_origin_check_passes_for_https_site_behind_proxy(self):
        client = Client(enforce_csrf_checks=True)
        client.get("/api/v1/account/csrf/", HTTP_HOST="testserver", HTTP_X_FORWARDED_PROTO="https")
        token = client.cookies["csrftoken"].value
        response = client.post(
            "/api/v1/account/login/",
            {"email": "nobody@example.test", "password": "x"},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
            HTTP_ORIGIN="https://testserver",
            HTTP_REFERER="https://testserver/login/",
            HTTP_HOST="testserver",
            HTTP_X_FORWARDED_PROTO="https",
        )
        self.assertNotEqual(response.status_code, 403)
        self.assertEqual(response.status_code, 400)
