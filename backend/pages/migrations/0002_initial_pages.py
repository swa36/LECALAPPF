from pathlib import Path

import nh3
from django.db import migrations


CONTENT_DIR = Path(__file__).resolve().parent.parent / "initial_content"
INITIAL_PAGES = (
    ("delivery", "Доставка и возврат", 10, "Доставка лекал и плёнок PPF из Калуги, самовывоз и обращение по возврату."),
    ("payment", "Заказ и оплата", 20, "Как заказать лекала и плёнки PPF и оплатить заказ картой или по счёту."),
    ("wholesale", "Оптовикам", 30, "Как обсудить оптовые заказы на лекала и плёнки PPF с LekalaPPF."),
    ("about", "О компании", 40, "LekalaPPF изготавливает в Калуге готовые лекала и защитные плёнки PPF под заказ."),
    ("contact", "Контакты", 50, "Телефон, почта, адрес и часы работы LekalaPPF, реквизиты продавца."),
    ("rules", "Договор-оферта", None, "Условия заказа, оплаты и доставки товаров LekalaPPF, реквизиты продавца."),
    ("policy", "Политика в отношении обработки персональных данных", None,
     "Сведения об обработке персональных данных покупателей LekalaPPF и контакты оператора."),
)


def create_initial_pages(apps, schema_editor):
    static_pages = apps.get_model("pages", "StaticPage").objects.using(schema_editor.connection.alias)
    for slug, title, menu_order, description in INITIAL_PAGES:
        content = (CONTENT_DIR / f"{slug}.html").read_text(encoding="utf-8")
        static_pages.get_or_create(
            slug=slug,
            defaults={
                "title": title,
                "content": nh3.clean(content),
                "meta_description": description,
                "is_published": True,
                "show_in_menu": menu_order is not None,
                "menu_order": menu_order if menu_order is not None else 100,
            },
        )


class Migration(migrations.Migration):
    dependencies = [
        ("pages", "0001_initial"),
    ]

    operations = [
        # При откате сохраняем страницы и правки из админки.
        migrations.RunPython(create_initial_pages, migrations.RunPython.noop),
    ]
