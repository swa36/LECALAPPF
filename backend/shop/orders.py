import logging
import threading

from django.conf import settings
from django.core.cache import cache
from django.contrib.auth import login
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.vary import vary_on_cookie
from drf_spectacular.utils import OpenApiResponse, PolymorphicProxySerializer, extend_schema
from kombu.exceptions import OperationalError
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from delivery.clients import DeliveryUnavailable
from delivery.destination import (
    CITY_GUID_PATTERN, COUNTRY_CHOICES, DOMESTIC, LocationSerializer, apiship_destination, points_cache_key,
)
from delivery.models import CDEK_PROVIDER, DeliverySettings, allowed_providers
from delivery.tariffs import find_tariff
from delivery.views import POINTS_CACHE_TTL, DeliveryServiceUnavailable, UNAVAILABLE, _get_points

from .accounts import (
    AccountEmailSerializer, AccountErrorSerializer, AccountRateThrottle, AccountView, LOGIN_REQUIRED, ProfileSerializer,
    EMAIL_REGISTERED_AT_CHECKOUT, EmailRegisteredErrorSerializer, create_customer_account, email_registered,
    generate_password, has_personal_data_consent, record_personal_data_consent, send_welcome_email,
)
from .cart import CART_TOKEN, FIELD_ERRORS, ZERO, CartViewSerializer, cart_snapshot, get_cart, merge_guest_cart
from .email_domains import is_allowed_email_domain
from .emails import send_order_created_emails
from .models import Customer, SiteOrder, SiteOrderItem
from .pricing import is_wholesale
from .tasks import send_order_created_emails_task, send_site_order_to_1c


logger = logging.getLogger(__name__)


class OrderDeliveryInputSerializer(serializers.Serializer):
    method = serializers.ChoiceField(choices=SiteOrder.DeliveryMethod.choices)
    country = serializers.ChoiceField(choices=COUNTRY_CHOICES, default=DOMESTIC, help_text="Страна доставки.")
    city_guid = serializers.RegexField(
        CITY_GUID_PATTERN, required=False, max_length=64,
        error_messages={"invalid": "Некорректный идентификатор города."},
    )
    city = serializers.CharField(required=False, max_length=255)
    address = serializers.CharField(required=False, max_length=500)
    point_code = serializers.CharField(required=False, max_length=255)
    point_address = serializers.CharField(required=False, max_length=500)
    provider = serializers.SlugField(required=False, max_length=30, help_text="Ключ ТК; без него — СДЭК.")
    tariff_id = serializers.IntegerField(
        required=False, min_value=1, max_value=2**63 - 1,
        help_text="Тариф для примерной стоимости. Не найден — заказ сохраняется без цены доставки.",
    )

    def validate(self, attrs):
        method = attrs["method"]
        if method == SiteOrder.DeliveryMethod.PICKUP:
            return attrs
        location_field = "address"
        if method == SiteOrder.DeliveryMethod.POINT:
            # Пункт из списка служб или, если списка нет, адрес пункта, который проверит менеджер.
            location_field = "point_address" if "point_code" not in attrs and "point_address" in attrs else "point_code"
        required = ("city", "city_guid", location_field)
        errors = {field: "Заполните это поле." for field in required if field not in attrs}
        if errors:
            raise serializers.ValidationError(errors)
        location = LocationSerializer(data={field: attrs[field] for field in ("country", "city_guid", "city")})
        location.is_valid(raise_exception=True)
        return {**attrs, **location.validated_data}


class CreateSiteOrderSerializer(ProfileSerializer, AccountEmailSerializer):
    idempotency_key = serializers.UUIDField()
    delivery = OrderDeliveryInputSerializer()
    comment = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    payment_method = serializers.ChoiceField(choices=SiteOrder.PaymentMethod.choices)
    expected_total = serializers.DecimalField(
        max_digits=24, decimal_places=2, min_value=ZERO, help_text="Ожидаемая сумма товаров — к оплате; доставка оплачивается при получении.",
    )
    receipt_consent = serializers.BooleanField(required=False)
    personal_data_consent = serializers.BooleanField(
        required=False, help_text="Обязательно, если покупатель ещё не давал согласие (см. personal_data_consent в профиле).",
    )

    def validate(self, attrs):
        request = self.context.get("request")
        if not attrs.get("personal_data_consent") and not has_personal_data_consent(getattr(request, "user", None)):
            raise serializers.ValidationError(
                {"personal_data_consent": "Подтвердите согласие на обработку персональных данных."},
            )
        if attrs["payment_method"] == SiteOrder.PaymentMethod.INVOICE:
            errors = {field: "Заполните это поле для выставления счёта."
                      for field in ("inn", "organization") if not attrs.get(field)}
        else:
            errors = {} if attrs.get("receipt_consent") else {
                "receipt_consent": "Подтвердите согласие на получение электронного чека.",
            }
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class SiteOrderCreatedSerializer(serializers.ModelSerializer):
    number = serializers.CharField(read_only=True)

    class Meta:
        model = SiteOrder
        fields = ("number", "payment_method", "payment_token", "total")
        read_only_fields = fields


