import random

from django.db.models import Prefetch
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view
from rest_framework.response import Response

from reviews.models import Review
from reviews.serializers import BestReviewSerializer
from storefront.visibility import visible_products
from vehicles.models import Applicability

BEST_COUNT = 9


@extend_schema(responses=BestReviewSerializer(many=True))
@api_view(["GET"])
def best_reviews(request):
    """Случайные лучшие отзывы для главной: каждый раз другие, не больше одного на товар."""
    rows = list(
        Review.objects.best().filter(product__in=visible_products(), product__slug__isnull=False)
        .order_by().values_list("pk", "product_id")
    )
    random.shuffle(rows)
    chosen = list({product_id: pk for pk, product_id in rows}.values())[:BEST_COUNT]
    links = Applicability.objects.select_related("generation__car_model__make", "product")
    reviews = Review.objects.select_related("product").prefetch_related(
        Prefetch("product__applicability", queryset=links, to_attr="site_links"),
    ).in_bulk(chosen)
    return Response(BestReviewSerializer([reviews[pk] for pk in chosen if pk in reviews], many=True).data)
