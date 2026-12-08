from django.conf import settings
from django.urls import path
from drf_spectacular.views import SpectacularAPIView
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.renderers import JSONRenderer


class StorefrontSchemaView(SpectacularAPIView):
    renderer_classes = [JSONRenderer]

    def get_permissions(self):
        if settings.DEBUG:
            return [AllowAny()]
        return [IsAdminUser()]


app_name = "storefront"
urlpatterns = [
    path("schema/", StorefrontSchemaView.as_view(), name="schema"),
]
