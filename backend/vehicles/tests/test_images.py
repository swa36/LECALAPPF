import base64
import io
import shutil
import tempfile
from unittest.mock import Mock, patch

from django.test import TestCase, override_settings
from PIL import Image

from catalog.models import Images
from catalog.tests import ONE_PX_PNG, fake_response
from src.lekala_class.class_1C.ExChange1C import ExChange1C
from vehicles.images import sync_owner_images
from vehicles.models import Applicability
from vehicles.sync import sync_applicability
from vehicles.tests.fixtures import M5_LINK, m5_entry, make_product

FILE_A = "33333333-0000-0000-0000-00000000000a"
FILE_B = "33333333-0000-0000-0000-00000000000b"


def descriptors(order_a=1, order_b=2, version_a="a1"):
    return [
        {"id": FILE_A, "is_main": order_a == 1, "order": order_a, "version": version_a},
        {"id": FILE_B, "is_main": order_b == 1, "order": order_b, "version": "b1"},
    ]


def full(desc):
    return [dict(d, data_base64=ONE_PX_PNG) for d in desc]


class OwnerImagesTest(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media)
        self.override.enable()
        self.product = make_product()
        sync_applicability(self.product, [m5_entry()])
        self.link = Applicability.objects.get(uuid_1C=M5_LINK)

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media, ignore_errors=True)

    def test_downloads_and_converts_to_webp(self):
        changed = sync_owner_images(self.link, descriptors(), lambda: full(descriptors()))
        self.assertTrue(changed)
        images = list(self.link.images.all())
        self.assertEqual([str(i.file_uuid) for i in images], [FILE_A, FILE_B])
        self.assertTrue(images[0].is_main)
        self.assertTrue(images[0].image.name.endswith(".webp"))
        with images[0].image.open("rb") as file:
            self.assertEqual(Image.open(io.BytesIO(file.read())).format, "WEBP")

    def test_same_signature_does_not_fetch(self):
        sync_owner_images(self.link, descriptors(), lambda: full(descriptors()))
        fetch = Mock()
        self.assertFalse(sync_owner_images(self.link, descriptors(), fetch))
        fetch.assert_not_called()

    def test_new_version_refetches(self):
        sync_owner_images(self.link, descriptors(), lambda: full(descriptors()))
        fetch = Mock(return_value=full(descriptors(version_a="a2")))
        self.assertTrue(sync_owner_images(self.link, descriptors(version_a="a2"), fetch))
        fetch.assert_called_once()
        self.assertEqual(self.link.images.get(file_uuid=FILE_A).version, "a2")

    def test_real_1c_shape_file_uuid_and_sha256(self):
        """1С отдаёт у фото только file_uuid, version — SHA-256 (64 символа)."""
        real = [{"file_uuid": d["id"], "is_main": d["is_main"], "order": d["order"], "version": "f" * 64}
                for d in descriptors()]
        self.assertTrue(sync_owner_images(self.link, real, lambda: full(real)))
        self.assertEqual([str(i.file_uuid) for i in self.link.images.all()], [FILE_A, FILE_B])
        fetch = Mock()
        self.assertFalse(sync_owner_images(self.link, real, fetch))
        fetch.assert_not_called()

    def test_reorder_without_download(self):
        sync_owner_images(self.link, descriptors(), lambda: full(descriptors()))
        fetch = Mock()
        sync_owner_images(self.link, descriptors(order_a=2, order_b=1), fetch)
        fetch.assert_not_called()
        first = self.link.images.first()
        self.assertEqual((str(first.file_uuid), first.is_main), (FILE_B, True))

    def test_empty_descriptors_remove_all(self):
        sync_owner_images(self.link, descriptors(), lambda: full(descriptors()))
        sync_owner_images(self.link, [], Mock())
        self.assertEqual(self.link.images.count(), 0)

    def test_product_images_untouched(self):
        image = Images.objects.create(product=self.product, filename="main.jpg", main=True, image="img/x/main.jpg")
        sync_owner_images(self.link, descriptors(), lambda: full(descriptors()))
        self.assertEqual(list(self.product.images.values_list("pk", "image")), [(image.pk, "img/x/main.jpg")])

    def test_generation_owner(self):
        generation = self.link.generation
        desc = [{"id": FILE_A, "is_main": True, "order": 1, "version": "g1"}]
        sync_owner_images(generation, desc, lambda: full(desc))
        self.assertEqual(generation.images.count(), 1)


class ClientImagesTest(TestCase):
    @patch("src.lekala_class.class_1C.ExChange1C.requests.Session.request")
    def test_client_sends_applicability_param(self, request):
        request.return_value = fake_response({"images": [{"id": FILE_A, "data_base64": ONE_PX_PNG}]})
        images = ExChange1C().get_applicability_images("p-uuid", M5_LINK)
        self.assertEqual(images[0]["id"], FILE_A)
        kwargs = request.call_args.kwargs
        self.assertTrue(kwargs["url"].endswith("product-images/p-uuid"))
        self.assertEqual(kwargs["params"], {"applicability": M5_LINK})

    @patch("src.lekala_class.class_1C.ExChange1C.requests.Session.request")
    def test_client_generation_images(self, request):
        request.return_value = fake_response({"images": []})
        self.assertEqual(ExChange1C().get_generation_images("g-uuid"), [])
        self.assertTrue(request.call_args.kwargs["url"].endswith("generation-images/g-uuid"))
