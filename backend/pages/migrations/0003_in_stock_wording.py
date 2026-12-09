from django.db import migrations, models

D = "СДЭК, Почтой России, Деловыми линиями и другими службами доставки"

# Начальные тексты из 0002 говорили «под заказ» — теперь товар показывается в наличии.
# Меняем только неизменённые фразы: правки владельца в админке не трогаем.
REPLACEMENTS = {
    "delivery": [(
        "Готовые лекала и защитные плёнки PPF изготавливаем под заказ. "
        "Отправляем заказы из Калуги службами доставки через ApiShip.",
        f"Готовые лекала и защитные плёнки PPF отправляем со склада в Калуге — {D}.",
    )],
    "payment": [(
        "Готовим товары под заказ. Чтобы уточнить состав заказа и срок изготовления, свяжитесь с менеджером.",
        "Чтобы уточнить состав заказа и сроки отправки, свяжитесь с менеджером.",
    )],
    "about": [("Изготавливаем товары под заказ в Калуге.", "Производство и склад — в Калуге.")],
    "rules": [
        ("Продавец изготавливает под заказ и передаёт покупателю", "Продавец передаёт покупателю"),
        ("Продавец отправляет заказы из Калуги службами доставки через ApiShip.",
         f"Продавец отправляет заказы из Калуги {D}."),
    ],
    "wholesale": [("LekalaPPF изготавливает под заказ готовые лекала", "LekalaPPF производит готовые лекала")],
}


def forwards(apps, schema_editor):
    SiteSettings = apps.get_model("pages", "SiteSettings")
    SiteSettings.objects.filter(production_time="Изготавливаем под заказ").update(production_time="В наличии")
    StaticPage = apps.get_model("pages", "StaticPage")
    for slug, pairs in REPLACEMENTS.items():
        page = StaticPage.objects.filter(slug=slug).first()
        if page is None:
            continue
        content = page.content
        for old, new in pairs:
            content = content.replace(old, new)
        if content != page.content:
            page.content = content
            page.save(update_fields=["content"])


class Migration(migrations.Migration):
    dependencies = [("pages", "0002_initial_pages")]

    operations = [
        migrations.AlterField(
            model_name="sitesettings",
            name="production_time",
            field=models.CharField(default="В наличии", max_length=200, verbose_name="Наличие на карточке товара"),
        ),
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
