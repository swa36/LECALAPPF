from drf_spectacular.helpers import lazy_serializer
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers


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
