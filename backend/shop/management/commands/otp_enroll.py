"""Вход в админку с одноразовым кодом: телефон сотрудника и резервные коды.

    dc run --rm backend python manage.py otp_enroll <логин>              # первый телефон
    dc run --rm backend python manage.py otp_enroll <логин> --replace    # потерян или сменён телефон
    dc run --rm backend python manage.py otp_enroll <логин> --codes-only # новые резервные коды

QR и ключ показываются только в терминале сервера: в админке они скрыты (OTP_ADMIN_HIDE_SENSITIVE_DATA).
"""

import io
from base64 import b32encode

import segno
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django_otp.plugins.otp_static.models import StaticDevice, StaticToken
from django_otp.plugins.otp_totp.models import TOTPDevice

PHONE = "Телефон"
BACKUP = "Резервные коды"
ATTEMPTS = 3


class Command(BaseCommand):
    help = "Выдаёт сотруднику вход в админку с одноразовым кодом: QR для приложения и резервные коды."

    def add_arguments(self, parser):
        parser.add_argument("username")
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--replace", action="store_true", help="заменить телефон: старые устройства и коды удаляются")
        mode.add_argument("--codes-only", action="store_true", help="только выпустить новые резервные коды")
        parser.add_argument("--codes", type=int, default=10, help="сколько резервных кодов выпустить (по умолчанию 10)")

    def handle(self, username, replace, codes_only, codes, **options):
        if not 1 <= codes <= 20:
            raise CommandError("Резервных кодов — от 1 до 20.")
        user = get_user_model().objects.filter(username=username).first()
        if user is None or not user.is_active or not user.is_staff:
            raise CommandError(f"Активный сотрудник «{username}» не найден.")
        phones = TOTPDevice.objects.filter(user=user)

        with transaction.atomic():
            if codes_only:
                if not phones.filter(confirmed=True).exists():
                    raise CommandError("У сотрудника нет телефона: сначала выполните команду без --codes-only.")
            else:
                if phones.exists() and not replace:
                    raise CommandError("Телефон уже выдан. Для замены телефона добавьте --replace.")
                phones.delete()
                device = TOTPDevice.objects.create(user=user, name=PHONE, confirmed=False)
                self.show(device)
                self.confirm(device)
            tokens = self.issue_codes(user, codes)

        self.stdout.write("")
        self.stdout.write("Резервные коды (каждый действует один раз, храните отдельно от телефона):")
        for token in tokens:
            self.stdout.write(f"    {token}")
        self.stdout.write(self.style.SUCCESS(f"Готово: вход {username} защищён одноразовым кодом."))

    def show(self, device):
        qr = io.StringIO()
        segno.make(device.config_url, error="m").terminal(out=qr, compact=True)
        self.stdout.write("Отсканируйте QR в приложении-аутентификаторе (Яндекс Ключ, Google Authenticator и т. п.):")
        self.stdout.write(qr.getvalue())
        self.stdout.write(f"Или введите ключ вручную: {b32encode(device.bin_key).decode()}")

    def confirm(self, device):
        # Без проверки кода сотрудник может уйти с неработающей записью и не войти после включения проверки.
        for _ in range(ATTEMPTS):
            try:
                token = input("Код из приложения: ").strip()
            except EOFError:
                raise CommandError("Нужен интерактивный терминал: запустите команду без перенаправления ввода.") from None
            if device.verify_token(token):
                device.confirmed = True
                device.save(update_fields=["confirmed"])
                return
            self.stderr.write("Код не подошёл. Проверьте время на телефоне и введите новый код.")
        raise CommandError("Код не подтверждён, устройство не сохранено.")

    def issue_codes(self, user, count):
        StaticDevice.objects.filter(user=user).delete()
        backup = StaticDevice.objects.create(user=user, name=BACKUP)
        tokens = [StaticToken.random_token() for _ in range(count)]
        StaticToken.objects.bulk_create(StaticToken(device=backup, token=token) for token in tokens)
        return tokens
