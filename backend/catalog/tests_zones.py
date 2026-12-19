import uuid
from unittest.mock import patch

from django.test import TestCase

from catalog.models import Category, Product, Zone
from catalog.zones import set_product_zones, sync_zones
from src.lekala_class.class_1C.GetData1C import GetData1C

HEADLIGHTS = "55555555-0000-0000-0000-000000000001"
PANEL = "55555555-0000-0000-0000-000000000002"
SCREEN = "55555555-0000-0000-0000-000000000003"


def product():
    category = Category.objects.create(uuid_1C=uuid.uuid4(), name="Лекала для экранов")
    return Product.objects.create(uuid_1C=uuid.uuid4(), article_1C="A", code_1C="A", data_version="1",
                                  name="Плёнка", description="", category=category)


class ZonesTest(TestCase):
    def test_sync_zones_upsert_keeps_slug(self):
        self.assertEqual(sync_zones([{"id": HEADLIGHTS, "name": "Фары", "order": 1}]), 1)
        zone = Zone.objects.get(uuid_1C=HEADLIGHTS)
        self.assertEqual(zone.slug, "fary")
        sync_zones([{"id": HEADLIGHTS, "name": "Фары и фонари", "order": 5}])
        zone.refresh_from_db()
        self.assertEqual((zone.name, zone.order, zone.slug), ("Фары и фонари", 5, "fary"))

    def test_set_product_zones_multiple(self):
        sync_zones([{"id": PANEL, "name": "Приборная панель", "order": 1}])
        item = product()
        set_product_zones(item, [{"id": PANEL, "name": "Приборная панель", "order": 1},
                                 {"id": SCREEN, "name": "Монитор", "order": 2}])
        self.assertEqual(sorted(item.zones.values_list("name", flat=True)), ["Монитор", "Приборная панель"])
        set_product_zones(item, [{"id": SCREEN, "name": "Монитор", "order": 2}])
        self.assertEqual(list(item.zones.values_list("name", flat=True)), ["Монитор"])

    def test_empty_product_zones_keep_prefilled(self):
        item = product()
        item.zones.add(Zone.objects.create(uuid_1C=uuid.uuid4(), name="Салон", slug="salon"))
        set_product_zones(item, [])
        self.assertEqual(list(item.zones.values_list("name", flat=True)), ["Салон"])

    def test_1c_zone_takes_over_prefilled_by_name(self):
        prefilled = Zone.objects.create(uuid_1C=uuid.uuid4(), name="Фары и фонари", order=10, slug="fary-i-fonari")
        item = product()
        item.zones.add(prefilled)
        set_product_zones(item, [{"id": HEADLIGHTS, "name": "Фары и фонари", "order": 5}])
        zone = Zone.objects.get()
        self.assertEqual((zone.pk, str(zone.uuid_1C), zone.order, zone.slug),
                         (prefilled.pk, HEADLIGHTS, 5, "fary-i-fonari"))
        self.assertEqual(list(item.zones.all()), [zone])

    def test_empty_zones_response_deletes_nothing(self):
        sync_zones([{"id": HEADLIGHTS, "name": "Фары", "order": 1}])
        self.assertEqual(sync_zones([]), 0)
        self.assertEqual(Zone.objects.count(), 1)

    @patch("src.lekala_class.class_1C.ExChange1C.requests.Session.request")
    def test_set_zones_reads_endpoint(self, request):
        from catalog.tests import fake_response
        request.return_value = fake_response({"value": [{"id": HEADLIGHTS, "name": "Фары", "order": 1}]})
        GetData1C().set_zones()
        self.assertTrue(request.call_args.kwargs["url"].endswith("zones"))
        self.assertTrue(Zone.objects.filter(uuid_1C=HEADLIGHTS).exists())


class ZonesRobustnessTest(TestCase):
    def test_sync_zones_skips_incomplete_records(self):
        self.assertEqual(sync_zones([{"id": HEADLIGHTS}, {"name": "Без id"}, {"id": "кривой", "name": "X"},
                                     {"id": PANEL, "name": "Приборная панель", "order": 2}]), 1)
        self.assertEqual(list(Zone.objects.values_list("name", flat=True)), ["Приборная панель"])

    def test_set_zones_failure_does_not_stop_import(self):
        with patch("catalog.zones.sync_zones", side_effect=RuntimeError("boom")), \
                patch("src.lekala_class.class_1C.ExChange1C.ExChange1C.get_zones", return_value={"value": []}):
            GetData1C().set_zones()  # не бросает