class OrderPricesChangedSerializer(serializers.Serializer):
    code = serializers.ChoiceField(choices=["prices_changed"])
    cart = CartViewSerializer()


class SiteOrderDeliverySerializer(serializers.ModelSerializer):
    method = serializers.ChoiceField(source="delivery_method", choices=SiteOrder.DeliveryMethod.choices, read_only=True)
    provider_name = serializers.CharField(read_only=True, help_text="Название ТК из админки.")

    class Meta:
        model = SiteOrder
        fields = ("method", "country", "city", "city_guid", "address", "point_code", "point_address", "tariff_id",
                  "tariff_name", "provider", "provider_name")
        read_only_fields = fields


class SiteOrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = SiteOrderItem
        fields = ("name", "article", "price", "quantity", "line_total")
        read_only_fields = fields


class SiteOrderSummarySerializer(serializers.ModelSerializer):
    number = serializers.CharField(read_only=True)
    delivery = SiteOrderDeliverySerializer(source="*", read_only=True)

    class Meta:
        model = SiteOrder
        fields = ("number", "created_at", "status", "payment_method", "goods_total", "delivery_price", "total", "delivery")
        read_only_fields = fields


class SiteOrderDetailSerializer(SiteOrderSummarySerializer):
    items = SiteOrderItemSerializer(many=True, read_only=True)

    class Meta(SiteOrderSummarySerializer.Meta):
        fields = SiteOrderSummarySerializer.Meta.fields + (
            "first_name", "last_name", "email", "phone", "inn", "organization", "comment", "paid_at", "payment_token",
            "items",
        )
        read_only_fields = fields


def _order_delivery(delivery, item_count, goods_total, *, wholesale=False):
    method = delivery["method"]
    if method == SiteOrder.DeliveryMethod.PICKUP:
        delivery_settings = DeliverySettings.load()
        if not delivery_settings.pickup_enabled:
            raise serializers.ValidationError({"delivery": {"method": ["Самовывоз недоступен."]}})
        return {"delivery_method": method, "address": delivery_settings.pickup_address, "delivery_price": ZERO}

    to_point = method == SiteOrder.DeliveryMethod.POINT
    provider = delivery.get("provider") or CDEK_PROVIDER
    if provider not in allowed_providers(to_point=to_point, wholesale=wholesale):
        raise serializers.ValidationError({"delivery": {"provider": [
            "Эта транспортная компания недоступна для выбранного способа доставки.",
        ]}})
    fields = {
        "delivery_method": method, "country": delivery["country"], "city": delivery["city"],
        "city_guid": delivery["city_guid"],
        "provider": provider, "delivery_price": None,
    }
    point = None
    try:
        if to_point and delivery.get("point_code") is not None:
            point_code = delivery["point_code"]
            # Используем тот же список пунктов, который получил покупатель.
            points = cache.get_or_set(points_cache_key(delivery), lambda: _get_points(delivery), POINTS_CACHE_TTL)
            point = next((point for point in points
                          if point["code"] == point_code and point["provider"] == fields["provider"]), None)
            if point is None:
                raise serializers.ValidationError({"delivery": {"point_code": ["Выберите действующий пункт выдачи."]}})
    except DeliveryUnavailable as error:
        raise DeliveryServiceUnavailable from error

    tariff_id = delivery.get("tariff_id")
    if tariff_id is not None:
        # Доставку покупатель оплачивает при получении, цена тут справочная: если тариф пропал
        # или ApiShip не ответил, заказ сохраняем без цены — её уточнит менеджер.
        # С пунктом выдачи — цена именно до него (у СДЭК она немного разная по пунктам).
        try:
            tariff = find_tariff(apiship_destination(delivery), to_point, item_count, goods_total, tariff_id, wholesale=wholesale,
                                 point_id=point.get("id") if point else None)
        except DeliveryUnavailable:
            tariff = None
        if tariff is not None and tariff["provider"] == provider:
            fields.update(tariff_id=tariff["id"], tariff_name=tariff["name"], delivery_price=tariff["price"])

    if not to_point:
        return {**fields, "address": delivery["address"]}
    if point is None:
        return {**fields, "point_address": delivery["point_address"]}
    return {**fields, "point_code": point["code"], "point_address": point["address"]}


