import hashlib
import json
import logging
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.cache import cache
from django.http import FileResponse, Http404, QueryDict
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from reportlab.pdfbase.pdfdoc import PDFError
from reportlab.platypus.doctemplate import LayoutError
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .accounts import AccountErrorSerializer, AccountRateThrottle
from .emails import send_payment_problem_email, send_unknown_payment_email
from .invoice import InvoiceUnavailable, build_invoice_pdf
from .models import InvoiceSettings, SiteOrder
from .payments import build_payment_data, cloudpayments_public_id, mark_paid, valid_cloudpayments_signature


logger = logging.getLogger(__name__)
ORDER_NOT_FOUND = "Заказ не найден."


class PublicOrderItemSerializer(serializers.Serializer):
    name = serializers.CharField()
    quantity = serializers.IntegerField()
    price = serializers.DecimalField(max_digits=10, decimal_places=2)


class PublicOrderSerializer(serializers.Serializer):
    number = serializers.CharField()
    status = serializers.ChoiceField(choices=SiteOrder.Status.choices)
    total = serializers.DecimalField(max_digits=24, decimal_places=2)
    items = PublicOrderItemSerializer(many=True)


class ReceiptLineSerializer(serializers.Serializer):
    label = serializers.CharField()
    price = serializers.DecimalField(max_digits=24, decimal_places=2)
    quantity = serializers.IntegerField()
    amount = serializers.DecimalField(max_digits=24, decimal_places=2)
    vat = serializers.IntegerField(allow_null=True)
    method = serializers.IntegerField()
    object = serializers.IntegerField()


class ReceiptAmountsSerializer(serializers.Serializer):
    electronic = serializers.DecimalField(max_digits=24, decimal_places=2)


class ReceiptSerializer(serializers.Serializer):
    Items = ReceiptLineSerializer(many=True)
    taxationSystem = serializers.IntegerField()
    email = serializers.EmailField()
    phone = serializers.CharField()
    amounts = ReceiptAmountsSerializer()


class PaymentOptionsSerializer(serializers.Serializer):
    public_id = serializers.CharField(allow_null=True)


class PaymentDataSerializer(serializers.Serializer):
    public_id = serializers.CharField()
    description = serializers.CharField()
    amount = serializers.DecimalField(max_digits=24, decimal_places=2)
    currency = serializers.ChoiceField(choices=("RUB",))
    invoice_id = serializers.CharField()
    account_id = serializers.EmailField()
    receipt = ReceiptSerializer()


class CloudPaymentsNotificationSerializer(serializers.Serializer):
    InvoiceId = serializers.CharField(max_length=23)
    Amount = serializers.DecimalField(max_digits=24, decimal_places=2)
    TransactionId = serializers.CharField(max_length=64)
    AccountId = serializers.EmailField(required=False)
    Currency = serializers.CharField(required=False)
    Status = serializers.CharField()
    OperationType = serializers.CharField(required=False)


class CloudPaymentsResponseSerializer(serializers.Serializer):
    code = serializers.IntegerField()


class PaymentOptionsView(APIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)

    @extend_schema(responses=PaymentOptionsSerializer)
    def get(self, request):
        return Response(PaymentOptionsSerializer({"public_id": cloudpayments_public_id()}).data)


@method_decorator(never_cache, name="dispatch")
class OrderPaymentView(APIView):
    throttle_classes = [AccountRateThrottle]
    throttle_scope = "payment_access"

    def permission_denied(self, request, message=None, code=None):
        raise Http404(ORDER_NOT_FOUND)

    def get_order(self, request, *, number=None, token=None):
        orders = SiteOrder.objects.prefetch_related("items")
        if token is not None:
            order = orders.filter(payment_token=token).first()
        elif request.user.is_authenticated:
            order = orders.filter(number=number, user=request.user).first()
        else:
            raise Http404(ORDER_NOT_FOUND)
        if order is None or (token is not None and not order.payment_link_valid):
            raise Http404(ORDER_NOT_FOUND)
        return order

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Referrer-Policy"] = "no-referrer"
        response["X-Robots-Tag"] = "noindex"
        return response


class PublicOrderView(OrderPaymentView):
    authentication_classes = ()
    # Страницу /pay/<token>/ запрашивает SSR Nuxt без адреса покупателя: лимит по IP стал бы общим
    # для всех покупателей. Токен UUID4 не подобрать, а PDF и данные оплаты ограничены отдельно.
    throttle_classes = ()

    @extend_schema(responses={200: PublicOrderSerializer, 404: AccountErrorSerializer})
    def get(self, request, token):
        return Response(PublicOrderSerializer(self.get_order(request, token=token)).data)


