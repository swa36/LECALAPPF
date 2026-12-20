from decimal import Decimal

from django.db import transaction
from django.db.models import Prefetch
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.vary import vary_on_cookie
from drf_spectacular.openapi import AutoSchema
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.views import APIView

from catalog.models import Product
from storefront.analytics import analytics_categories
from storefront.serializers import (
    LinkCardSerializer,
    ProductCardSerializer,
    card_queryset_links,
    card_queryset_products,
)
from storefront.visibility import visible_links, visible_products
from vehicles.models import Applicability

from .models import MAX_CART_QUANTITY, MIN_CART_QUANTITY, Cart
from .pricing import price_field, unit_price


CART_TOKEN = "cart_token"
ZERO = Decimal("0.00")


def get_cart(request, create: bool, *, for_update: bool = False) -> Cart | None:
    carts = Cart.objects.select_for_update() if for_update else Cart.objects.all()
    if request.user.is_authenticated:
        if create:
            cart, _ = carts.get_or_create(user=request.user)
            return cart
        return carts.filter(user=request.user).first()

    token = request.session.get(CART_TOKEN)
    cart = carts.filter(token=token, user__isnull=True).first() if token else None
    if cart is None and create:
        cart = carts.create()
        request.session[CART_TOKEN] = str(cart.token)
    return cart


def _add_quantity(cart, product_id, applicability_id, quantity):
    item, created = cart.items.get_or_create(
        product_id=product_id, applicability_id=applicability_id, defaults={"quantity": quantity},
    )
    if not created:
        item.quantity = min(MAX_CART_QUANTITY, item.quantity + quantity)
        item.save(update_fields=["quantity"])


@transaction.atomic
def merge_cart_token(token, user) -> None:
    """Переносит гостевую корзину с этим токеном в корзину покупателя."""
    guest = Cart.objects.select_for_update().filter(token=token, user__isnull=True).first()
    if guest is not None:
        account, _ = Cart.objects.select_for_update().get_or_create(user=user)
        for item in guest.items.order_by("pk"):
            _add_quantity(account, item.product_id, item.applicability_id, item.quantity)
        account.save(update_fields=["updated_at"])
        guest.delete()


def merge_guest_cart(request, user) -> None:
    token = request.session.get(CART_TOKEN)
    if not token:
        return
    merge_cart_token(token, user)
    request.session.pop(CART_TOKEN)


def guest_cart_token(request) -> str | None:
    """Токен непустой гостевой корзины этой сессии: его несёт ссылка сброса пароля в письме."""
    token = request.session.get(CART_TOKEN)
    if token and Cart.objects.filter(token=token, user__isnull=True, items__isnull=False).exists():
        return token
    return None


def cart_snapshot(cart: Cart | None, user) -> dict:
    if cart is None:
        return {"items": [], "total": ZERO, "count": 0}
    items = list(cart.items.order_by("pk").prefetch_related(
        Prefetch("product", queryset=card_queryset_products(Product.objects.all())),
        Prefetch("applicability", queryset=card_queryset_links(Applicability.objects.all())),
    ))
    products = visible_products()
    product_ids = {item.product_id for item in items if item.applicability_id is None}
    link_ids = {item.applicability_id for item in items if item.applicability_id is not None}
    visible_product_ids = set(products.filter(pk__in=product_ids).values_list("pk", flat=True))
    visible_link_ids = set(visible_links(products).filter(pk__in=link_ids).values_list("pk", flat=True))
    context = {"price_field": price_field(user)}
    categories = analytics_categories(item.product.category_id for item in items)
    rows = []
    for item in items:
        applicability = item.applicability
        if applicability is not None and applicability.product_id == item.product_id:
            card = LinkCardSerializer(applicability, context=context).data
            visible = item.applicability_id in visible_link_ids
        else:
            card = ProductCardSerializer(item.product, context=context).data
            visible = item.applicability_id is None and item.product_id in visible_product_ids
        price = max(card["price"] or ZERO, ZERO)
        available = visible and price > ZERO
        rows.append({
            "id": item.pk,
            "product_slug": item.product.slug,
            "applicability_id": item.applicability_id,
            "name": card["name"],
            "article": card["article"],
            "image": card["image"],
            "path": card["path"],
            "analytics_category": categories.get(item.product.category_id, ""),
            "unit_price": price,
            "quantity": item.quantity,
            "line_total": price * item.quantity if available else ZERO,
            "available": available,
        })
    return {
        "items": rows,
        "total": sum((row["line_total"] for row in rows), ZERO),
        "count": sum(row["quantity"] for row in rows),
    }


class CartItemSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    product_slug = serializers.SlugField()
    applicability_id = serializers.IntegerField(allow_null=True)
    name = serializers.CharField()
    article = serializers.CharField()
    image = serializers.CharField(allow_null=True)
    path = serializers.CharField()
    analytics_category = serializers.CharField(
        allow_blank=True, help_text="Раздел каталога для Яндекс Метрики: путь через «/», не больше 5 уровней.",
    )
    unit_price = serializers.DecimalField(max_digits=10, decimal_places=2)
    quantity = serializers.IntegerField(min_value=MIN_CART_QUANTITY, max_value=MAX_CART_QUANTITY)
    line_total = serializers.DecimalField(max_digits=12, decimal_places=2)
    available = serializers.BooleanField()


class CartViewSerializer(serializers.Serializer):
    items = CartItemSerializer(many=True)
    total = serializers.DecimalField(max_digits=24, decimal_places=2)
    count = serializers.IntegerField()


class SetQuantitySerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=MIN_CART_QUANTITY, max_value=MAX_CART_QUANTITY)


class CartItemSchema(AutoSchema):
    def resolve_serializer(self, serializer, direction, bypass_extensions=False):
        if direction == "request" and isinstance(serializer, SetQuantitySerializer):
            # PATCH меняет одно поле, и оно обязательно.
            serializer.partial = False
        return super().resolve_serializer(serializer, direction, bypass_extensions)


class AddCartItemSerializer(serializers.Serializer):
    product = serializers.SlugField(max_length=100)
    applicability = serializers.IntegerField(min_value=1, max_value=2**63 - 1, allow_null=True, required=False)
    quantity = serializers.IntegerField(
        min_value=MIN_CART_QUANTITY, max_value=MAX_CART_QUANTITY, required=False,
        help_text="При отсутствии добавляется одна единица товара.",
    )

    def validate(self, attrs):
        products = visible_products()
        product = products.select_related("prices").filter(slug=attrs["product"]).first()
        if product is None:
            raise serializers.ValidationError({"product": "Товар не найден или недоступен."})
        prices = getattr(product, "prices", None)
        if prices is None or unit_price(prices, self.context["price_field"]) <= ZERO:
            raise serializers.ValidationError({"product": "У товара нет цены для заказа."})
        applicability_id = attrs.get("applicability")
        if applicability_id is not None and not visible_links(products).filter(
            pk=applicability_id, product_id=product.pk,
        ).exists():
            raise serializers.ValidationError({"applicability": "Применяемость для этого товара не найдена."})
        return {**attrs, "product": product}


class CartErrorSerializer(serializers.Serializer):
    detail = serializers.CharField()


FIELD_ERRORS = OpenApiResponse(response=OpenApiTypes.OBJECT, description="Ошибки по полям запроса.")
ITEM_NOT_FOUND = OpenApiResponse(response=CartErrorSerializer, description="Позиция корзины не найдена.")


@method_decorator(never_cache, name="dispatch")
@method_decorator(vary_on_cookie, name="dispatch")
@method_decorator(csrf_protect, name="dispatch")
class CartApiView(APIView):
    def cart_response(self, request, cart):
        return Response(CartViewSerializer(cart_snapshot(cart, request.user)).data)


class CartView(CartApiView):
    @extend_schema(responses={200: CartViewSerializer})
    def get(self, request):
        return self.cart_response(request, get_cart(request, create=False))


class CartItemsView(CartApiView):
    @extend_schema(request=AddCartItemSerializer, responses={200: CartViewSerializer, 400: FIELD_ERRORS})
    @transaction.atomic
    def post(self, request):
        serializer = AddCartItemSerializer(data=request.data, context={"price_field": price_field(request.user)})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        cart = get_cart(request, create=True, for_update=True)
        _add_quantity(cart, data["product"].pk, data.get("applicability"), data.get("quantity", MIN_CART_QUANTITY))
        cart.save(update_fields=["updated_at"])
        return self.cart_response(request, cart)


class CartItemView(CartApiView):
    schema = CartItemSchema()

    def get_item(self, request, id):
        cart = get_cart(request, create=False, for_update=True)
        item = cart.items.filter(pk=id).first() if cart is not None else None
        if item is None:
            raise NotFound("Позиция корзины не найдена.")
        return cart, item

    @extend_schema(request=SetQuantitySerializer, responses={
        200: CartViewSerializer, 400: FIELD_ERRORS, 404: ITEM_NOT_FOUND,
    })
    @transaction.atomic
    def patch(self, request, id):
        cart, item = self.get_item(request, id)
        serializer = SetQuantitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item.quantity = serializer.validated_data["quantity"]
        item.save(update_fields=["quantity"])
        cart.save(update_fields=["updated_at"])
        return self.cart_response(request, cart)

    @extend_schema(responses={200: CartViewSerializer, 404: ITEM_NOT_FOUND})
    @transaction.atomic
    def delete(self, request, id):
        cart, item = self.get_item(request, id)
        item.delete()
        cart.save(update_fields=["updated_at"])
        return self.cart_response(request, cart)
