from django.core.management.base import BaseCommand

from catalog.models import Product
from src.lekala_class.class_1C.GetData1C import GetData1C
from vehicles.sync import apply_vehicle_data


class Command(BaseCommand):
    help = ("Заново принимает из 1С машины, применяемость, зоны и их фото для всех товаров, "
            "не глядя на data_version. Для первой загрузки и перехода с заглушки на настоящую 1С.")

    def handle(self, *args, **options):
        data = GetData1C()
        data.set_zones()
        items = data.get_all_products()
        products = {str(p.uuid_1C): p for p in Product.objects.all()}
        totals = {"created": 0, "updated": 0, "deleted": 0}
        handled = 0
        for item in items:
            product = products.get(str(item.get("ref_key")))
            if product is None:
                continue
            handled += 1
            result = apply_vehicle_data(product, item, async_images=False)
            if result is not None:
                for key in totals:
                    totals[key] += getattr(result, key)
        self.stdout.write(f"товаров: {handled}, связок: создано {totals['created']}, "
                          f"изменено {totals['updated']}, удалено {totals['deleted']}")
