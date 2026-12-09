import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string


logger = logging.getLogger(__name__)


def send_shop_email(template: str, to: list[str], context: dict) -> None:
    if not to:
        return
    base = f"shop/email/{template}"
    subject = " ".join(render_to_string(f"{base}.subject.txt", context).split())
    message = EmailMultiAlternatives(
        subject, render_to_string(f"{base}.txt", context), settings.DEFAULT_FROM_EMAIL, to,
    )
    message.attach_alternative(render_to_string(f"{base}.html", context), "text/html")
    message.send()


def send_account_email(template, user, context):
    try:
        send_shop_email(template, [user.email], {"first_name": user.first_name, **context})
    except OSError:
        # Ошибка доставки не меняет ответ API и не раскрывает адрес или ссылку сброса в журнале.
        logger.warning("Не удалось отправить письмо магазина (%s).", template)
