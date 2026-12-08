from django.urls import path

from onec_stub import views_catalog as catalog
from onec_stub import views_vehicles as vehicles

app_name = "onec_stub"

urlpatterns = [
    path("products", catalog.products),
    path("categories", catalog.categories),
    path("attributes", catalog.attributes),
    path("pricetypes", catalog.pricetypes),
    path("orders-in-shipping", catalog.orders_in_shipping),
    path("product-images/<str:product_id>", catalog.product_images),
    path("order", catalog.order),
    path("zones", vehicles.zones),
    path("generation-images/<str:generation_id>", vehicles.generation_images),
]
