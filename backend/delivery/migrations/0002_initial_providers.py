from django.db import migrations


PROVIDERS = (
    {"provider_key": "cdek", "name": "СДЭК", "display_order": 1},
    {"provider_key": "rupost", "name": "Почта России", "display_order": 2},
    {"provider_key": "dpd", "name": "DPD", "display_order": 3},
    {"provider_key": "dellin", "name": "Деловые линии", "display_order": 4, "is_active": False},
)


def add_providers(apps, schema_editor):
    DeliveryProvider = apps.get_model("delivery", "DeliveryProvider")
    for values in PROVIDERS:
        DeliveryProvider.objects.get_or_create(provider_key=values["provider_key"], defaults=values)


def remove_providers(apps, schema_editor):
    apps.get_model("delivery", "DeliveryProvider").objects.filter(
        provider_key__in=[values["provider_key"] for values in PROVIDERS],
    ).delete()


class Migration(migrations.Migration):
    dependencies = [("delivery", "0001_initial")]

    operations = [migrations.RunPython(add_providers, remove_providers)]
