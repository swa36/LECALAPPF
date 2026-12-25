"""Статьи для покупателя: только опубликованное."""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.vary import vary_on_cookie
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from blog import matching, payloads, publishing, serializers
from blog.models import Article
from catalog.models import Product
from shop.pricing import price_field
from storefront.pagination import StorefrontPagination
from vehicles.models import Make

FEED_TITLE = "Статьи об оклейке полиуретановой плёнкой"
FEED_DESCRIPTION = (
    "Как клеить готовые лекала PPF: подготовка деталей, раскладка комплекта, порядок оклейки и уход за плёнкой."
)


class PublicView(APIView):
    permission_classes = [AllowAny]


class BlogStateView(PublicView):
    @extend_schema(operation_id="blog_state", responses=serializers.BlogStateSerializer)
    def get(self, request):
        # Запрашивается на каждой странице: меню, подвал и плитка на главной.
        latest = payloads.latest()
        return Response({"has_articles": latest is not None, "latest": latest})


class FeedPagination(StorefrontPagination):
    # Большая карточка и четыре ряда по три.
    page_size = 13
    page_size_query_param = None


def _narrow(rows, condition):
    # Подзапрос вместо JOIN: статья с двумя моделями одной марки не должна попасть в ленту дважды.
    return rows.filter(pk__in=Article.objects.filter(condition).order_by().values("pk"))


class ArticleListView(PublicView):
    @extend_schema(
        operation_id="blog_articles_list",
        parameters=[
            OpenApiParameter("make", str, description="Slug марки."),
            OpenApiParameter("category", str, description="Slug вида лекал."),
            OpenApiParameter("page", int, description="Номер страницы.", default=1),
        ],
        responses={200: serializers.BlogFeedSerializer, 404: serializers.BlogErrorSerializer},
    )
    def get(self, request):
        make = request.query_params.get("make", "").replace("\0", "")
        category = request.query_params.get("category", "").replace("\0", "")

        def by_make(rows):
            return _narrow(rows, matching.about_makes(Make.objects.filter(slug=make))) if make else rows

        def by_category(rows):
            return _narrow(rows, Q(categories__slug=category)) if category else rows

        published = Article.objects.published()
        paginator = FeedPagination()
        page = paginator.paginate_queryset(by_category(by_make(published)).values_list("pk", flat=True), request)
        return paginator.get_paginated_response(
            payloads.cards(Article.objects.filter(pk__in=page)),
            **payloads.facets(published, by_make, by_category),
            seo={
                "title": FEED_TITLE,
                "description": FEED_DESCRIPTION,
                "canonical": payloads.FEED_PATH,
                "noindex": bool(make or category) or not page,
                "image": None,
            },
        )


@method_decorator(vary_on_cookie, name="get")
class ArticleDetailView(PublicView):
    @extend_schema(
        operation_id="blog_articles_retrieve",
        responses={200: serializers.BlogArticleSerializer, 404: serializers.BlogErrorSerializer},
    )
    def get(self, request, slug):
        article = get_object_or_404(Article.objects.published(), slug=slug)
        return Response(payloads.article_page(article, publishing.live_copy(article), price_field(request.user)))


class ProductArticlesView(PublicView):
    @extend_schema(
        operation_id="blog_for_product_list",
        parameters=[OpenApiParameter(
            "car", str, description="Машина, на странице которой открыт товар: марка/модель/поколение.",
        )],
        responses=serializers.BlogCardSerializer(many=True),
    )
    def get(self, request, slug):
        product = Product.objects.select_related("category").filter(slug=slug).first()
        if product is None:
            return Response([])
        generation_id = None
        car = request.query_params.get("car", "").replace("\0", "").strip("/").split("/")
        if len(car) == 3:
            generation_id = product.applicability.filter(
                generation__car_model__make__slug=car[0], generation__car_model__slug=car[1], generation__slug=car[2],
            ).values_list("generation_id", flat=True).first()
        rows = matching.articles_for_product(product, generation_id)
        return Response(payloads.cards(rows))
