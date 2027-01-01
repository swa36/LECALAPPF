import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from django.core.cache import cache
from django.test import TestCase, override_settings
from lxml import etree

from catalog.models import NameAdditionalAttributes, Zone
from storefront.feeds import GOOGLE_NS, GOOGLE_PRODUCT_CATEGORY, build_site_feeds, feed_file, normalize_mpn, plain_text
from storefront.tasks import rebuild_site_feeds
from storefront.tests.factories import MediaMixin, category, link, product

SITE = "https://lekalappf.ru"
G = f"{{{GOOGLE_NS}}}"


class FeedTestMixin(MediaMixin):
    def setUp(self):
        super().setUp()
        base = self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(BASE_DIR=Path(base), SITE_URL=SITE + "/"))
        cache.clear()

    def build(self):
        build_site_feeds()
        return (
            etree.parse(str(feed_file("yandex"))).getroot(),
            etree.parse(str(feed_file("google"))).getroot(),
        )


class SiteFeedContentTests(FeedTestMixin, TestCase):
    def test_offers_are_site_pages_with_price_and_photo(self):
        root = category("Kits")
        lamps = category("Lamps", parent=root)
        hidden = category("Hidden", parent=root, show=False)
        screen = product("Screen", lamps, price=990, images=2)
        screen.article_1C = "GCS821 F"
        screen.save(update_fields=["article_1C"])
        material = NameAdditionalAttributes.objects.create(uuid_1C=uuid4(), name_attribute="Материал", show_on_site=True)
        internal = NameAdditionalAttributes.objects.create(uuid_1C=uuid4(), name_attribute="Скрытый", show_on_site=False)
        screen.additional_attributes.create(attribute_name=material, value_attribute="Полиуретан 180 мкм")
        screen.additional_attributes.create(attribute_name=internal, value_attribute="Не показывать")
        door_pillars = Zone.objects.create(uuid_1C=uuid4(), slug="stoyki-dverey", name="Стойки дверей", order=1)
        screen.zones.add(door_pillars)
        mirrors = product("Mirrors", lamps, price=1500, images=1)
        mirrors.article_1C = ""
        mirrors.save(update_fields=["article_1C"])
        first = link(mirrors, site_name="Mirrors AITO M5")
        second = link(mirrors, make="Chery", model="Tiggo 7", site_name="Mirrors Chery Tiggo 7")
        product("No price", lamps, price=0, images=1)
        product("No photo", lamps, price=500)
        product("Archived", lamps, archive=True, images=1)
        product("Hidden", hidden, images=1)

        yandex, google = self.build()

        offers = {offer.get("id"): offer for offer in yandex.iter("offer")}
        self.assertEqual(set(offers), {f"P{screen.pk}", f"L{first.pk}", f"L{second.pk}"})
        item = offers[f"P{screen.pk}"]
        self.assertEqual(item.get("available"), "true")
        self.assertEqual(item.findtext("url"), f"{SITE}/product/{screen.slug}/")
        self.assertEqual(item.findtext("price"), "990")
        self.assertEqual(item.findtext("currencyId"), "RUR")
        self.assertEqual(item.findtext("categoryId"), str(lamps.pk))
        self.assertEqual(item.findtext("pickup"), "true")
        self.assertEqual(item.findtext("weight"), "0.5")
        self.assertEqual(item.findtext("dimensions"), "60/10/10")
        self.assertEqual(item.findtext("vendor"), "LekalaPPF")
        self.assertEqual(item.findtext("vendorCode"), "GCS821 F")
        self.assertEqual(
            {param.get("name"): param.text for param in item.findall("param")},
            {"Материал": "Полиуретан 180 мкм"},
        )
        pictures = [picture.text for picture in item.findall("picture")]
        self.assertEqual(len(pictures), 2)
        self.assertTrue(all(url.startswith(f"{SITE}/media/") for url in pictures))

        chery = offers[f"L{second.pk}"]
        self.assertEqual(chery.findtext("name"), "Mirrors Chery Tiggo 7")
        self.assertTrue(chery.findtext("url").startswith(f"{SITE}/cars/chery/tiggo-7/"))
        self.assertEqual(
            {param.get("name"): param.text for param in chery.findall("param")},
            {"Марка": "Chery", "Модель": "Tiggo 7", "Поколение": "I 2023-"},
        )
        self.assertEqual(
            [(c.get("id"), c.get("parentId"), c.text) for c in yandex.iter("category")],
            [(str(root.pk), None, "Kits"), (str(lamps.pk), str(root.pk), "Lamps")],
        )
        self.assertEqual(yandex.findtext("shop/url"), f"{SITE}/")
        pickup_option = yandex.find("shop/pickup-options/option")
        self.assertIsNotNone(pickup_option)
        self.assertEqual(pickup_option.get("cost"), "0")

        items = {item.findtext(G + "id"): item for item in google.iter("item")}
        self.assertEqual(set(items), set(offers))
        entry = items[f"P{screen.pk}"]
        self.assertEqual(entry.findtext(G + "link"), f"{SITE}/product/{screen.slug}/")
        self.assertEqual(entry.findtext(G + "price"), "990.00 RUB")
        self.assertEqual(entry.findtext(G + "availability"), "in_stock")
        self.assertEqual(entry.findtext(G + "condition"), "new")
        self.assertEqual(entry.findtext(G + "mpn"), "GCS821-F")
        self.assertIsNone(entry.find(G + "identifier_exists"))
        self.assertEqual(entry.findtext(G + "google_product_category"), GOOGLE_PRODUCT_CATEGORY)
        self.assertEqual(entry.findtext(G + "product_type"), "Kits > Lamps")
        self.assertEqual(entry.findtext(G + "custom_label_0"), "Kits")
        self.assertIn("Тип запчасти: Стойки дверей (защитная плёнка)", entry.findtext(G + "description"))
        self.assertIn("Материал: Полиуретан 180 мкм", entry.findtext(G + "description"))
        self.assertNotIn("Не показывать", entry.findtext(G + "description"))
        self.assertEqual(entry.findtext(G + "image_link"), pictures[0])
        self.assertEqual([image.text for image in entry.findall(G + "additional_image_link")], pictures[1:])

        # Без артикула (MPN) оставляем identifier_exists=no.
        no_mpn = items[f"L{first.pk}"]
        self.assertIsNone(no_mpn.find(G + "mpn"))
        self.assertEqual(no_mpn.findtext(G + "identifier_exists"), "no")

    def test_only_canonical_generation_is_emitted_for_shared_model_link(self):
        lamps = category("Lamps")
        kit = product("Kit", lamps, images=1)
        early = link(kit, generation="I", year_from=2019, year_to=2022, in_production=False, site_name="Kit AITO M5")
        link(kit, generation="I FL", year_from=2023, site_name="Kit AITO M5")
        other_model = link(kit, model="M7", generation="I", year_from=2023, site_name="Kit AITO M5")

        yandex, google = self.build()

        names = {offer.get("id"): offer.findtext("name") for offer in yandex.iter("offer")}
        self.assertEqual(names, {
            f"L{early.pk}": "Kit AITO M5 — AITO M5 I 2019-2022",
            f"L{other_model.pk}": "Kit AITO M5 — AITO M7 I 2023-",
        })
        self.assertEqual({item.findtext(G + "id") for item in google.iter("item")}, set(names))

    def test_plain_text_drops_markup(self):
        self.assertEqual(plain_text("<p>Плёнка&nbsp;180 мкм</p>\n\n\n\n<b>TopCoat</b>  слой"),
                         "Плёнка 180 мкм\n\nTopCoat слой")

    def test_normalize_mpn(self):
        self.assertEqual(normalize_mpn(" GCS821  F "), "GCS821-F")
        self.assertEqual(normalize_mpn("   "), "")


