from drf_spectacular.helpers import lazy_serializer
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from vehicles.models import Generation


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


class CategoryDetailSerializer(CategorySummarySerializer):
    breadcrumbs = CrumbSerializer(many=True)
    children = CategorySummarySerializer(many=True)
    seo = SeoSerializer()


class CategoryNotFoundSerializer(serializers.Serializer):
    detail = serializers.CharField()


def generation_title(gen: Generation) -> str:
    return f"{gen.name} {gen.years}".strip()


def vehicle_title(gen: Generation) -> str:
    return f"{gen.car_model.make.name} {gen.car_model.name} {generation_title(gen)}"


class MakeSummarySerializer(CrumbSerializer):
    logo = serializers.CharField(allow_null=True)


class MakeListSerializer(MakeSummarySerializer):
    slug = serializers.SlugField()
    count = serializers.IntegerField()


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
