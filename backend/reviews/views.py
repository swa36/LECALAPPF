import random

from django.db.models import Exists, OuterRef, Prefetch
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view
from rest_framework.response import Response

from reviews.models import Review, ReviewPhoto
from reviews.serializers import BestReviewSerializer
from storefront.visibility import visible_products
from vehicles.models import Applicability

BEST_COUNT = 9
# Фото есть у каждого пятого отзыва: без квоты они терялись бы среди остальных.
WITH_PHOTO_COUNT = 5


@extend_schema(responses=BestReviewSerializer(many=True))
@api_view(["GET"])
def best_reviews(request):
    """Случайные лучшие отзывы для главной: каждый раз другие, не больше одного на товар."""
    photos = ReviewPhoto.objects.filter(review=OuterRef("pk"), is_hidden=False)
    rows = list(
        Review.objects.best().filter(product__in=visible_products(), product__slug__isnull=False)
        .annotate(has_photo=Exists(photos)).order_by().values_list("pk", "product_id", "has_photo")
    )
    random.shuffle(rows)
    with_photo = {product_id: pk for pk, product_id, has_photo in rows if has_photo}
    chosen = dict(list(with_photo.items())[:WITH_PHOTO_COUNT])
    for pk, product_id, _ in rows:
        if len(chosen) == BEST_COUNT:
            break
        chosen.setdefault(product_id, pk)
    chosen = list(chosen.values())
    random.shuffle(chosen)
    links = Applicability.objects.select_related("generation__car_model__make", "product")
    reviews = Review.objects.select_related("product").prefetch_related(
        Prefetch("product__applicability", queryset=links, to_attr="site_links"),
    ).with_photos().in_bulk(chosen)
    return Response(BestReviewSerializer([reviews[pk] for pk in chosen if pk in reviews], many=True).data)
