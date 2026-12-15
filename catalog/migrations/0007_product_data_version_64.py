# Хотфикс для master и ветки: 1С отдаёт у товаров с применяемостью data_version —
# SHA-1 (40 символов), в прежние 30 он не помещался и товар не сохранялся.
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('catalog', '0006_product_is_archive'),
    ]

    operations = [
        migrations.AlterField(
            model_name='product',
            name='data_version',
            field=models.CharField(max_length=64, verbose_name='DataVersion'),
        ),
    ]
