from uuid import uuid4

from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User
from django.utils.html import format_html
from django.utils import timezone

from shop.models import AllowedEmailDomain, Customer, Inquiry, InvoiceSettings, SiteOrder, SiteOrderItem, SocialAccount
from shop.tasks import send_site_order_to_1c


class CustomerInline(admin.StackedInline):
    model = Customer
    extra = 0
    readonly_fields = ("personal_data_consent_at", "policy_revision")


class SocialAccountInline(admin.TabularInline):
    """Привязки создаёт сам покупатель; здесь их можно только посмотреть и удалить."""

    model = SocialAccount
    extra = 0
    readonly_fields = ("provider", "uid", "created_at")

    def has_add_permission(self, request, obj=None):
        return False


class ShopUserAdmin(UserAdmin):
    inlines = (CustomerInline, SocialAccountInline)


admin.site.unregister(User)
admin.site.register(User, ShopUserAdmin)


class SiteOrderItemInline(admin.TabularInline):
    model = SiteOrderItem
    fields = readonly_fields = ("name", "article", "product", "applicability", "price", "quantity", "line_total")
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(SiteOrder)
class SiteOrderAdmin(admin.ModelAdmin):
    list_display = ("number", "created_at", "buyer", "total", "payment_method", "status", "exchange_1c")
    list_filter = ("payment_method", "status", "delivery_method", "exchange_1c", "created_at")
    search_fields = ("number", "last_name", "email", "phone", "inn", "organization")
    fields = readonly_fields = (
        "number", "created_at", "status", "payment_method", "paid_at", "payment_transaction_id", "payment_link",
        "exchange_1c", "payment_link_issued_at",
        "user", "last_name", "first_name", "email", "phone", "inn", "organization",
        "goods_total", "delivery_price", "total", "delivery_method", "country", "city", "city_guid", "address",
        "point_code", "point_address", "tariff_id", "tariff_name", "provider", "comment",
        "personal_data_consent_at", "receipt_consent_at",
    )
    inlines = (SiteOrderItemInline,)
    actions = ("send_to_1c", "cancel_orders", "renew_links")

    @admin.action(description="Отозвать старые ссылки и выпустить новые", permissions=["change"])
    def renew_links(self, request, queryset):
        count = 0
        for pk in queryset.values_list("pk", flat=True):
            count += queryset.filter(pk=pk).update(payment_token=uuid4(), payment_link_issued_at=timezone.now())
        self.message_user(request, f"Перевыпущено ссылок: {count}. Старые ссылки недействительны.")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description="Покупатель")
    def buyer(self, order):
        return order.organization or f"{order.last_name} {order.first_name}"

    @admin.display(description="Ссылка на оплату или счёт")
    def payment_link(self, order):
        url = order.payment_url or order.invoice_url
        return format_html('<a href="{}">{}</a>', url, url) if url else None

    @admin.action(description="Отменить заказ (неоплаченный)", permissions=["change"])
    def cancel_orders(self, request, queryset):
        # Отменённый заказ нельзя оплатить по ссылке /pay/: PaymentDataView и webhook принимают только «new».
        canceled = queryset.filter(status=SiteOrder.Status.NEW).update(status=SiteOrder.Status.CANCELED)
        if canceled:
            self.message_user(
                request,
                f"Отменено: {canceled}. Если заказ уже передан в 1С, отмените его и там.",
                level=messages.SUCCESS,
            )
        skipped = queryset.count() - canceled
        if skipped:
            self.message_user(
                request, f"Пропущено: {skipped} — оплаченные не отменяются, нужен возврат.", level=messages.WARNING,
            )

    @admin.action(description="Отправить в 1С сейчас", permissions=["change"])
    def send_to_1c(self, request, queryset):
        order_ids = list(queryset.values_list("pk", flat=True))
        sent = sum(send_site_order_to_1c(order_id) for order_id in order_ids)
        if sent:
            self.message_user(request, f"Передано в 1С: {sent}.", level=messages.SUCCESS)
        if sent < len(order_ids):
            self.message_user(
                request,
                f"Пропущено или не удалось передать в 1С: {len(order_ids) - sent}.",
                level=messages.WARNING,
            )


@admin.register(InvoiceSettings)
class InvoiceSettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return super().has_add_permission(request) and not InvoiceSettings.objects.exists()


@admin.register(Inquiry)
class InquiryAdmin(admin.ModelAdmin):
    list_display = ("created_at", "kind", "name", "phone", "email", "company", "city")
    list_filter = ("kind",)
    search_fields = ("name", "phone", "email", "company", "message")
    readonly_fields = ("kind", "name", "phone", "email", "company", "city", "message", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(AllowedEmailDomain)
class AllowedEmailDomainAdmin(admin.ModelAdmin):
    """Почта, с которой можно зарегистрироваться на сайте (406-ФЗ)."""

    list_display = ("domain", "match_type", "punycode", "is_idn", "is_active")
    list_editable = ("is_active",)
    list_filter = ("is_active", "is_idn")
    search_fields = ("domain", "punycode")
    readonly_fields = ("punycode", "is_idn")

    @admin.display(description="Тип")
    def match_type(self, obj):
        return obj.match_type
