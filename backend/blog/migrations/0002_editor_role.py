from django.db import migrations

GROUP = "Редактор статей"


def create_editors_group(apps, schema_editor):
    # Права Django создаёт в post_migrate, то есть позже этой миграции: заводим право явно.
    content_type, _ = apps.get_model("contenttypes", "ContentType").objects.get_or_create(
        app_label="blog", model="article",
    )
    permission, _ = apps.get_model("auth", "Permission").objects.get_or_create(
        content_type=content_type, codename="manage_articles",
        defaults={"name": "Может писать и публиковать статьи"},
    )
    group, _ = apps.get_model("auth", "Group").objects.get_or_create(name=GROUP)
    group.permissions.add(permission)


class Migration(migrations.Migration):
    dependencies = [
        ("blog", "0001_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]

    # При откате группа остаётся: в ней могут быть люди.
    operations = [migrations.RunPython(create_editors_group, migrations.RunPython.noop)]
