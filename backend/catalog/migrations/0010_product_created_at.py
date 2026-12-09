from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('catalog', '0009_fill_site_slugs'),
    ]

    operations = [
        migrations.AddField(
            model_name='product',
            name='created_at',
            # Без разового default Django проставит текущую дату старым товарам.
            field=models.DateTimeField(auto_now_add=True, null=True, db_index=True, default=None),
            preserve_default=False,
        ),
    ]
