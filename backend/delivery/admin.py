from django.contrib import admin

from .models import DeliveryProvider, DeliverySettings


@admin.register(DeliveryProvider)
class DeliveryProviderAdmin(admin.ModelAdmin):
    list_display = ("name", "provider_key", "is_active", "for_door", "for_pvz", "for_retail", "for_wholesale", "display_order")
    list_editable = ("is_active", "for_door", "for_pvz", "for_retail", "for_wholesale", "display_order")
    list_filter = ("is_active", "for_door", "for_pvz")
    search_fields = ("name", "provider_key")


@admin.register(DeliverySettings)
class DeliverySettingsAdmin(admin.ModelAdmin):
    fieldsets = (
        ("Склад отправки", {"fields": ("sender_city", "sender_city_guid", "sender_address", "sender_index")}),
        ("Посылка", {
            "description": "У товаров нет веса и размеров: ApiShip считает доставку по этой посылке.",
            "fields": ("parcel_weight", "parcel_extra_weight", "parcel_length", "parcel_width", "parcel_height"),
        }),
        ("Самовывоз", {"fields": ("pickup_enabled", "pickup_address")}),
    )

    def has_add_permission(self, request):
        return not DeliverySettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
