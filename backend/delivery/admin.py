from django import forms
from django.contrib import admin

from .clients import DeliveryUnavailable, apiship_providers
from .models import DeliveryProvider, DeliverySettings


class DeliveryProviderForm(forms.ModelForm):
    """ТК добавляется только из служб, подключённых в кабинете ApiShip: ключ не вводится вручную."""

    provider_key = forms.ChoiceField(label="Служба ApiShip")

    class Meta:
        model = DeliveryProvider
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["name"].required = False
        self.fields["name"].help_text = "Как покупатель увидит службу. Пусто — название из ApiShip."
        try:
            self.connected = apiship_providers()
        except DeliveryUnavailable:
            self.connected = None
        current = self.instance.provider_key if self.instance.pk else None
        taken = set(DeliveryProvider.objects.exclude(pk=self.instance.pk).values_list("provider_key", flat=True))
        choices = [(key, f"{name} ({key})") for key, name in (self.connected or {}).items() if key not in taken]
        if current and all(key != current for key, _ in choices):
            # Служба уже в базе, но в ApiShip её отключили: оставляем, чтобы запись можно было сохранить или выключить.
            choices.insert(0, (current, f"{self.instance.name} ({current}) — не подключена в ApiShip"))
        self.fields["provider_key"].choices = [("", "———")] + choices
        if self.connected is None:
            self.fields["provider_key"].help_text = "ApiShip сейчас недоступен: список служб не загрузился, попробуйте позже."
        elif not choices:
            self.fields["provider_key"].help_text = "Все службы, подключённые в ApiShip, уже добавлены."
        else:
            self.fields["provider_key"].help_text = "Службы, подключённые в кабинете ApiShip."

    def clean(self):
        cleaned = super().clean()
        key = cleaned.get("provider_key")
        if key and not cleaned.get("name"):
            cleaned["name"] = (self.connected or {}).get(key) or self.instance.name or key
        return cleaned


@admin.register(DeliveryProvider)
class DeliveryProviderAdmin(admin.ModelAdmin):
    form = DeliveryProviderForm
    list_display = ("name", "provider_key", "is_active", "for_door", "for_pvz", "for_retail", "for_wholesale", "display_order")
    list_editable = ("is_active", "for_door", "for_pvz", "for_retail", "for_wholesale", "display_order")
    list_filter = ("is_active", "for_door", "for_pvz")
    search_fields = ("name", "provider_key")

    def get_changelist_form(self, request, **kwargs):
        # В списке ключ не редактируется, запрос к ApiShip для каждой строки не нужен.
        return forms.modelform_factory(DeliveryProvider, fields=self.list_editable)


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
