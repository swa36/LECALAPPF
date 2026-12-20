"""Помощники тестов, общие для приложений."""

from django_otp import DEVICE_ID_SESSION_KEY
from django_otp.plugins.otp_static.models import StaticDevice


def force_admin_login(client, user):
    """Вход сотрудника, подтверждённый одноразовым кодом: админка открыта и при ADMIN_REQUIRE_OTP=True."""
    client.force_login(user)
    device, _ = StaticDevice.objects.get_or_create(user=user, name="test")
    session = client.session
    session[DEVICE_ID_SESSION_KEY] = device.persistent_id
    session.save()
