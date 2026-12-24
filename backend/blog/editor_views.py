"""API редактора статей. Каждый метод требует права blog.manage_articles."""

from django.http import Http404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.openapi import AutoSchema
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from blog import matching, payloads, publishing, search, serializers
from blog.access import CanManageArticles
from blog.blocks import article_video
from blog.images import ImageError, store_image
from blog.models import Article
from shop.pricing import price_field

WORD = [OpenApiParameter("word", str, description="Что ищем.")]
ERRORS = {400: serializers.BlogErrorSerializer, 409: serializers.BlogErrorSerializer}


@method_decorator(never_cache, name="dispatch")
class EditorView(APIView):
    permission_classes = [CanManageArticles]

    def get_authenticate_header(self, request):
        # 401 без входа и 403 без права: редактор по-разному объясняет, что делать.
        return "Session"

    def handle_exception(self, exc):
        if isinstance(exc, Article.DoesNotExist):
            exc = Http404()
        if isinstance(exc, publishing.RevisionConflict):
            return self._error(status.HTTP_409_CONFLICT, code="revision_conflict", revision=exc.revision)
        if isinstance(exc, publishing.DraftError):
            return self._error(status.HTTP_400_BAD_REQUEST, errors=exc.errors)
        return super().handle_exception(exc)

    @staticmethod
    def _error(http_status, **data):
        response = Response(data, status=http_status)
        response.exception = True
        return response

    @staticmethod
    def revision(request):
        value = request.data.get("revision") if isinstance(request.data, dict) else None
        if type(value) is not int:
            raise publishing.DraftError({"status": "Не указан номер правки."})
        return value

    @staticmethod
    def word(request):
        return request.query_params.get("word", "")[:120].replace("\0", "").strip()


class EditorArticlesView(EditorView):
    @extend_schema(operation_id="blog_editor_list", responses=serializers.BlogEditorRowSerializer(many=True))
    def get(self, request):
        return Response([
            {**payloads.editor_state(article), "title": article.working_title}
            for article in Article.objects.order_by("-updated_at")
        ])

    @extend_schema(
        operation_id="blog_editor_create", request=None, responses={201: serializers.BlogEditorArticleSerializer},
    )
    def post(self, request):
        article = Article.objects.create(created_by=request.user, updated_by=request.user)
        return Response(payloads.editor_article(article), status=status.HTTP_201_CREATED)


class DeleteBodySchema(AutoSchema):
    def _get_request_body(self, direction="request"):
        # drf-spectacular по умолчанию пропускает тело DELETE.
        if self.method != "DELETE":
            return super()._get_request_body(direction)
        component = self.resolve_serializer(self.get_request_serializer(), direction)
        return {"required": True, "content": {"application/json": {"schema": component.ref}}}


class EditorArticleView(EditorView):
    schema = DeleteBodySchema()

    @extend_schema(operation_id="blog_editor_retrieve", responses=serializers.BlogEditorArticleSerializer)
    def get(self, request, pk):
        return Response(payloads.editor_article(Article.objects.get(pk=pk)))

    @extend_schema(
        operation_id="blog_editor_save",
        request=serializers.BlogDraftSerializer,
        responses={200: serializers.BlogEditorStateSerializer, **ERRORS},
    )
    def patch(self, request, pk):
        article = publishing.save_draft(pk, request.data, self.revision(request), request.user)
        return Response(payloads.editor_state(article))

    @extend_schema(
        operation_id="blog_editor_delete", request=serializers.BlogRevisionSerializer, responses={204: None, **ERRORS},
    )
    def delete(self, request, pk):
        publishing.delete_draft(pk, self.revision(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


class EditorPublishView(EditorView):
    @extend_schema(
        operation_id="blog_editor_publish",
        request=serializers.BlogRevisionSerializer,
        responses={200: serializers.BlogEditorStateSerializer, **ERRORS},
    )
    def post(self, request, pk):
        return Response(payloads.editor_state(publishing.publish(pk, self.revision(request), request.user)))


class EditorUnpublishView(EditorView):
    @extend_schema(
        operation_id="blog_editor_unpublish",
        request=serializers.BlogRevisionSerializer,
        responses={200: serializers.BlogEditorStateSerializer, **ERRORS},
    )
    def post(self, request, pk):
        return Response(payloads.editor_state(publishing.unpublish(pk, self.revision(request), request.user)))


class EditorDiscardView(EditorView):
    @extend_schema(
        operation_id="blog_editor_discard",
        request=serializers.BlogRevisionSerializer,
        responses={200: serializers.BlogEditorArticleSerializer, **ERRORS},
    )
    def post(self, request, pk):
        return Response(payloads.editor_article(publishing.discard(pk, self.revision(request), request.user)))


class EditorPreviewView(EditorView):
    @extend_schema(operation_id="blog_editor_preview", responses=serializers.BlogArticleSerializer)
    def get(self, request, pk):
        article = Article.objects.get(pk=pk)
        return Response(payloads.article_page(article, publishing.working_copy(article), price_field(request.user)))


class EditorImagesView(EditorView):
    parser_classes = [MultiPartParser]

    @extend_schema(
        operation_id="blog_editor_upload",
        request=serializers.BlogUploadSerializer,
        responses={201: serializers.BlogImageSerializer, 400: serializers.BlogErrorSerializer},
    )
    def post(self, request, pk):
        article = Article.objects.get(pk=pk)
        try:
            image = store_image(article, request.FILES.get("image"))
        except ImageError as error:
            raise publishing.DraftError({"image": str(error)}) from error
        return Response(payloads.image_payload(image), status=status.HTTP_201_CREATED)


class EditorCoverageView(EditorView):
    @extend_schema(
        operation_id="blog_editor_coverage",
        request=serializers.BlogLinksSerializer,
        responses=serializers.BlogCoverageSerializer,
    )
    def post(self, request):
        data = serializers.BlogLinksSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        return Response(matching.coverage(data.validated_data))


class EditorCarsView(EditorView):
    @extend_schema(
        operation_id="blog_editor_cars", parameters=WORD, responses=serializers.BlogOptionSerializer(many=True),
    )
    def get(self, request):
        return Response(search.cars(self.word(request)))


class EditorCategoriesView(EditorView):
    @extend_schema(
        operation_id="blog_editor_categories", parameters=WORD, responses=serializers.BlogOptionSerializer(many=True),
    )
    def get(self, request):
        return Response(search.categories(self.word(request)))


class EditorProductsView(EditorView):
    @extend_schema(
        operation_id="blog_editor_products", parameters=WORD, responses=serializers.BlogItemSerializer(many=True),
    )
    def get(self, request):
        return Response(search.products(self.word(request)))


class EditorVideoView(EditorView):
    """Правило, какие видео встраиваются, одно — на сервере."""

    @extend_schema(
        operation_id="blog_editor_video",
        parameters=[OpenApiParameter("url", str, description="Ссылка на ролик или код вставки.")],
        responses={200: serializers.ProductVideoSerializer, 400: serializers.BlogErrorSerializer},
    )
    def get(self, request):
        video = article_video(request.query_params.get("url"))
        if not video:
            raise publishing.DraftError({"video": "Не удалось распознать видео. Подходят ссылки Rutube, VK Видео и YouTube."})
        return Response(video)
