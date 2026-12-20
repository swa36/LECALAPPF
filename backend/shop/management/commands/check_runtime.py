"""Какие настройки действуют на самом деле. Значения секретов не выводятся.

    dc exec backend python manage.py check_runtime

Команда — новый процесс: настройки она читает из текущего backend.env. Работающий gunicorn
мог запуститься со старым файлом, поэтому он проверяется по ответам на 127.0.0.1:8000:
страница входа в админку с одноразовым кодом, флаг Secure у cookie, отладочная страница 404.
Тестовый режим CloudPayments снаружи не виден: для него — сверка времени изменения
backend.env и запуска контейнера. Любое расхождение — код выхода 1.
"""

import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.urls import reverse

# Требования Django к SECRET_KEY (security.W009).
SECRET_KEY_MIN_LENGTH = 50
SECRET_KEY_MIN_UNIQUE = 5
PROBE_404 = "/__check-runtime-404__/"


def secret_key_strong(key):
    return (
        len(key) >= SECRET_KEY_MIN_LENGTH
        and len(set(key)) >= SECRET_KEY_MIN_UNIQUE
        and not key.startswith("django-insecure-")
    )


def container_started_at():
    """Время запуска PID 1 (init контейнера) или None вне Linux."""
    try:
        boot = next(
            int(line.split()[1]) for line in Path("/proc/stat").read_text().splitlines() if line.startswith("btime ")
        )
        # Имя процесса в скобках может содержать пробелы: поля считаем после «)».
        fields = Path("/proc/1/stat").read_text().rsplit(")", 1)[1].split()
        return boot + int(fields[19]) / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, StopIteration, IndexError):
        return None


class Command(BaseCommand):
    help = "Показывает действующие настройки без секретов и сверяет их с работающим сервером."

    def add_arguments(self, parser):
        parser.add_argument("--url", default="http://127.0.0.1:8000", help="адрес gunicorn (по умолчанию 127.0.0.1:8000)")

    def handle(self, url, **options):
        self.problems = []
        self.base_url = url.rstrip("/")
        self.show_file_settings()
        self.check_env_age()
        self.check_live_server()
        if self.problems:
            raise CommandError("Настройки не применены или небезопасны:\n  - " + "\n  - ".join(self.problems))
        self.stdout.write(self.style.SUCCESS("Работающий сервер использует эти настройки."))

    def show_file_settings(self):
        rows = {
            "DEBUG": settings.DEBUG,
            "ADMIN_REQUIRE_OTP": settings.ADMIN_REQUIRE_OTP,
            "CLOUDPAYMENTS_ALLOW_TEST_MODE": settings.CLOUDPAYMENTS_ALLOW_TEST_MODE,
            "SESSION_COOKIE_SECURE": settings.SESSION_COOKIE_SECURE,
            "CSRF_COOKIE_SECURE": settings.CSRF_COOKIE_SECURE,
            "ALLOWED_HOSTS": ", ".join(settings.ALLOWED_HOSTS),
            "CSRF_TRUSTED_ORIGINS": ", ".join(settings.CSRF_TRUSTED_ORIGINS) or "—",
            "SITE_URL": settings.SITE_URL,
            "SECRET_KEY": "надёжный" if secret_key_strong(settings.SECRET_KEY) else "СЛАБЫЙ",
            "CloudPayments": "ключи заданы" if settings.CLOUDPAYMENTS_PUBLIC_ID and settings.CLOUDPAYMENTS_API_SECRET
            else "ключей нет — оплата картой выключена",
        }
        self.stdout.write("Настройки из backend.env:")
        for name, value in rows.items():
            self.stdout.write(f"  {name:<30} {value}")
        if settings.CLOUDPAYMENTS_ALLOW_TEST_MODE and not settings.DEBUG:
            self.stdout.write(self.style.WARNING(
                "  Тестовые платежи оплачивают заказы: только на время приёмки, затем False."
            ))
        if not settings.DEBUG and not secret_key_strong(settings.SECRET_KEY):
            self.problems.append("SECRET_KEY слабый: нужно не меньше 50 символов без префикса django-insecure-")

    def check_env_age(self):
        env_file = Path(settings.BASE_DIR) / "lekala_ppf" / ".env"
        started = container_started_at()
        if started is None or not env_file.exists():
            self.stdout.write("Время запуска контейнера не определить: проверка свежести backend.env пропущена.")
            return
        changed = env_file.stat().st_mtime
        if changed > started:
            self.problems.append(
                f"backend.env изменён ({time.strftime('%d.%m %H:%M', time.localtime(changed))}) после запуска "
                "контейнера: dc up -d --no-deps --force-recreate backend celery celerybeat"
            )

    def fetch(self, path):
        """Статус, заголовки Set-Cookie и текст ответа работающего gunicorn (без nginx)."""
        host = urlsplit(settings.SITE_URL).hostname or ""
        if host not in settings.ALLOWED_HOSTS:
            host = next((h for h in settings.ALLOWED_HOSTS if h not in ("*", "") and not h.startswith(".")), "localhost")
        request = urllib.request.Request(
            self.base_url + path, headers={"Host": host, "X-Forwarded-Proto": "https"},
        )
        try:
            response = urllib.request.urlopen(request, timeout=10)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            return response.status, response.headers.get_all("Set-Cookie") or [], response.read().decode(errors="replace")

    def check_live_server(self):
        try:
            status, cookies, body = self.fetch(reverse("admin:login"))
            debug_status, _, debug_body = self.fetch(PROBE_404)
        except (OSError, ValueError) as error:
            self.problems.append(f"сервер {self.base_url} не отвечает ({type(error).__name__})")
            return
        if status != 200:
            self.problems.append(f"вход в админку отвечает {status}")
            return
        live = {
            # Вход django-otp двухшаговый: поле кода появляется после пароля, а стиль — сразу.
            "ADMIN_REQUIRE_OTP": "django_otp/css/login" in body,
            "CSRF_COOKIE_SECURE": any(
                cookie.startswith(f"{settings.CSRF_COOKIE_NAME}=") and "secure" in cookie.lower() for cookie in cookies
            ),
            "DEBUG": debug_status == 404 and "Using the URLconf" in debug_body,
        }
        self.stdout.write("Работающий сервер:")
        for name, value in live.items():
            self.stdout.write(f"  {name:<30} {value}")
            if value != getattr(settings, name):
                self.problems.append(
                    f"{name}: в backend.env {getattr(settings, name)}, у работающего сервера {value} — "
                    "dc up -d --no-deps --force-recreate backend celery celerybeat"
                )
