from django.conf import settings
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.renderers import JSONRenderer

from shop.inquiries import InquiryView
from shop.orders import SiteOrderDetailView, SiteOrdersView
from shop.urls import cart_patterns
from shop.views_payments import (
    CloudPaymentsCheckView, CloudPaymentsWebhookView, InvoiceView, PaymentDataView, PaymentOptionsView, PublicOrderView,
)

from .views_cars import generation_detail, make_detail, make_list, model_detail
from .views_categories import category_detail, category_tree
from .views_pages import home, page_detail, page_menu, sitemap
from .views_products import link_detail, product_detail, product_list
from .views_search import search


class StorefrontSchemaView(SpectacularAPIView):
    renderer_classes = [JSONRenderer]

    def get_permissions(self):
        if settings.DEBUG:
            return [AllowAny()]
        return [IsAdminUser()]


app_name = "storefront"
urlpatterns = [
    path("schema/", StorefrontSchemaView.as_view(), name="schema"),
    path("account/", include("shop.urls")),
    path("cart/", include((cart_patterns, "shop-cart"))),
    path("delivery/", include("delivery.urls")),
    path("blog/", include("blog.urls")),
    path("reviews/", include("reviews.urls")),
    path("inquiries/", InquiryView.as_view(), name="inquiry"),
    path("orders/", SiteOrdersView.as_view(), name="order-list"),
    path("orders/<str:number>/", SiteOrderDetailView.as_view(), name="order-detail"),
    path(
        "orders/<str:number>/payment-data/",
        PaymentDataView.as_view(permission_classes=(IsAuthenticated,)),
        name="order-payment-data",
    ),
    path("orders/<str:number>/invoice/", InvoiceView.as_view(permission_classes=(IsAuthenticated,)), name="order-invoice"),
    path("pay/<uuid:token>/", PublicOrderView.as_view(), name="public-order"),
    path("pay/<uuid:token>/payment-data/", PaymentDataView.as_view(authentication_classes=()), name="public-payment-data"),
    path("pay/<uuid:token>/invoice/", InvoiceView.as_view(authentication_classes=()), name="public-invoice"),
    path("payments/cloudpayments/options/", PaymentOptionsView.as_view(), name="cloudpayments-options"),
    path("payments/cloudpayments/check/", CloudPaymentsCheckView.as_view(), name="cloudpayments-check"),
    path("payments/cloudpayments/pay/", CloudPaymentsWebhookView.as_view(), name="cloudpayments-webhook"),
    path("categories/", category_tree, name="category-tree"),
    path("categories/<path:slug_path>/", category_detail, name="category-detail"),
    path("cars/", make_list, name="make-list"),
    path("cars/<slug:make>/", make_detail, name="make-detail"),
    path("cars/<slug:make>/<slug:model>/", model_detail, name="model-detail"),
    path("cars/<slug:make>/<slug:model>/<slug:generation>/", generation_detail, name="generation-detail"),
    path("cars/<slug:make>/<slug:model>/<slug:generation>/<slug:product_slug>/", link_detail, name="link-detail"),
    path("products/", product_list, name="product-list"),
    path("products/<slug:slug>/", product_detail, name="product-detail"),
    path("search/", search, name="search"),
    path("home/", home, name="home"),
    path("sitemap/", sitemap, name="sitemap"),
    path("pages/", page_menu, name="page-menu"),
    path("pages/<slug:slug>/", page_detail, name="page-detail"),
]
