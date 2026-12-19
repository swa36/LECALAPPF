import io
import os
import tempfile
import uuid

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from openpyxl import load_workbook

from catalog.models import Category, Product, Zone
from vehicles.avito_catalog import Matcher, load_catalog
from vehicles.models import Applicability, CarModel, Generation, Make
from vehicles.sync import sync_applicability
from vehicles.tests.fixtures import m5_entry

CATALOG = """<?xml version="1.0" ?>
<Catalog>
  <Make id="1" name="Toyota">
    <Model id="10" name="Camry">
      <Generation id="101" name="XV70 (2017—2021)">
        <Modification id="9001" name="2.5 AT"><Make id="1">Toyota</Make><Model id="10">Camry</Model>
          <Generation id="101">XV70 (2017—2021)</Generation></Modification>
      </Generation>
      <Generation id="102" name="XV70 рестайлинг (2020—2026)"/>
      <Generation id="103" name="XV50 рестайлинг 2 (2017—2018)"/>
      <Generation id="104" name="XV80 (2024—2026)"/>
    </Model>
    <Model id="11" name="Land Cruiser">
      <Generation id="111" name="200 (2007—2012)"/>
      <Generation id="112" name="200 рестайлинг (2012—2015)"/>
      <Generation id="113" name="300 (2021—2026)"/>
    </Model>
    <Model id="12" name="Land Cruiser Prado">
      <Generation id="121" name="250 (2023—2026)"/>
    </Model>
  </Make>
  <Make id="2" name="BMW">
    <Model id="20" name="3 серия">
      <Generation id="201" name="G20/G21 (2018—2023)"/>
    </Model>
    <Model id="21" name="2 серия"><Generation id="211" name="G42 (2021—2026)"/></Model>
    <Model id="22" name="2 серия Gran Coupe"><Generation id="221" name="F44 (2019—2026)"/></Model>
  </Make>
  <Make id="3" name="Mercedes-Benz">
    <Model id="30" name="GLA-класс">
      <Generation id="301" name="H247 (2019—2023)"/>
    </Model>
  </Make>
  <Make id="4" name="ВАЗ (LADA)">
    <Model id="40" name="Vesta">
      <Generation id="401" name="I (2015—2022)"/>
      <Generation id="402" name="I рестайлинг (2022—2026)"/>
    </Model>
  </Make>
  <Make id="6" name="Mercedes-Benz">
    <Model id="60" name="C-класс">
      <Generation id="601" name="W202/S202 (1993—1997)"/>
      <Generation id="602" name="W203/S203/CL203 (2000—2004)"/>
      <Generation id="603" name="W204/S204 (2006—2011)"/>
      <Generation id="604" name="W204/S204/С204 рестайлинг (2011—2015)"/>
      <Generation id="605" name="W205/S205/C205/A205 (2014—2018)"/>
      <Generation id="606" name="W205/S205/C205/A205 рестайлинг (2018—2023)"/>
      <Generation id="607" name="W206/S206 (2021—2026)"/>
    </Model>
  </Make>
  <Make id="7" name="BYD"><Model id="70" name="Han DM"><Generation id="701" name="I (2020—2025)"/></Model></Make>
  <Make id="8" name="Fang Cheng Bao"><Model id="80" name="Leopard 8"><Generation id="801" name="I (2024—2026)"/></Model></Make>
  <Make id="9" name="Land Rover">
    <Model id="90" name="Range Rover Velar">
      <Generation id="901" name="I (2017—2025)"/>
      <Generation id="902" name="I рестайлинг (2023—2026)"/>
    </Model>
  </Make>
  <Make id="10" name="Hyundai">
    <Model id="100" name="Palisade">
      <Generation id="1001" name="I (2018—2022)"/>
      <Generation id="1002" name="I рестайлинг (2022—2025)"/>
    </Model>
  </Make>
  <Make id="5" name="AITO">
    <Model id="17351851" name="M5">
      <Generation id="22527119" name="I рестайлинг (2024—2026)"/>
    </Model>
  </Make>
</Catalog>
"""


def catalog():
    return load_catalog(io.BytesIO(CATALOG.encode()))


def gens(matches):
    return sorted(m.generation.label for m in matches)


