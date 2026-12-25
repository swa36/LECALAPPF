"""Контракт API статей."""

from rest_framework import serializers

from storefront.serializers import ProductCardSerializer, ProductVideoSerializer, SeoSerializer

KINDS = ("makes", "car_models", "generations", "categories")


class BlogErrorSerializer(serializers.Serializer):
    detail = serializers.CharField(required=False)
    errors = serializers.DictField(child=serializers.CharField(), required=False, help_text="Сообщения по полям.")
    revision = serializers.IntegerField(required=False)
    code = serializers.CharField(required=False)


class BlogImageSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    url = serializers.CharField()
    width = serializers.IntegerField()
    height = serializers.IntegerField()


class BlogLatestSerializer(serializers.Serializer):
    slug = serializers.SlugField()
    title = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    cover = BlogImageSerializer(allow_null=True)


class BlogStateSerializer(serializers.Serializer):
    has_articles = serializers.BooleanField()
    latest = BlogLatestSerializer(allow_null=True)


class BlogCardSerializer(BlogLatestSerializer):
    id = serializers.IntegerField()
    cars = serializers.ListField(child=serializers.CharField(), help_text="Марки, модели и поколения.")
    kinds = serializers.ListField(child=serializers.CharField(), help_text="Виды лекал.")
    published_at = serializers.DateTimeField(allow_null=True)


class BlogFacetSerializer(serializers.Serializer):
    slug = serializers.SlugField()
    name = serializers.CharField()
    count = serializers.IntegerField()


class BlogFeedSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    page = serializers.IntegerField()
    pages = serializers.IntegerField()
    results = BlogCardSerializer(many=True)
    makes = BlogFacetSerializer(many=True)
    categories = BlogFacetSerializer(many=True)
    seo = SeoSerializer()


class BlogPhotoSerializer(serializers.Serializer):
    image = BlogImageSerializer()
    caption = serializers.CharField(allow_blank=True)


class BlogBlockSerializer(serializers.Serializer):
    """Заполнено только то поле, которое нужно блоку этого типа."""

    id = serializers.CharField()
    type = serializers.ChoiceField(
        choices=["paragraph", "header", "list", "photo", "video", "product", "warning"],
    )
    text = serializers.CharField(required=False, help_text="paragraph — HTML с a, b, i, br; header и warning — текст.")
    level = serializers.IntegerField(required=False)
    items = serializers.ListField(child=serializers.CharField(), required=False)
    ordered = serializers.BooleanField(required=False)
    start = serializers.IntegerField(required=False)
    photo = BlogPhotoSerializer(required=False)
    video = ProductVideoSerializer(required=False)
    product = serializers.IntegerField(required=False, help_text="id товара из products.")


class BlogTagSerializer(serializers.Serializer):
    name = serializers.CharField()
    path = serializers.CharField(allow_null=True)


class BlogProductSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    card = ProductCardSerializer()


class BlogArticleSerializer(BlogCardSerializer):
    links = BlogTagSerializer(many=True)
    modified_at = serializers.DateTimeField(allow_null=True)
    blocks = BlogBlockSerializer(many=True)
    products = BlogProductSerializer(many=True)
    related = BlogCardSerializer(many=True)
    seo = SeoSerializer()


class BlogEditorStateSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    revision = serializers.IntegerField()
    published = serializers.BooleanField()
    slug = serializers.CharField(allow_null=True)
    has_draft = serializers.BooleanField()
    updated_at = serializers.DateTimeField()
    published_at = serializers.DateTimeField(allow_null=True)
    modified_at = serializers.DateTimeField(allow_null=True)


class BlogEditorRowSerializer(BlogEditorStateSerializer):
    title = serializers.CharField(allow_blank=True)


class BlogOptionSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=KINDS)
    id = serializers.IntegerField()
    label = serializers.CharField()


class BlogItemSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    article = serializers.CharField()
    path = serializers.CharField()
    image = serializers.CharField(allow_null=True)


def _ids():
    return serializers.ListField(child=serializers.IntegerField(min_value=1), required=False, max_length=1000)


class BlogLinksSerializer(serializers.Serializer):
    for_all = serializers.BooleanField(required=False)
    makes = _ids()
    car_models = _ids()
    generations = _ids()
    categories = _ids()
    products = _ids()


class BlogStoredBlockSerializer(serializers.Serializer):
    id = serializers.CharField()
    type = serializers.CharField()
    data = serializers.DictField()


class BlogRevisionSerializer(serializers.Serializer):
    revision = serializers.IntegerField()


class BlogDraftSerializer(BlogLinksSerializer, BlogRevisionSerializer):
    title = serializers.CharField(required=False, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True)
    cover = serializers.IntegerField(required=False, allow_null=True)
    blocks = BlogStoredBlockSerializer(many=True, required=False)


class BlogEditorArticleSerializer(BlogEditorRowSerializer):
    description = serializers.CharField(allow_blank=True)
    cover = serializers.IntegerField(allow_null=True)
    blocks = BlogStoredBlockSerializer(many=True)
    for_all = serializers.BooleanField()
    makes = serializers.ListField(child=serializers.IntegerField())
    car_models = serializers.ListField(child=serializers.IntegerField())
    generations = serializers.ListField(child=serializers.IntegerField())
    categories = serializers.ListField(child=serializers.IntegerField())
    products = serializers.ListField(child=serializers.IntegerField())
    options = BlogOptionSerializer(many=True, help_text="Подписи выбранных привязок.")
    items = BlogItemSerializer(many=True, help_text="Товары, выбранные и вставленные в текст.")
    photos = BlogImageSerializer(many=True)


class BlogCoverageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    direct = serializers.IntegerField()
    by_match = serializers.IntegerField()
    brand_only = serializers.IntegerField(help_text="Товары «на всю марку», которые статья про модель не заденет.")


class BlogUploadSerializer(serializers.Serializer):
    image = serializers.ImageField()
