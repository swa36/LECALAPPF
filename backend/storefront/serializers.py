from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from drf_spectacular.helpers import lazy_serializer
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from catalog.models import Images, Prices
from reviews.serializers import ReviewSerializer
from shop.pricing import unit_price
from storefront.paths import generation_path, link_path, product_path
from vehicles.models import ApplicabilityImage, Generation


class CrumbSerializer(serializers.Serializer):
    name = serializers.CharField()
    path = serializers.CharField()


class CategorySummarySerializer(CrumbSerializer):
    count = serializers.IntegerField()


class CategoryTreeSerializer(CategorySummarySerializer):
    slug = serializers.SlugField()
    children = serializers.SerializerMethodField()

    @extend_schema_field(lazy_serializer("storefront.serializers.CategoryTreeSerializer")(many=True))
    def get_children(self, category):
        return CategoryTreeSerializer(category["children"], many=True).data


class SeoSerializer(serializers.Serializer):
    title = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    canonical = serializers.CharField()
    noindex = serializers.BooleanField(read_only=True, default=False)
    image = serializers.CharField(allow_null=True, default=None)


class CategoryDetailSerializer(CategorySummarySerializer):
    h1 = serializers.CharField(help_text="Заголовок раздела: назначение и машина, без обрезки")
    breadcrumbs = CrumbSerializer(many=True)
    children = CategorySummarySerializer(many=True)
    seo = SeoSerializer()


class CategoryNotFoundSerializer(serializers.Serializer):
    detail = serializers.CharField()
    product_path = serializers.CharField(required=False)


def generation_title(gen: Generation) -> str:
    return f"{gen.name} {gen.years}".strip()


def vehicle_title(gen: Generation) -> str:
    return f"{gen.car_model.make.name} {gen.car_model.name} {generation_title(gen)}"


class MakeSummarySerializer(CrumbSerializer):
    logo = serializers.CharField(allow_null=True)
    photo = serializers.CharField(allow_null=True)


class MakeListSerializer(MakeSummarySerializer):
    slug = serializers.SlugField()
    count = serializers.IntegerField()
    aliases = serializers.ListField(child=serializers.CharField())


class CarModelSummarySerializer(CrumbSerializer):
    image = serializers.CharField(allow_null=True)
    count = serializers.IntegerField()


class GenerationSummarySerializer(serializers.Serializer):
    title = serializers.CharField()
    years = serializers.CharField()
    path = serializers.CharField()
    image = serializers.CharField(allow_null=True)
    count = serializers.IntegerField()


class MakeDetailSerializer(MakeSummarySerializer):
    breadcrumbs = CrumbSerializer(many=True)
    models = CarModelSummarySerializer(many=True)
    seo = SeoSerializer()


class CarModelDetailSerializer(CrumbSerializer):
    breadcrumbs = CrumbSerializer(many=True)
    generations = GenerationSummarySerializer(many=True)
    seo = SeoSerializer()


class GenerationDetailSerializer(serializers.Serializer):
    title = serializers.CharField()
    years = serializers.CharField()
    path = serializers.CharField()
    images = serializers.ListField(child=serializers.CharField())
    breadcrumbs = CrumbSerializer(many=True)
    seo = SeoSerializer()


class CarNotFoundSerializer(serializers.Serializer):
    detail = serializers.CharField()


# Сколько фото карточка листает при наведении (как на newVDF).
CARD_IMAGES_LIMIT = 7


def _product_images(lookup):
    # Порядок как на странице товара: главное фото первым, дальше по порядку загрузки.
    images = Images.objects.exclude(image="").order_by("-main", "pk")
    return Prefetch(lookup, queryset=images, to_attr="site_images")


def card_queryset_products(qs):
    return qs.select_related("prices", "category").prefetch_related(_product_images("images"))


def card_queryset_links(qs):
    images = ApplicabilityImage.objects.exclude(image="").order_by("order", "pk")
    return qs.select_related("product__prices", "product__category", "generation__car_model__make").prefetch_related(
        Prefetch("images", queryset=images, to_attr="site_images"),
        _product_images("product__images"),
    )