def _retry_order(order, request):
    if request.user.is_authenticated:
        is_owner = order.user_id == request.user.pk
    else:
        is_owner = order.guest_cart_token is not None and str(order.guest_cart_token) == request.session.get(CART_TOKEN)
    if not is_owner:
        raise serializers.ValidationError({"idempotency_key": ["Этот ключ уже использован для другого заказа."]})
    return Response(SiteOrderCreatedSerializer(order).data, status=status.HTTP_200_OK)


def _fill_missing_profile(order, user):
    """Пустые поля учётки берём из заказа: следующий заказ подставит имя, телефон и реквизиты сам.
    Заполненное покупателем в профиле не перезаписываем."""
    user_changed = [field for field in ("first_name", "last_name") if not getattr(user, field) and getattr(order, field)]
    for field in user_changed:
        setattr(user, field, getattr(order, field))
    if user_changed:
        user.save(update_fields=user_changed)
    customer, _ = Customer.objects.select_for_update().get_or_create(user=user)
    changed = [field for field in ("phone", "inn", "organization") if not getattr(customer, field) and getattr(order, field)]
    for field in changed:
        setattr(customer, field, getattr(order, field))
    if changed:
        customer.save(update_fields=changed)


def _sign_up_guest(request, order):
    """Гость с новым e-mail получает личный кабинет и сразу входит в него; пароль — письмом
    после писем о заказе. Витрина узнаёт о входе, перечитав профиль.

    Гостя с зарегистрированным e-mail заказ не пропускает раньше (просим войти, как в jootoon);
    если адрес заняли параллельно, заказ остаётся гостевым — войти за владельца без пароля нельзя.
    С иностранной почтой (406-ФЗ, shop.email_domains) сюда не попадаем: заказ остаётся гостевым.
    """
    password = generate_password()
    try:
        user = create_customer_account(
            email=order.email, password=password, first_name=order.first_name, last_name=order.last_name,
            phone=order.phone, inn=order.inn, organization=order.organization,
        )
    except IntegrityError:
        return
    order.user = user
    order.guest_cart_token = None
    order.save(update_fields=["user", "guest_cart_token"])
    merge_guest_cart(request, user)
    login(request, user)
    transaction.on_commit(lambda: _queue_welcome_email(user, password), robust=True)


def _smtp_enabled():
    return settings.EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend"


def _queue_order_created_emails(order):
    if not _smtp_enabled():
        send_order_created_emails(order)
        return
    try:
        send_order_created_emails_task.apply_async(args=[order.pk], retry=False)
    except OperationalError:
        logger.warning("Не удалось поставить письма о заказе %s в очередь Celery, отправляем синхронно.", order.number)
        send_order_created_emails(order)


def _queue_welcome_email(user, password):
    if not _smtp_enabled():
        send_welcome_email(user, password, after_order=True)
        return
    # Пароль не кладём в брокер Redis/Celery: отправляем в фоновом потоке, чтобы не задерживать ответ заказа.
    threading.Thread(
        target=send_welcome_email, args=(user, password), kwargs={"after_order": True},
        name=f"welcome-email-{user.pk}",
    ).start()


def _queue_1c_exchange(order_id):
    try:
        send_site_order_to_1c.apply_async(args=[order_id], retry=False)
    except OperationalError:
        logger.warning("Не удалось поставить заказ сайта %s в очередь 1С. Его подберёт периодическая задача.", order_id)


