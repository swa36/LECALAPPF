from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from pages.models import StaticPage
from storefront.paths import page_path


class PageMenuSerializer(serializers.ModelSerializer):
    path = serializers.SerializerMethodField()

    class Meta:
        model = StaticPage
        fields = ["slug", "title", "path"]

    def get_path(self, page) -> str:
        return page_path(page)


class PageSeoSerializer(serializers.Serializer):
    title = serializers.CharField()
    description = serializers.CharField(source="meta_description", allow_blank=True)
    canonical = serializers.SerializerMethodField()

    def get_canonical(self, page) -> str:
        return page_path(page)


class PageDetailSerializer(serializers.ModelSerializer):
    seo = PageSeoSerializer(source="*", read_only=True)

    class Meta:
        model = StaticPage
        fields = ["slug", "title", "content", "seo"]


class PageNotFoundSerializer(serializers.Serializer):
    detail = serializers.CharField()


@extend_schema(responses=PageMenuSerializer(many=True))
@api_view(["GET"])
def page_menu(request):
    pages = StaticPage.objects.filter(is_published=True, show_in_menu=True).order_by("menu_order", "title", "pk")
    return Response(PageMenuSerializer(pages, many=True).data)


@extend_schema(responses={200: PageDetailSerializer, 404: PageNotFoundSerializer})
@api_view(["GET"])
def page_detail(request, slug):
    page = get_object_or_404(StaticPage, slug=slug, is_published=True)
    return Response(PageDetailSerializer(page).data)
