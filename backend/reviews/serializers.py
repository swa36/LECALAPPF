from django.utils import timezone
from rest_framework import serializers

from reviews.models import Review
from storefront.canonical import earliest_link
from storefront.paths import link_path, product_path


class ReviewPhotoSerializer(serializers.Serializer):
    url = serializers.CharField(source="image.url")


class ReviewSerializer(serializers.ModelSerializer):
    source_name = serializers.CharField(source="get_source_display")
    date = serializers.SerializerMethodField()
    photos = ReviewPhotoSerializer(source="site_photos", many=True)

    class Meta:
        model = Review
        fields = ["id", "source_name", "rating", "date", "text", "pros", "cons", "photos"]
        read_only_fields = fields

    # Готовый день по Москве: сервер и браузер в другом поясе должны показать одно и то же.
    def get_date(self, review) -> str:
        return timezone.localtime(review.posted_at).strftime("%d.%m.%Y")


class ReviewProductSerializer(serializers.Serializer):
    name = serializers.CharField()
    path = serializers.SerializerMethodField()

    def get_path(self, product) -> str:
        links = product.site_links
        # У товара для разных моделей своя страница со списком машин, у остальных главная — страница машины.
        if len({link.generation.car_model_id for link in links}) == 1:
            return link_path(earliest_link(links))
        return product_path(product)


class BestReviewSerializer(ReviewSerializer):
    product = ReviewProductSerializer()

    class Meta(ReviewSerializer.Meta):
        fields = [*ReviewSerializer.Meta.fields, "product"]
        read_only_fields = fields