class MatcherTest(SimpleTestCase):
    def setUp(self):
        self.matcher = Matcher(catalog())

    def test_catalog_tree_ignores_nested_modification_tags(self):
        makes = catalog()
        self.assertEqual(len(makes["toyota"].models), 3)
        camry = makes["toyota"].models["camry"]
        self.assertEqual([g.avito_id for g in camry.generations], ["101", "102", "103", "104"])
        self.assertEqual((camry.generations[1].base, camry.generations[1].restyling), ("XV70", True))

    def test_closed_years_take_generations_started_inside(self):
        matches, _ = self.matcher.match("Плёнка для порогов Toyota Camry (2017-2024)", "TOYOTA")
        self.assertEqual(gens(matches), ["XV70", "XV70 рестайлинг"])

    def test_open_years_take_generation_and_its_restylings(self):
        matches, _ = self.matcher.match("Плёнка для фар Toyota Camry (XV70) (2017-)", "TOYOTA")
        self.assertEqual(gens(matches), ["XV70", "XV70 рестайлинг"])

    def test_fl_takes_only_restyling(self):
        matches, _ = self.matcher.match("Плёнка для фар Toyota Camry (FL 2020-)", "TOYOTA")
        self.assertEqual(gens(matches), ["XV70 рестайлинг"])

    def test_generation_code_after_model_without_years(self):
        matches, _ = self.matcher.match("Плёнка для зеркал Toyota Land Cruiser 200", "TOYOTA")
        self.assertEqual(gens(matches), ["200", "200 рестайлинг"])

    def test_longest_model_and_lc_abbreviation(self):
        matches, _ = self.matcher.match("Защитное стекло мультимедиа Toyota LC Prado 250 (2023-)", "TOYOTA")
        self.assertEqual([(m.model.name, m.generation.label) for m in matches], [("Land Cruiser Prado", "250")])

    def test_series_class_rewrites_and_slash_codes(self):
        bmw, _ = self.matcher.match("Плёнка для лючка BMW 3-series (G20) (2018-2023)", "BMW")
        self.assertEqual(gens(bmw), ["G20/G21"])
        mercedes, _ = self.matcher.match("Плёнка для стоек Mercedes-Benz GLA (H247) (2019-)", "MERCEDES-BENZ")
        self.assertEqual([m.model.name for m in mercedes], ["GLA-класс"])

    def test_make_alias(self):
        matches, _ = self.matcher.match("Плёнка для оклейки фар LADA Vesta (I) (FL 2022-)", "LADA")
        self.assertEqual([(m.make.name, m.generation.label) for m in matches], [("ВАЗ (LADA)", "I рестайлинг")])

    def test_roman_generation_counted_when_avito_uses_body_codes(self):
        matches, _ = self.matcher.match("Плёнка для зеркал заднего вида Mercedes-Benz C-сlass (IV)", "MERCEDES-BENZ")
        self.assertEqual(gens(matches), ["W205/S205/C205/A205", "W205/S205/C205/A205 рестайлинг"])

    def test_model_under_other_make(self):
        matches, _ = self.matcher.match("Плёнка для оклейки фар BYD Leopard 8 (I) (2024-)", "BYD")
        self.assertEqual([(m.make.name, m.model.name, m.generation.label) for m in matches],
                         [("Fang Cheng Bao", "Leopard 8", "I")])

    def test_body_code_found_in_sibling_model(self):
        matches, _ = self.matcher.match("Бронеплёнка на камеры BMW 2-series (F44)", "BMW")
        self.assertEqual([(m.model.name, m.generation.label) for m in matches], [("2 серия Gran Coupe", "F44")])

    def test_typo_bare_years_and_make_without_folder(self):
        matches, _ = self.matcher.match("Плёнка мультимедиа Hyundai Palisad 2018-2022", None)
        self.assertEqual([(m.model.name, m.generation.label) for m in matches], [("Palisade", "I")])

    def test_single_generation_model_without_years(self):
        matches, _ = self.matcher.match("Плёнка погрузки заднего бампера Land Rover RR Velar", "LAND ROVER")
        self.assertEqual(gens(matches), ["I", "I рестайлинг"])

    def test_code_contradicting_years_gives_way(self):
        matches, _ = self.matcher.match("Плёнка для фар BYD Han (II) (2020-)", "BYD")
        self.assertEqual([(m.model.name, m.generation.label) for m in matches], [("Han DM", "I")])

    def test_same_car_as_1c_takes_1c_choice(self):
        self.matcher.learn("Плёнка для фар Toyota Camry (2017-2024)", "TOYOTA", ["101"])
        matches, _ = self.matcher.match("Плёнка для салона Toyota Camry (2017-2024) в.2", "TOYOTA")
        self.assertEqual(gens(matches), ["XV70"])

    def test_reasons_when_not_found(self):
        self.assertEqual(self.matcher.match("Плёнка AmberAuto A5 (2024-)", "AMBERAUTO")[1],
                         "марки «AMBERAUTO» нет в каталоге Авито")
        self.assertEqual(self.matcher.match("Плёнка Toyota Corolla (2019-)", "TOYOTA")[1],
                         "модель не найдена в каталоге Авито")
        self.assertEqual(self.matcher.match("Бронепленка на датчики парковки автомобилей TOYOTA", "TOYOTA")[1],
                         "модель не найдена в каталоге Авито")
        self.assertEqual(self.matcher.match("Плёнка Toyota Camry", "TOYOTA")[1],
                         "в наименовании нет годов и поколения")


