import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse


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


def send_order_created_emails(order):
    context = {
        "order": order,
        "items": list(order.items.all()),
        "admin_url": settings.SITE_URL.rstrip("/") + reverse("admin:shop_siteorder_change", args=[order.pk]),
    }
    for template, recipients in (
        ("order_created", [order.email]),
        ("order_created_manager", settings.SHOP_MANAGER_EMAILS),
    ):
        try:
            send_shop_email(template, recipients, context)
        except OSError:
            logger.warning("Не удалось отправить письмо о заказе %s (%s).", order.number, template)


def send_order_paid_emails(order):
    context = {"order": order}
    for recipients in ([order.email], settings.SHOP_MANAGER_EMAILS):
        try:
            send_shop_email("order_paid", recipients, context)
        except OSError:
            logger.warning("Не удалось отправить письмо об оплате заказа %s.", order.number)


def send_payment_problem_email(order, code, transaction_id, amount):
    reasons = {
        11: "e-mail плательщика не совпал с заказом",
        12: "сумма или валюта не совпали с заказом",
        13: "заказ уже оплачен, отменён, оплачивается по счёту или платёж не завершён",
    }
    context = {
        "order": order, "code": code, "reason": reasons.get(code, "неизвестная причина"),
        "transaction_id": transaction_id or "—", "amount": amount or "—",
        "admin_url": settings.SITE_URL.rstrip("/") + reverse("admin:shop_siteorder_change", args=[order.pk]),
    }
    try:
        send_shop_email("payment_problem_manager", settings.SHOP_MANAGER_EMAILS, context)
    except OSError:
        logger.warning("Не удалось отправить письмо о проблеме с оплатой заказа %s.", order.number)