@method_decorator(vary_on_cookie, name="dispatch")
class SiteOrderView(AccountView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD"):
            return [IsAuthenticated()]
        return super().get_permissions()

    def own_orders(self, request):
        return SiteOrder.objects.filter(user=request.user)


class SiteOrdersView(SiteOrderView):
    throttle_scope = "create_order"

    def get_throttles(self):
        return [AccountRateThrottle()] if self.request.method == "POST" else []

    @extend_schema(responses={200: SiteOrderSummarySerializer(many=True), 401: LOGIN_REQUIRED})
    def get(self, request):
        return Response(SiteOrderSummarySerializer(self.own_orders(request), many=True).data)

    @extend_schema(request=CreateSiteOrderSerializer, responses={
        200: SiteOrderCreatedSerializer, 201: SiteOrderCreatedSerializer,
        400: FIELD_ERRORS, 503: UNAVAILABLE,
        409: PolymorphicProxySerializer(
            component_name="OrderConflict",
            serializers={
                "prices_changed": OrderPricesChangedSerializer,
                "email_already_registered": EmailRegisteredErrorSerializer,
            },
            resource_type_field_name="code",
        ),
    })
    @transaction.atomic
    def post(self, request):
        serializer = CreateSiteOrderSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        cart = get_cart(request, create=False, for_update=True)
        key = data["idempotency_key"]
        existing = SiteOrder.objects.filter(idempotency_key=key).first()
        if existing is not None:
            return _retry_order(existing, request)
        if not request.user.is_authenticated and email_registered(data["email"]):
            return Response(
                {"code": "email_already_registered", "detail": EMAIL_REGISTERED_AT_CHECKOUT},
                status=status.HTTP_409_CONFLICT,
            )

        cart_items = cart.items.select_for_update().in_bulk() if cart is not None else {}
        snapshot = cart_snapshot(cart, request.user)
        available = [row for row in snapshot["items"] if row["available"]]
        if not available:
            return Response({"detail": "В корзине нет товаров для заказа"}, status=status.HTTP_400_BAD_REQUEST)
        goods_total = snapshot["total"]
        # Оплачиваются только товары (картой или по счёту). Доставку покупатель платит при получении,
        # delivery_price — примерная стоимость для справки, её изменение заказ не останавливает.
        if goods_total != data["expected_total"]:
            conflict = OrderPricesChangedSerializer({"code": "prices_changed", "cart": snapshot})
            return Response(conflict.data, status=status.HTTP_409_CONFLICT)
        delivery = _order_delivery(data["delivery"], len(available), goods_total, wholesale=is_wholesale(request.user))
        total = goods_total

        user = request.user if request.user.is_authenticated else None
        now = timezone.now()
        # Согласие даётся один раз: у вошедшего покупателя оно уже в профиле, иначе — галочка в этом заказе.
        consent_at = now if data.get("personal_data_consent") else user.customer.personal_data_consent_at
        contact = {field: data.get(field) for field in ("first_name", "last_name", "email", "phone", "inn", "organization")}
        order, created = SiteOrder.objects.get_or_create(idempotency_key=key, defaults={
            **contact, **delivery, "user": user, "guest_cart_token": cart.token if user is None else None,
            "goods_total": goods_total, "total": total, "payment_method": data["payment_method"],
            "comment": data.get("comment", ""), "personal_data_consent_at": consent_at,
            "receipt_consent_at": now if data.get("receipt_consent") else None,
        })
        if not created:
            return _retry_order(order, request)

        order.number = f"LP-{order.pk:06d}"
        order.save(update_fields=["number"])
        SiteOrderItem.objects.bulk_create([
            SiteOrderItem(
                order=order, product_id=cart_items[row["id"]].product_id, applicability_id=row["applicability_id"],
                name=row["name"], article=row["article"], price=row["unit_price"],
                quantity=row["quantity"], line_total=row["line_total"],
            )
            for row in available
        ])
        cart.items.all().delete()
        cart.save(update_fields=["updated_at"])
        if user is not None and data.get("personal_data_consent") and not has_personal_data_consent(user):
            record_personal_data_consent(user, now)
        if user is not None:
            _fill_missing_profile(order, user)
        transaction.on_commit(lambda: _queue_1c_exchange(order.pk), robust=True)
        transaction.on_commit(lambda: _queue_order_created_emails(order), robust=True)
        if user is None and is_allowed_email_domain(order.email):
            _sign_up_guest(request, order)
        return Response(SiteOrderCreatedSerializer(order).data, status=status.HTTP_201_CREATED)


class SiteOrderDetailView(SiteOrderView):
    @extend_schema(responses={
        200: SiteOrderDetailSerializer, 401: LOGIN_REQUIRED,
        404: OpenApiResponse(response=AccountErrorSerializer, description="Заказ не найден."),
    })
    def get(self, request, number):
        order = get_object_or_404(self.own_orders(request).prefetch_related("items"), number=number)
        return Response(SiteOrderDetailSerializer(order).data)
