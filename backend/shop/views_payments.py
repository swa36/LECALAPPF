import json
import logging
from decimal import Decimal, InvalidOperation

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

from .accounts import AccountErrorSerializer
from .emails import send_payment_problem_email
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


def _cloudpayments_code(body, content_type):
    """Код ответа CloudPayments, заказ (если нашёлся) и данные уведомления."""
    order, data = None, {}
    try:
        if content_type.split(";", 1)[0].strip().lower() == "application/json":
            data = json.loads(body.decode("utf-8"), parse_float=Decimal)
        else:
            data = QueryDict(body, encoding="utf-8").dict()
    except (UnicodeDecodeError, ValueError):
        return 10, order, data
    if not isinstance(data, dict):
        return 10, order, {}

    number = data.get("InvoiceId")
    if not isinstance(number, str) or not number or len(number) > 23:
        return 10, order, data
    order = SiteOrder.objects.filter(number=number).first()
    if order is None:
        return 10, order, data
    if "AccountId" in data and data["AccountId"] != order.email:
        return 11, order, data
    try:
        amount = Decimal(str(data.get("Amount")))
    except InvalidOperation:
        return 12, order, data
    if not amount.is_finite() or amount <= 0 or amount != order.total or data.get("Currency", "RUB") != "RUB":
        return 12, order, data

    raw_id = data.get("TransactionId")
    if not isinstance(raw_id, (str, int)) or isinstance(raw_id, bool):
        return 13, order, data
    raw_id = str(raw_id)
    if not raw_id.isascii() or not raw_id.isdecimal() or len(raw_id) > 64:
        return 13, order, data
    transaction_id = raw_id.lstrip("0")
    if not transaction_id:
        return 13, order, data
    if data.get("Status") != "Completed" or data.get("OperationType", "Payment") != "Payment":
        return 13, order, data
    if mark_paid(order, amount, transaction_id):
        return 0, order, data
    order.refresh_from_db(fields=("status", "payment_transaction_id"))
    if order.status == SiteOrder.Status.PAID and order.payment_transaction_id == transaction_id:
        return 0, order, data
    return 13, order, data


def _report_rejected_payment(code, order, data):
    # Уведомление Pay приходит после списания: отказ не возвращает деньги покупателю.
    transaction_id = str(data.get("TransactionId", ""))[:64]
    number = order.number if order else str(data.get("InvoiceId", ""))[:32]
    logger.error(
        "CloudPayments: оплата отклонена, код %s, заказ %s, транзакция %s, сумма %s.",
        code, number or "—", transaction_id or "—", str(data.get("Amount", ""))[:32] or "—",
    )
    if order is not None:
        send_payment_problem_email(order, code, transaction_id, str(data.get("Amount", ""))[:32])


class CloudPaymentsWebhookView(APIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)

    @extend_schema(
        parameters=[OpenApiParameter("Content-HMAC", str, OpenApiParameter.HEADER, required=True)],
        request={
            "application/json": CloudPaymentsNotificationSerializer,
            "application/x-www-form-urlencoded": CloudPaymentsNotificationSerializer,
        },
        responses=CloudPaymentsResponseSerializer,
    )
    def post(self, request):
        body = request.body
        if not valid_cloudpayments_signature(body, request.headers.get("Content-HMAC", "")):
            logger.warning("CloudPayments: уведомление с неверной подписью отклонено.")
            return Response({"code": 13})
        code, order, data = _cloudpayments_code(body, request.content_type)
        if code:
            _report_rejected_payment(code, order, data)
        return Response({"code": code})
