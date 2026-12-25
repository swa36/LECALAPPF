from datetime import UTC
from types import SimpleNamespace

import nh3
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from blog.models import Article
from blog.payloads import FEED_PATH, article_path
from catalog.models import Category
from pages.models import Banner, StaticPage, is_banner_link_allowed
from storefront.canonical import generation_order
from storefront.paths import category_path, generation_path, link_path, make_path, model_path, page_path, product_path
from storefront.serializers import MakeListSerializer, SeoSerializer
from storefront.views_cars import visible_make_data
from storefront.visibility import visible_links, visible_products


class BannerSerializer(serializers.ModelSerializer):
    image = serializers.SerializerMethodField()
    link = serializers.SerializerMethodField()

    class Meta:
        model = Banner
        fields = ["title", "subtitle", "image", "link"]
        read_only_fields = fields

    def get_image(self, banner) -> str | None:
        return banner.image.url if banner.image else None

    def get_link(self, banner) -> str | None:
        return banner.link if is_banner_link_allowed(banner.link) else None


class HomeSerializer(serializers.Serializer):
    banners = BannerSerializer(many=True)
    makes = MakeListSerializer(many=True)


class SitemapEntrySerializer(serializers.Serializer):
    path = serializers.CharField()
    lastmod = serializers.CharField(allow_null=True)


class SitemapSerializer(serializers.Serializer):
    categories = serializers.ListField(child=serializers.CharField())
    cars = SitemapEntrySerializer(many=True)
    products = serializers.ListField(child=serializers.CharField())
    links = SitemapEntrySerializer(many=True)
    pages = SitemapEntrySerializer(many=True)
    articles = SitemapEntrySerializer(many=True)


class PageMenuSerializer(serializers.ModelSerializer):
    path = serializers.SerializerMethodField()

    class Meta:
        model = StaticPage
        fields = ["slug", "title", "path"]

    def get_path(self, page) -> str:
        return page_path(page)


class PageSeoSerializer(SeoSerializer):
    description = serializers.CharField(source="meta_description", allow_blank=True)
    canonical = serializers.SerializerMethodField()

    def get_canonical(self, page) -> str:
        return page_path(page)


class PageDetailSerializer(serializers.ModelSerializer):
    content = serializers.SerializerMethodField()
    seo = PageSeoSerializer(source="*", read_only=True)

    class Meta:
        model = StaticPage
        fields = ["slug", "title", "content", "seo"]

    def get_content(self, page) -> str:
        return nh3.clean(page.content)


class PageNotFoundSerializer(serializers.Serializer):
    detail = serializers.CharField()


@extend_schema(responses=HomeSerializer)
@api_view(["GET"])
def home(request):
    banners = Banner.objects.filter(is_active=True).order_by("order", "pk")
    return Response(HomeSerializer({"banners": banners, "makes": visible_make_data()}).data)


def _sitemap_categories(category_ids):
    categories = list(Category.objects.order_by("tree_id", "lft", "pk").values_list(
        "pk", "parent_id", "slug_path", named=True,
    ))
    # Обратный обход дерева отмечает предков категорий с видимыми товарами.
    for category in reversed(categories):
        if category.pk in category_ids and category.parent_id is not None:
            category_ids.add(category.parent_id)
    return [category_path(category) for category in categories if category.pk in category_ids and category.slug_path]


def _lastmod(moment):
    return moment.astimezone(UTC).strftime("%Y-%m-%d") if moment else None


def _latest(dates, key, moment):
    if key not in dates or moment > dates[key]:
        dates[key] = moment


def _sitemap_cars_and_links(visible_fitments):
    rows = visible_fitments.order_by("pk").values_list(
        "generation__car_model__make__slug", "generation__car_model__slug", "generation__slug", "product__slug",
        "updated_at", "generation__updated_at", "product_id", "generation__car_model_id", "site_name",
        "generation__year_from", "generation_id",
    )
    cars = {}
    # Одна запись на товар и модель: остальные поколения указывают на неё через canonical.
    links = {}
    linked_slugs = set()
    for (make_slug, model_slug, generation_slug, product_slug, link_updated, generation_updated,
         product_id, model_id, site_name, year_from, generation_id) in rows:
        make = SimpleNamespace(slug=make_slug)
        car_model = SimpleNamespace(slug=model_slug, make=make)
        generation = SimpleNamespace(slug=generation_slug, car_model=car_model)
        # Дата машины: самая поздняя из даты поколения и дат его видимых связок; для модели и марки - по поколениям.
        moment = max(link_updated, generation_updated)
        for path in (make_path(make), model_path(car_model), generation_path(generation)):
            _latest(cars, path, moment)
        if product_slug:
            linked_slugs.add(product_slug)
            key = (product_id, model_id, site_name)
            order = generation_order(year_from, generation_id)
            if key not in links or order < links[key][0]:
                path = link_path(SimpleNamespace(generation=generation, product=SimpleNamespace(slug=product_slug)))
                links[key] = (order, {"path": path, "lastmod": _lastmod(moment)})
    car_entries = [{"path": path, "lastmod": _lastmod(moment)} for path, moment in cars.items()]
    return car_entries, [entry for _, entry in links.values()], linked_slugs


def _sitemap_articles():
    rows = list(Article.objects.published().values_list("slug", "modified_at"))
    if not rows:
        return []
    feed = {"path": FEED_PATH, "lastmod": _lastmod(max(modified for _, modified in rows))}
    return [feed, *({"path": article_path(slug), "lastmod": _lastmod(modified)} for slug, modified in rows)]


@extend_schema(responses=SitemapSerializer)
@api_view(["GET"])
def sitemap(request):
    products = visible_products()
    cars, links, linked_slugs = _sitemap_cars_and_links(visible_links(products))
    product_paths = []
    category_ids = set()
    for product in products.order_by("pk").values_list("slug", "category_id", named=True):
        if product.slug and product.slug not in linked_slugs:
            product_paths.append(product_path(product))
        if product.category_id is not None:
            category_ids.add(product.category_id)

    pages = StaticPage.objects.filter(is_published=True).exclude(slug="home").order_by("pk").values_list(
        "slug", "updated_at", named=True,
    )
    data = {
        "categories": _sitemap_categories(category_ids),
        "cars": cars,
        "products": product_paths,
        "links": links,
        "pages": [{"path": page_path(page), "lastmod": _lastmod(page.updated_at)} for page in pages],
        "articles": _sitemap_articles(),
    }
    return Response(SitemapSerializer(data).data)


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
