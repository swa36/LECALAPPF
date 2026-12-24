from django.urls import path

from . import editor_views, views

app_name = "blog"

ARTICLE = "editor/articles/<int:pk>/"

urlpatterns = [
    path("state/", views.BlogStateView.as_view(), name="state"),
    path("articles/", views.ArticleListView.as_view(), name="list"),
    path("articles/<slug:slug>/", views.ArticleDetailView.as_view(), name="detail"),
    path("for-product/<slug:slug>/", views.ProductArticlesView.as_view(), name="for-product"),
    path("editor/articles/", editor_views.EditorArticlesView.as_view(), name="editor-list"),
    path(ARTICLE, editor_views.EditorArticleView.as_view(), name="editor-detail"),
    path(f"{ARTICLE}publish/", editor_views.EditorPublishView.as_view(), name="editor-publish"),
    path(f"{ARTICLE}unpublish/", editor_views.EditorUnpublishView.as_view(), name="editor-unpublish"),
    path(f"{ARTICLE}discard/", editor_views.EditorDiscardView.as_view(), name="editor-discard"),
    path(f"{ARTICLE}preview/", editor_views.EditorPreviewView.as_view(), name="editor-preview"),
    path(f"{ARTICLE}images/", editor_views.EditorImagesView.as_view(), name="editor-images"),
    path("editor/cars/", editor_views.EditorCarsView.as_view(), name="editor-cars"),
    path("editor/categories/", editor_views.EditorCategoriesView.as_view(), name="editor-categories"),
    path("editor/products/", editor_views.EditorProductsView.as_view(), name="editor-products"),
    path("editor/video/", editor_views.EditorVideoView.as_view(), name="editor-video"),
    path("editor/coverage/", editor_views.EditorCoverageView.as_view(), name="editor-coverage"),
]
