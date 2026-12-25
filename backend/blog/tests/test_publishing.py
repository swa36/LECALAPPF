from unittest.mock import patch

from blog import publishing
from blog.models import Article
from storefront.tests import factories

from .base import TEXT, CatalogCase, product_block


class PublishingTests(CatalogCase):
    def test_edits_stay_hidden_until_published(self):
        live = self.publish()
        edited = publishing.save_draft(live.pk, {"title": "Правка"}, live.revision, self.editor)
        self.assertEqual(edited.title, "Статья")
        published = self.publish(edited)
        self.assertEqual(published.title, "Правка")
        self.assertEqual(published.slug, live.slug)
        self.assertEqual(published.published_at, live.published_at)
        self.assertGreater(published.modified_at, live.modified_at)

    def test_revision(self):
        draft = self.make_article()
        live = self.publish(draft)
        with self.assertRaises(publishing.RevisionConflict):
            self.publish(draft)
        edited = publishing.save_draft(live.pk, {"title": "Правка"}, live.revision, self.editor)
        # Ответ потерялся, браузер отправил то же самое со старым номером.
        again = publishing.save_draft(live.pk, {"title": "Правка"}, live.revision, self.editor)
        self.assertEqual(edited.revision, again.revision)
        with self.assertRaises(publishing.RevisionConflict):
            publishing.save_draft(live.pk, {"title": "Другая"}, live.revision, self.editor)

    def test_slug(self):
        self.assertEqual(self.publish(title="Как клеить кромку").slug, "kak-kleit-kromku")
        self.assertEqual(self.publish(title="Как клеить кромку").slug, "kak-kleit-kromku-2")
        for title in ("Editor", "Editor!", "Эдитор"):
            with self.subTest(title=title):
                self.assertRegex(self.publish(title=title).slug, r"^statya-editor(-\d)?$")
        article = self.publish(title="!!!")
        self.assertEqual(article.slug, f"statya-{article.pk}")

    def test_deleted_links_do_not_break_publishing(self):
        product = factories.product("Удалят", self.edge_any)
        draft = self.make_article(
            products=[product.pk], categories=[self.edge_any.pk], blocks=[TEXT, product_block(product)],
        )
        product.delete()
        self.any_edge.delete()
        self.edge_any.delete()
        live = self.publish(draft)
        self.assertFalse(live.categories.exists())
        self.assertFalse(live.items.exists())
        self.assertEqual(live.blocks, [TEXT])

    def test_items_are_rebuilt(self):
        live = self.publish(
            products=[self.linked.pk], blocks=[TEXT, product_block(self.linked), product_block(self.lada)],
        )
        self.assertEqual(live.items.count(), 2)
        self.assertTrue(live.items.get(pinned=True).in_text)
        draft = publishing.save_draft(live.pk, {"blocks": [TEXT]}, live.revision, self.editor)
        self.assertEqual(draft.items.count(), 2)
        row = self.publish(draft).items.get()
        self.assertTrue(row.pinned)
        self.assertFalse(row.in_text)

    def test_what_is_required(self):
        draft = self.make_article(title="", cover=None, blocks=[])
        with self.assertRaises(publishing.DraftError) as error:
            self.publish(draft)
        self.assertEqual(set(error.exception.errors), {"title", "cover", "blocks"})
        with patch.object(publishing, "MAX_ITEMS", 1), self.assertRaises(publishing.DraftError) as error:
            self.publish(products=[self.linked.pk], blocks=[TEXT, product_block(self.lada)])
        self.assertEqual(set(error.exception.errors), {"products"})

    def test_unpublish_keeps_address(self):
        live = self.publish()
        hidden = publishing.unpublish(live.pk, live.revision, self.editor)
        self.assertFalse(Article.objects.published().exists())
        with self.assertRaises(publishing.DraftError):
            publishing.delete_draft(hidden.pk, hidden.revision)
        self.assertEqual(self.publish(hidden).slug, live.slug)