class PaymentDataView(OrderPaymentView):
    @extend_schema(responses={
        200: PaymentDataSerializer, 404: AccountErrorSerializer, 409: AccountErrorSerializer,
        503: AccountErrorSerializer,
    })
    def get(self, request, number=None, token=None):
        order = self.get_order(request, number=number, token=token)
        if order.status != SiteOrder.Status.NEW or order.payment_method != SiteOrder.PaymentMethod.CARD:
            return Response({"detail": "Оплата картой для этого заказа недоступна."}, status=status.HTTP_409_CONFLICT)
        if order.receipt_consent_at is None:
            return Response({"detail": "Нет согласия на кассовый чек."}, status=status.HTTP_409_CONFLICT)
        public_id = cloudpayments_public_id()
        if public_id is None:
            return Response({"detail": "Онлайн-оплата временно недоступна."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        try:
            data = build_payment_data(order, public_id)
        except ValueError:
            logger.warning("Не удалось собрать чек для заказа %s.", order.number)
            return Response({"detail": "Оплата заказа временно недоступна."}, status=status.HTTP_409_CONFLICT)
        return Response(PaymentDataSerializer(data).data)


class InvoiceView(OrderPaymentView):
    def perform_content_negotiation(self, request, force=False):
        # Успешный ответ отдаёт PDF напрямую, а ошибки используют JSON.
        return super().perform_content_negotiation(request, force=True)

    @extend_schema(responses={(200, "application/pdf"): OpenApiTypes.BINARY, 404: AccountErrorSerializer})
    def get(self, request, number=None, token=None):
        order = self.get_order(request, number=number, token=token)
        requisites = InvoiceSettings.objects.filter(pk=1).first()
        if requisites is None:
            raise Http404(ORDER_NOT_FOUND)
        try:
            pdf = build_invoice_pdf(order, requisites)
        except InvoiceUnavailable:
            raise Http404(ORDER_NOT_FOUND) from None
        except (OSError, ValueError, LayoutError, PDFError):
            logger.exception("Не удалось сформировать счёт для заказа %s.", order.number)
            raise Http404(ORDER_NOT_FOUND) from None
        return FileResponse(pdf, as_attachment=True, filename=f"schet_{order.number}.pdf", content_type="application/pdf")


# Причина отказа → код ответа на Check и пояснение для менеджера.
REJECTIONS = {
    "unknown_order": (10, "заказ не найден"),
    "test_mode": (13, "тестовый платёж: на рабочем сайте тестовые оплаты заказы не оплачивают"),
    "account": (11, "e-mail плательщика не совпал с заказом"),
    "amount": (12, "сумма или валюта не совпали с заказом"),
    "transaction": (13, "некорректный номер транзакции"),
    "operation": (13, "платёж не завершён или это не оплата"),
    "order_state": (13, "заказ уже оплачен, отменён, оплачивается по счёту или нет согласия на чек"),
}
REJECTION_EMAIL_TTL = 30 * 24 * 3600


def _notification_data(body, content_type):
    try:
        if content_type.split(";", 1)[0].strip().lower() == "application/json":
            data = json.loads(body.decode("utf-8"), parse_float=Decimal)
        else:
            data = QueryDict(body, encoding="utf-8").dict()
    except (UnicodeDecodeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _test_mode(data):
    # Bit 1/0 в форме, true/false или 1/0 в JSON.
    return str(data.get("TestMode", "0")).strip().lower() not in ("0", "false", "")


def _order_payable(order):
    return (
        order.status == SiteOrder.Status.NEW
        and order.payment_method == SiteOrder.PaymentMethod.CARD
        and order.receipt_consent_at is not None
    )


def _check_notification(data, *, final):
    """Причина отказа (или None), заказ, сумма и транзакция. final — Pay: деньги уже списаны."""
    number = data.get("InvoiceId")
    order = None
    if isinstance(number, str) and number and len(number) <= 23:
        order = SiteOrder.objects.filter(number=number).first()
    if order is None:
        return "unknown_order", None, None, None
    if _test_mode(data) and not settings.CLOUDPAYMENTS_ALLOW_TEST_MODE:
        return "test_mode", order, None, None
    if "AccountId" in data and data["AccountId"] != order.email:
        return "account", order, None, None
    try:
        amount = Decimal(str(data.get("Amount")))
    except InvalidOperation:
        return "amount", order, None, None
    if not amount.is_finite() or amount <= 0 or amount != order.total or data.get("Currency", "RUB") != "RUB":
        return "amount", order, None, None

    raw_id = data.get("TransactionId")
    if not isinstance(raw_id, (str, int)) or isinstance(raw_id, bool):
        return "transaction", order, amount, None
    raw_id = str(raw_id)
    if not raw_id.isascii() or not raw_id.isdecimal() or len(raw_id) > 64:
        return "transaction", order, amount, None
    transaction_id = raw_id.lstrip("0")
    if not transaction_id:
        return "transaction", order, amount, None
    if data.get("OperationType", "Payment") != "Payment":
        return "operation", order, amount, transaction_id
    if final and data.get("Status") != "Completed":
        return "operation", order, amount, transaction_id
    # Pay по уже оплаченному этой же транзакцией заказу — повтор уведомления, а не отказ.
    if not final and not _order_payable(order):
        return "order_state", order, amount, transaction_id
    return None, order, amount, transaction_id


def _pay(data):
    """Причина отказа Pay или None, если заказ оплачен этой транзакцией."""
    reason, order, amount, transaction_id = _check_notification(data, final=True)
    if reason:
        return reason, order
    if mark_paid(order, amount, transaction_id):
        return None, order
    order.refresh_from_db(fields=("status", "payment_transaction_id"))
    if order.status == SiteOrder.Status.PAID and order.payment_transaction_id == transaction_id:
        return None, order
    return "order_state", order


def _report_rejected_payment(reason, order, data):
    """Лог и письмо менеджерам. False — письмо не ушло: CloudPayments должен повторить уведомление."""
    # Уведомление Pay приходит после списания: отказ не возвращает деньги покупателю.
    code, text = REJECTIONS[reason]
    transaction_id = str(data.get("TransactionId", ""))[:64]
    number = order.number if order else str(data.get("InvoiceId", ""))[:32]
    amount = str(data.get("Amount", ""))[:32]
    logger.error(
        "CloudPayments: оплата не принята (%s), заказ %s, транзакция %s, сумма %s.",
        reason, number or "—", transaction_id or "—", amount or "—",
    )
    # Отметку ставим только после отправки: повтор уведомления не шлёт второе письмо,
    # а сбой почты не подавляет следующую попытку.
    key = "cloudpayments:notified:" + hashlib.sha256(f"{number}:{transaction_id}:{reason}".encode()).hexdigest()
    try:
        if cache.get(key):
            return True
    except Exception:  # Redis недоступен: лучше повторное письмо, чем ни одного.
        logger.warning("CloudPayments: кеш недоступен, письмо о платеже %s без проверки повтора.", number or "—")
    try:
        if order is None:
            send_unknown_payment_email(number, transaction_id, amount)
        else:
            send_payment_problem_email(order, code, text, transaction_id, amount)
    except OSError:
        logger.warning("CloudPayments: письмо о платеже %s не отправлено, ждём повтора уведомления.", number or "—")
        return False
    try:
        cache.set(key, 1, REJECTION_EMAIL_TTL)
    except Exception:
        logger.warning("CloudPayments: кеш недоступен, отметка о письме по платежу %s не сохранена.", number or "—")
    return True


class CloudPaymentsNotificationView(APIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)

    def signed_data(self, request):
        if not valid_cloudpayments_signature(request.body, request.headers.get("Content-HMAC", "")):
            logger.warning("CloudPayments: уведомление с неверной подписью отклонено.")
            return None
        return _notification_data(request.body, request.content_type)


NOTIFICATION_SCHEMA = {
    "parameters": [OpenApiParameter("Content-HMAC", str, OpenApiParameter.HEADER, required=True)],
    "request": {
        "application/json": CloudPaymentsNotificationSerializer,
        "application/x-www-form-urlencoded": CloudPaymentsNotificationSerializer,
    },
    "responses": CloudPaymentsResponseSerializer,
}


class CloudPaymentsCheckView(CloudPaymentsNotificationView):
    """Check приходит до списания: отказ отклоняет платёж, деньги не уходят."""

    @extend_schema(**NOTIFICATION_SCHEMA)
    def post(self, request):
        data = self.signed_data(request)
        if data is None:
            return Response({"code": 13})
        reason, order, _, _ = _check_notification(data, final=False)
        if reason:
            logger.warning(
                "CloudPayments: платёж отклонён до списания (%s), заказ %s.",
                reason, order.number if order else str(data.get("InvoiceId", ""))[:32] or "—",
            )
            return Response({"code": REJECTIONS[reason][0]})
        return Response({"code": 0})


class CloudPaymentsWebhookView(CloudPaymentsNotificationView):
    """Pay приходит после списания. На любой ответ, кроме {"code": 0}, CloudPayments повторяет
    уведомление до 100 раз (через 1, 2, 5, 10, 30 минут). Отказ виден в логе и одном письме
    менеджерам; пока письмо не ушло, отвечаем ненулевым кодом — повтор и есть очередь отправки."""

    @extend_schema(**NOTIFICATION_SCHEMA)
    def post(self, request):
        data = self.signed_data(request)
        if data is None:
            # Неверная подпись — скорее всего, сменили секрет: повторы дойдут после исправления.
            return Response({"code": 13})
        reason, order = _pay(data)
        if reason and not _report_rejected_payment(reason, order, data):
            return Response({"code": 13})
        return Response({"code": 0})
