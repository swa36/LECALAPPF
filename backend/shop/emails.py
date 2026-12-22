import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse


logger = logging.getLogger(__name__)

# Контакты в подвале писем — те же, что на сайте (frontend/app/utils/site.ts).
SHOP_CONTACTS = {
    "phone": "+7 (900) 572-92-29",
    "phone_href": "tel:+79005729229",
    "email": "info@lekalappf.ru",
    "hours": "Пн–Пт 9:00–18:00",
    "address": "248008, Калуга, ул. Механизаторов, 40",
    "telegram": "https://t.me/79005729229",
    "whatsapp": "https://wa.me/79005729229",
    "vk": "https://vk.com/lekalappf",
}


def _site_url():
    return settings.SITE_URL.rstrip("/")


def send_shop_email(template: str, to: list[str], context: dict, attachments=()) -> None:
    if not to:
        return
    site_url = _site_url()
    context = {
        "site_url": site_url, "account_url": f"{site_url}/account/",
        "shop": {**SHOP_CONTACTS, "site": site_url.split("://", 1)[-1]}, "is_test": False,
        **context,
    }
    base = f"shop/email/{template}"
    subject = " ".join(render_to_string(f"{base}.subject.txt", context).split())
    if context["is_test"]:
        subject = f"[Тест] {subject}"
    message = EmailMultiAlternatives(
        subject, render_to_string(f"{base}.txt", context), settings.DEFAULT_FROM_EMAIL, to,
    )
    message.attach_alternative(render_to_string(f"{base}.html", context), "text/html")
    for filename, content, mimetype in attachments:
        message.attach(filename, content, mimetype)
    message.send()


def send_account_email(template, user, context):
    try:
        send_shop_email(template, [user.email], {"first_name": user.first_name, **context})
    except OSError:
        # Ошибка доставки не меняет ответ API и не раскрывает адрес или ссылку сброса в журнале.
        logger.warning("Не удалось отправить письмо магазина (%s).", template)


def invoice_attachment(order, items=None):
    """PDF-счёт для письма покупателю, если заказ оплачивается по счёту и реквизиты заполнены."""
    from .invoice import build_invoice_pdf
    from .models import InvoiceSettings, SiteOrder

    if order.payment_method != SiteOrder.PaymentMethod.INVOICE:
        return None
    requisites = InvoiceSettings.objects.filter(pk=1).first()
    if requisites is None:
        return None
    try:
        pdf = build_invoice_pdf(order, requisites, items=items)
    except Exception:
        # Без вложения письмо всё равно уходит: счёт доступен на странице заказа.
        logger.exception("Не удалось собрать счёт для письма о заказе %s.", order.number)
        return None
    return f"schet_{order.number}.pdf", pdf.getvalue(), "application/pdf"


def order_created_context(order, items):
    return {
        "order": order,
        "items": items,
        "admin_url": _site_url() + reverse("admin:shop_siteorder_change", args=[order.pk or 0]),
    }


def send_order_created_emails(order):
    items = list(order.items.all())
    context = order_created_context(order, items)
    invoice = invoice_attachment(order, items)
    for template, recipients, attachments in (
        ("order_created", [order.email], [invoice] if invoice else []),
        ("order_created_manager", settings.SHOP_MANAGER_EMAILS, []),
    ):
        try:
            send_shop_email(
                template, recipients, {**context, "invoice_attached": bool(attachments)}, attachments,
            )
        except OSError:
            logger.warning("Не удалось отправить письмо о заказе %s (%s).", order.number, template)


def send_order_paid_emails(order):
    context = {"order": order}
    for recipients in ([order.email], settings.SHOP_MANAGER_EMAILS):
        try:
            send_shop_email("order_paid", recipients, context)
        except OSError:
            logger.warning("Не удалось отправить письмо об оплате заказа %s.", order.number)


def send_payment_problem_email(order, code, reason, transaction_id, amount):
    context = {
        "order": order, "code": code, "reason": reason,
        "transaction_id": transaction_id or "—", "amount": amount or "—",
        "admin_url": _site_url() + reverse("admin:shop_siteorder_change", args=[order.pk]),
    }
    # OSError не глушим: обработчик Pay попросит CloudPayments повторить уведомление.
    send_shop_email("payment_problem_manager", settings.SHOP_MANAGER_EMAILS, context)


def send_unknown_payment_email(invoice_id, transaction_id, amount):
    """Подписанная оплата без заказа на сайте: деньги настоящие, нужен возврат или поиск заказа."""
    send_shop_email("payment_unknown_manager", settings.SHOP_MANAGER_EMAILS, {
        "invoice_id": invoice_id or "—", "transaction_id": transaction_id or "—", "amount": amount or "—",
    })
