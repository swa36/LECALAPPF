from django.db import migrations


# Как в VDF: зоны .ru и .рф и международный адрес Яндекса.
DEFAULTS = [
    {"domain": "ru", "is_idn": False, "punycode": "ru"},
    {"domain": "рф", "is_idn": True, "punycode": "xn--p1ai"},
    {"domain": "yandex.com", "is_idn": False, "punycode": "yandex.com"},
]


def seed(apps, schema_editor):
    model = apps.get_model("shop", "AllowedEmailDomain")
    for item in DEFAULTS:
        model.objects.get_or_create(domain=item["domain"], defaults=item)


def unseed(apps, schema_editor):
    model = apps.get_model("shop", "AllowedEmailDomain")
    model.objects.filter(domain__in=[item["domain"] for item in DEFAULTS]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("shop", "0009_allowed_email_domain"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
