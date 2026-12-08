from django.conf import settings
from django.urls import path
from drf_spectacular.views import SpectacularAPIView
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.renderers import JSONRenderer

from .views_categories import category_detail, category_tree
from .views_pages import page_detail, page_menu


class StorefrontSchemaView(SpectacularAPIView):
    renderer_classes = [JSONRenderer]

    def get_permissions(self):
        if settings.DEBUG:
            return [AllowAny()]
        return [IsAdminUser()]


app_name = "storefront"
urlpatterns = [
    path("schema/", StorefrontSchemaView.as_view(), name="schema"),
    path("categories/", category_tree, name="category-tree"),
    path("categories/<path:slug_path>/", category_detail, name="category-detail"),
    path("pages/", page_menu, name="page-menu"),
    path("pages/<slug:slug>/", page_detail, name="page-detail"),
]
