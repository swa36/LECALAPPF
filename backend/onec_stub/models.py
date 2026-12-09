from django.db import models


class StubOrder(models.Model):
    """Заказ, принятый заглушкой вместо 1С."""
    ref_key = models.UUIDField(unique=True)
    number = models.CharField(max_length=100, blank=True, db_index=True)
    body = models.JSONField()
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Заказ в заглушке 1С'
        verbose_name_plural = 'Заказы в заглушке 1С'
