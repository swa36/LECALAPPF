from django.db import migrations

# Решения владельца 22.12.2026: почта магазина — на своём домене, из служб доставки пока только СДЭК.
REPLACEMENTS = (
    ("infolppf@mail.ru", "info@lekalappf.ru"),
    ("отправляем со склада в Калуге — СДЭК, Почтой России, Деловыми линиями и другими службами доставки.",
     "отправляем со склада в Калуге службой доставки СДЭК."),
    ("отправляет заказы из Калуги СДЭК, Почтой России, Деловыми линиями и другими службами доставки.",
     "отправляет заказы из Калуги службой доставки СДЭК."),
)


def forwards(apps, schema_editor):
    for page in apps.get_model("pages", "StaticPage").objects.all():
        content = page.content
        for old, new in REPLACEMENTS:
            content = content.replace(old, new)
        if content != page.content:
            page.content = content
            page.save(update_fields=["content"])


class Migration(migrations.Migration):
    dependencies = [("pages", "0005_payment_delivery_details")]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