class SiteFeedViewTests(FeedTestMixin, TestCase):
    def test_serves_feed_and_enqueues_async_rebuild_when_stale(self):
        product("Screen", category("Lamps"), images=1)

        response = self.client.get("/feeds/yandex.xml")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/xml; charset=utf-8")
        self.assertIn(b"<yml_catalog", b"".join(response.streaming_content))

        with patch("storefront.views_feeds.rebuild_site_feeds.delay") as enqueue, \
             patch("storefront.views_feeds.build_site_feeds") as sync_build:
            response = self.client.get("/feeds/google.xml")
            response.close()
            enqueue.assert_not_called()
            sync_build.assert_not_called()
            path = feed_file("google")
            os.utime(path, (0, 0))
            stale_response = self.client.get("/feeds/google.xml")
            self.assertEqual(stale_response.status_code, 200)
            stale_response.close()
            enqueue.assert_called_once()
            sync_build.assert_not_called()

    def test_celery_task_rebuilds_feeds(self):
        product("Screen", category("Lamps"), images=1)
        count = rebuild_site_feeds()
        self.assertEqual(count, 1)
        self.assertTrue(feed_file("yandex").exists())
        self.assertTrue(feed_file("google").exists())

    def test_unknown_feed_404(self):
        self.assertEqual(self.client.get("/feeds/ozon.xml").status_code, 404)