class PrefillCommandTest(TestCase):
    def setUp(self):
        handle, self.catalog_path = tempfile.mkstemp(suffix=".xml")
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(CATALOG)
        self.report = self.catalog_path.replace(".xml", ".xlsx")
        ready = Category.objects.create(uuid_1C=uuid.uuid4(), name="Готовые лекала для оклейки")
        headlights = Category.objects.create(uuid_1C=uuid.uuid4(), name="Лекала для фар/фонарей автомобиля",
                                             parent=ready)
        self.toyota = Category.objects.create(uuid_1C=uuid.uuid4(), name="TOYOTA", parent=headlights)
        glass = Category.objects.create(uuid_1C=uuid.uuid4(), name="Защитное стекло экранов мультимедиа")
        self.glass_toyota = Category.objects.create(uuid_1C=uuid.uuid4(), name="TOYOTA", parent=glass)
        self.camry = self.product("C1", "Плёнка для оклейки фар Toyota Camry (2017-2024)", self.toyota)
        self.prado = self.product("P1", "Защитное стекло мультимедиа Toyota LC Prado 250 (2023-)", self.glass_toyota)
        self.unknown = self.product("U1", "Плёнка для оклейки фар Toyota Corolla (2019-)", self.toyota)
        self.from_1c = self.product("M5", "Плёнка AITO M5", self.toyota)
        sync_applicability(self.from_1c, [m5_entry()])

    def tearDown(self):
        for path in (self.catalog_path, self.report):
            if os.path.exists(path):
                os.remove(path)

    @staticmethod
    def product(code, name, category):
        return Product.objects.create(uuid_1C=uuid.uuid4(), article_1C=code, code_1C=code, data_version="1",
                                      name=name, description="", category=category)

    def run_command(self, *flags):
        out = io.StringIO()
        call_command("prefill_vehicles", "--catalog", self.catalog_path, "--report", self.report, *flags, stdout=out)
        return out.getvalue()

    def test_dry_run_writes_report_only(self):
        output = self.run_command()
        self.assertIn("ПРОБНЫЙ ПРОГОН", output)
        self.assertEqual(Applicability.objects.filter(source=Applicability.SOURCE_AVITO).count(), 0)
        self.assertEqual(Zone.objects.count(), 0)
        book = load_workbook(self.report)
        found = [row[:5] for row in book["Подобрано"].iter_rows(min_row=2, values_only=True)]
        self.assertIn(("C1", "Плёнка для оклейки фар Toyota Camry (2017-2024)", "Toyota", "Camry", "XV70"), found)
        missing = [row[0] for row in book["Не подобрано"].iter_rows(min_row=2, values_only=True)]
        self.assertEqual(missing, ["U1"])

    def test_execute_links_products_and_sets_zones(self):
        self.run_command("--execute")
        self.assertEqual(sorted(self.camry.applicability.values_list("generation__name", flat=True)),
                         ["XV70", "XV70 рестайлинг"])
        link = self.camry.applicability.first()
        self.assertEqual((link.source, link.site_name), (Applicability.SOURCE_AVITO, self.camry.name))
        self.assertEqual(Generation.objects.get(avito_id="101").years, "2017-2021")
        self.assertEqual(Make.objects.filter(avito_id="1").count(), 1)
        self.assertEqual(CarModel.objects.get(avito_id="12").name, "Land Cruiser Prado")
        self.assertEqual(list(self.camry.zones.values_list("name", flat=True)), ["Фары и фонари"])
        self.assertEqual(list(self.prado.zones.values_list("name", flat=True)),
                         ["Экраны мультимедиа и приборные панели"])
        # товар с машинами из 1С не тронут
        self.assertEqual(list(self.from_1c.applicability.values_list("source", flat=True)),
                         [Applicability.SOURCE_1C])

    def test_execute_twice_changes_nothing(self):
        self.run_command("--execute")
        links = set(Applicability.objects.values_list("pk", flat=True))
        output = self.run_command("--execute")
        self.assertIn("связок создано 0, удалено 0", output)
        self.assertEqual(set(Applicability.objects.values_list("pk", flat=True)), links)
        self.assertEqual(Zone.objects.count(), 2)

    def test_same_car_follows_1c_choice(self):
        camry_1c = self.product("C2", "Плёнка для салона Toyota Camry (2017-2024)", self.toyota)
        sync_applicability(camry_1c, [m5_entry(
            id="77777777-0000-0000-0000-000000000003", generation_id="77777777-0000-0000-0000-000000000004",
            avito_make_id="1", avito_model_id="10", avito_generation_id="101", make="Toyota", model="Camry",
            generation="XV70", year_from=2017, year_to=2021, in_production=False, years="2017-2021")])
        self.run_command("--execute")
        self.assertEqual(list(self.camry.applicability.values_list("generation__avito_id", flat=True)), ["101"])

    def test_1c_later_takes_over_prefilled_link(self):
        self.run_command("--execute")
        entry = m5_entry(id="77777777-0000-0000-0000-000000000001",
                         generation_id="77777777-0000-0000-0000-000000000002",
                         avito_make_id="1", avito_model_id="10", avito_generation_id="102",
                         make="Toyota", model="Camry", generation="XV70 рестайлинг",
                         year_from=2020, year_to=2026, in_production=False, years="2020-2026")
        sync_applicability(self.camry, [entry])
        self.assertEqual(list(self.camry.applicability.values_list("generation__avito_id", "source")),
                         [("102", Applicability.SOURCE_1C)])
        self.assertEqual(Generation.objects.filter(avito_id="102").count(), 1)
