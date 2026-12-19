from django.test import TestCase

from vehicles.models import Applicability, CarModel, Generation, Make
from vehicles.sync import sync_applicability
from vehicles.tests.fixtures import lada_entry, m5_entry, m7_entry, make_product


class SyncApplicabilityTest(TestCase):
    def setUp(self):
        self.product = make_product()

    def test_creates_tree_from_tz_example(self):
        result = sync_applicability(self.product, [m5_entry(), m7_entry()])
        self.assertEqual(result.created, 2)
        self.assertEqual(Make.objects.get(avito_id="17351846").name, "AITO")
        self.assertEqual(CarModel.objects.filter(make__avito_id="17351846").count(), 2)
        g = Generation.objects.get(avito_id="22527119")
        self.assertEqual((g.name, g.year_from, g.year_to, g.in_production, g.years),
                         ("I рестайлинг", 2024, 2026, True, "2024-"))
        self.assertEqual(g.car_model.name, "M5")
        link = Applicability.objects.get(uuid_1C=m5_entry()["id"])
        self.assertEqual(link.site_name, "Бронеплёнка для оклейки фар AITO M5 (I рестайлинг) (2024-)")
        self.assertEqual(len(result.generations), 2)

    def test_second_run_writes_nothing(self):
        sync_applicability(self.product, [m5_entry(), m7_entry()])
        result = sync_applicability(self.product, [m5_entry(), m7_entry()])
        self.assertEqual((result.created, result.updated, result.deleted), (0, 0, 0))

    def test_second_run_keeps_updated_at(self):
        sync_applicability(self.product, [m5_entry(), m7_entry()])
        generations = dict(Generation.objects.values_list("pk", "updated_at"))
        links = dict(Applicability.objects.values_list("pk", "updated_at"))

        sync_applicability(self.product, [m5_entry(), m7_entry()])

        self.assertEqual(dict(Generation.objects.values_list("pk", "updated_at")), generations)
        self.assertEqual(dict(Applicability.objects.values_list("pk", "updated_at")), links)

    def test_changed_years_counted_as_update(self):
        sync_applicability(self.product, [m5_entry()])
        result = sync_applicability(self.product, [m5_entry(year_to=2027)])
        self.assertEqual(result.updated, 1)
        self.assertEqual(Generation.objects.get(avito_id="22527119").year_to, 2027)

    def test_missing_link_is_deleted(self):
        sync_applicability(self.product, [m5_entry(), m7_entry()])
        result = sync_applicability(self.product, [m5_entry()])
        self.assertEqual(result.deleted, 1)
        self.assertEqual(list(self.product.applicability.values_list("generation__car_model__name", flat=True)), ["M5"])

    def test_same_generation_two_products_one_row(self):
        other = make_product(code="AIM5-2")
        sync_applicability(self.product, [m5_entry()])
        sync_applicability(other, [m5_entry(id="11111111-0000-0000-0000-0000000000ff")])
        self.assertEqual(Generation.objects.count(), 1)
        self.assertEqual(Applicability.objects.count(), 2)

    def test_make_rename_keeps_slug(self):
        sync_applicability(self.product, [m5_entry(make="ВАЗ (LADA)")])
        make = Make.objects.get(avito_id="17351846")
        self.assertEqual(make.slug, "vaz-lada")
        sync_applicability(self.product, [m5_entry(make="LADA")])
        make.refresh_from_db()
        self.assertEqual((make.name, make.slug), ("LADA", "vaz-lada"))

    def test_manual_make_matched_case_insensitive(self):
        other = make_product(code="LX-2")
        sync_applicability(self.product, [lada_entry(make="KIA")])
        sync_applicability(other, [lada_entry(make="Kia", id="11111111-0000-0000-0000-0000000000fe")])
        self.assertEqual(Make.objects.count(), 1)
        self.assertEqual(CarModel.objects.count(), 1)

    def test_broken_entry_skipped(self):
        broken = m7_entry()
        del broken["generation_id"]
        result = sync_applicability(self.product, [m5_entry(), broken, lada_entry(year_from=None)])
        self.assertEqual(result.skipped, 2)
        self.assertEqual(result.created, 1)

    def test_generation_without_name_gets_year_slug(self):
        sync_applicability(self.product, [lada_entry(generation="")])
        self.assertEqual(Generation.objects.get().slug, "2015")


class SyncKeepsPrefillTest(TestCase):
    """Связки, подобранные по наименованию, живут, пока 1С не пришлёт машины товара."""

    def setUp(self):
        self.product = make_product()
        make = Make.objects.create(name="AITO", avito_id="17351846", slug="aito")
        model = CarModel.objects.create(make=make, name="M5", avito_id="17351851", slug="m5")
        self.generation = Generation.objects.create(
            uuid_1C="99999999-0000-0000-0000-000000000001", car_model=model, name="I рестайлинг",
            avito_id="22527119", year_from=2024, year_to=2026, years="2024-2026", slug="i-restayling",
        )
        self.link = Applicability.objects.create(
            uuid_1C="99999999-0000-0000-0000-000000000002", product=self.product, generation=self.generation,
            site_name="подбор", source=Applicability.SOURCE_AVITO,
        )

    def test_empty_list_keeps_prefilled_links(self):
        result = sync_applicability(self.product, [])
        self.assertEqual(result.deleted, 0)
        self.assertTrue(Applicability.objects.filter(pk=self.link.pk).exists())

    def test_empty_list_still_deletes_1c_links(self):
        sync_applicability(self.product, [m7_entry()])
        result = sync_applicability(self.product, [])
        self.assertEqual(result.deleted, 1)
        self.assertFalse(self.product.applicability.exists())

    def test_1c_takes_over_same_generation_and_link(self):
        result = sync_applicability(self.product, [m5_entry()])
        self.assertEqual(Generation.objects.count(), 1)
        generation = Generation.objects.get()
        self.assertEqual((generation.pk, str(generation.uuid_1C), generation.slug),
                         (self.generation.pk, m5_entry()["generation_id"], "i-restayling"))
        link = Applicability.objects.get()
        self.assertEqual((link.pk, str(link.uuid_1C), link.source),
                         (self.link.pk, m5_entry()["id"], Applicability.SOURCE_1C))
        self.assertEqual(result.deleted, 0)

    def test_1c_list_replaces_other_prefilled_links(self):
        sync_applicability(self.product, [m7_entry()])
        self.assertEqual(list(self.product.applicability.values_list("generation__car_model__name", "source")),
                         [("M7", Applicability.SOURCE_1C)])
