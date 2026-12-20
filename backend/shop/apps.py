from django.apps import AppConfig


class ShopConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "shop"
    verbose_name = "Магазин"

    def ready(self):
        from django.db.models.signals import post_delete, post_save

        from .email_domains import invalidate_allowed_domains_cache
        from .models import AllowedEmailDomain

        post_save.connect(invalidate_allowed_domains_cache, sender=AllowedEmailDomain,
                          dispatch_uid="shop.allowed_email_domains.save")
        post_delete.connect(invalidate_allowed_domains_cache, sender=AllowedEmailDomain,
                            dispatch_uid="shop.allowed_email_domains.delete")
