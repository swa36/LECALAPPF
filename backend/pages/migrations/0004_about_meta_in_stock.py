from django.db import migrations

OLD = "LekalaPPF изготавливает в Калуге готовые лекала и защитные плёнки PPF под заказ."
NEW = "LekalaPPF производит в Калуге готовые лекала и защитные плёнки PPF."


def forwards(apps, schema_editor):
    # Только начальный текст из 0002: правку владельца в админке не трогаем.
    apps.get_model("pages", "StaticPage").objects.filter(slug="about", meta_description=OLD).update(meta_description=NEW)


class Migration(migrations.Migration):
    dependencies = [("pages", "0003_in_stock_wording")]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
