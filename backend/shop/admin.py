from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User

from shop.models import Customer


class CustomerInline(admin.StackedInline):
    model = Customer
    extra = 0
    readonly_fields = ("personal_data_consent_at", "policy_revision")


class ShopUserAdmin(UserAdmin):
    inlines = (CustomerInline,)


admin.site.unregister(User)
admin.site.register(User, ShopUserAdmin)