def _main_image(images, flag) -> str | None:
    return next((image.image.url for image in images if getattr(image, flag)), None)


def _image_urls(*groups) -> list[str]:
    return [image.image.url for group in groups for image in group][:CARD_IMAGES_LIMIT]


class CardPriceField(serializers.DecimalField):
    def __init__(self, **kwargs):
        retail_price = Prices._meta.get_field("retail_price")
        super().__init__(
            max_digits=retail_price.max_digits,
            decimal_places=retail_price.decimal_places,
            allow_null=True,
            **kwargs,
        )

    def to_representation(self, product):
        prices = getattr(product, "prices", None)
        if prices is None:
            return None
        price = unit_price(prices, self.context.get("price_field", "retail_price"))
        return super().to_representation(price) if price else None


class VehicleSummarySerializer(serializers.Serializer):
    title = serializers.CharField()
    path = serializers.CharField()


class CartItemReferenceSerializer(serializers.Serializer):
    product = serializers.SlugField()
    applicability = serializers.IntegerField(allow_null=True)


class ProductVideoSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=["embed", "file", "link"])
    title = serializers.CharField()
    provider = serializers.CharField(allow_blank=True)
    url = serializers.CharField()
    src = serializers.CharField(allow_null=True)


class ProductDocumentSerializer(serializers.Serializer):
    name = serializers.CharField()
    url = serializers.CharField()
    ext = serializers.CharField()
    size = serializers.IntegerField(allow_null=True)


def _card_media(serializer, product) -> dict:
    # Представление списка кладёт в контекст card_media(...) для всей страницы.
    return serializer.context.get("card_media", {}).get(product.pk, {"videos": [], "documents": []})


class ProductCardSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=["product"], default="product", read_only=True)
    fitments = VehicleSummarySerializer(many=True, required=False)
    path = serializers.SerializerMethodField()
    name = serializers.CharField()
    article = serializers.CharField(source="article_1C")
    price = CardPriceField(source="*")
    image = serializers.SerializerMethodField()
    images = serializers.SerializerMethodField()
    videos = serializers.SerializerMethodField()
    documents = serializers.SerializerMethodField()
    vehicle = serializers.SerializerMethodField()
    cart_item = serializers.SerializerMethodField()

    def get_path(self, product) -> str:
        return getattr(product, "single_fitment_path", None) or product_path(product)

    @extend_schema_field(ProductVideoSerializer(many=True))
    def get_videos(self, product):
        return _card_media(self, product)["videos"]

    @extend_schema_field(ProductDocumentSerializer(many=True))
    def get_documents(self, product):
        return _card_media(self, product)["documents"]

    def get_image(self, product) -> str | None:
        return _main_image(product.site_images, "main")

    def get_images(self, product) -> list[str]:
        return _image_urls(product.site_images)

    # Вложенный enum сохраняет null при постобработке схемы drf-spectacular.
    @extend_schema_field({"type": "object", "nullable": True, "allOf": [{"enum": [None]}]})
    def get_vehicle(self, product):
        return None

    @extend_schema_field(CartItemReferenceSerializer)
    def get_cart_item(self, product):
        return {"product": product.slug, "applicability": None}


class LinkCardSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=["link"], default="link", read_only=True)
    path = serializers.SerializerMethodField()
    name = serializers.CharField(source="site_name")
    article = serializers.CharField(source="product.article_1C")
    price = CardPriceField(source="product")
    image = serializers.SerializerMethodField()
    images = serializers.SerializerMethodField()
    videos = serializers.SerializerMethodField()
    documents = serializers.SerializerMethodField()
    vehicle = serializers.SerializerMethodField()
    cart_item = serializers.SerializerMethodField()

    def get_path(self, link) -> str:
        return link_path(link)

    @extend_schema_field(ProductVideoSerializer(many=True))
    def get_videos(self, link):
        return _card_media(self, link.product)["videos"]

    @extend_schema_field(ProductDocumentSerializer(many=True))
    def get_documents(self, link):
        return _card_media(self, link.product)["documents"]

    def get_image(self, link) -> str | None:
        return _main_image(link.site_images, "is_main") or _main_image(link.product.site_images, "main")

    def get_images(self, link) -> list[str]:
        return _image_urls(link.site_images, link.product.site_images)

    @extend_schema_field(VehicleSummarySerializer)
    def get_vehicle(self, link):
        return {"title": vehicle_title(link.generation), "path": generation_path(link.generation)}

    @extend_schema_field(CartItemReferenceSerializer)
    def get_cart_item(self, link):
        return {"product": link.product.slug, "applicability": link.pk}


class ProductImageSerializer(serializers.Serializer):
    url = serializers.CharField()
    alt = serializers.CharField()


class ProductZoneSerializer(serializers.Serializer):
    slug = serializers.SlugField()
    name = serializers.CharField()


class ProductAttributeSerializer(serializers.Serializer):
    name = serializers.CharField()
    value = serializers.CharField()


class ProductVehicleSerializer(serializers.Serializer):
    make = CrumbSerializer()
    model = CrumbSerializer()
    generation = VehicleSummarySerializer()


class ProductDetailSerializer(serializers.Serializer):
    kind = serializers.SerializerMethodField()
    slug = serializers.SlugField()
    path = serializers.CharField()
    name = serializers.CharField()
    article = serializers.CharField()
    price = CardPriceField(source="product")
    description = serializers.CharField(allow_blank=True)
    production_time = serializers.CharField(allow_blank=True)
    images = ProductImageSerializer(many=True)
    category = CrumbSerializer(allow_null=True)
    breadcrumbs = CrumbSerializer(many=True)
    analytics_category = serializers.CharField(
        allow_blank=True, help_text="Раздел каталога для Яндекс Метрики: путь через «/», не больше 5 уровней.",
    )
    zones = ProductZoneSerializer(many=True)
    attributes = ProductAttributeSerializer(many=True)
    videos = ProductVideoSerializer(many=True)
    documents = ProductDocumentSerializer(many=True)
    vehicles = VehicleSummarySerializer(many=True)
    reviews = ReviewSerializer(many=True)
    vehicle = serializers.SerializerMethodField()
    cart_item = serializers.SerializerMethodField()
    seo = SeoSerializer()

    # Вложенный enum сохраняет прежние имена enum-компонентов списка.
    @extend_schema_field({"type": "string", "allOf": [{"enum": ["product"]}]})
    def get_kind(self, data):
        return "product"

    @extend_schema_field({"type": "object", "nullable": True, "allOf": [{"enum": [None]}]})
    def get_vehicle(self, data):
        return None

    @extend_schema_field(CartItemReferenceSerializer)
    def get_cart_item(self, data):
        return {"product": data["slug"], "applicability": None}


class LinkDetailSerializer(ProductDetailSerializer):
    vehicle = ProductVehicleSerializer()

    @extend_schema_field({"type": "string", "allOf": [{"enum": ["link"]}]})
    def get_kind(self, data):
        return "link"

    @extend_schema_field(CartItemReferenceSerializer)
    def get_cart_item(self, data):
        # Представление передаёт путь поколения, по которому выбиралась связка.
        _, make, model, generation = data["vehicle"]["generation"]["path"].strip("/").split("/")
        link_ids = data["product"].applicability.values_list("pk", flat=True)
        link_id = get_object_or_404(
            link_ids,
            generation__car_model__make__slug=make,
            generation__car_model__slug=model,
            generation__slug=generation,
        )
        return {"product": data["slug"], "applicability": link_id}


class ProductDetailErrorSerializer(serializers.Serializer):
    detail = serializers.CharField()


class LinkDetailNotFoundSerializer(ProductDetailErrorSerializer):
    product_path = serializers.CharField(required=False)
