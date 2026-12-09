from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock
from uuid import uuid4

from django.core.management import call_command
from django.test import TestCase, override_settings

from catalog.models import Category


class PrepareCategoryVideosTests(TestCase):
    def setUp(self):
        self.media = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(override_settings(MEDIA_ROOT=str(self.media)))
        (self.media / "video").mkdir()

    def category(self, file):
        return Category.objects.create(uuid_1C=uuid4(), name=f"Раздел {uuid4()}", file=file)

    def run_command(self):
        out = StringIO()
        with mock.patch("catalog.management.commands.prepare_category_videos.subprocess.run") as run:
            run.side_effect = lambda args, **kwargs: Path(args[-1]).write_bytes(b"mp4")
            call_command("prepare_category_videos", stdout=out)
        return run, out.getvalue()

    def test_remuxes_mov_next_to_it_without_reencoding(self):
        (self.media / "video" / "lekala_far.mov").write_bytes(b"mov")
        self.category("media/video/lekala_far.mov")

        run, out = self.run_command()

        args = run.call_args.args[0]
        self.assertEqual(args[0], "ffmpeg")
        self.assertIn("copy", args)
        self.assertIn("+faststart", args)
        self.assertEqual(Path(args[args.index("-i") + 1]), self.media / "video" / "lekala_far.mov")
        self.assertEqual(Path(args[-1]), self.media / "video" / "lekala_far.mp4")
        self.assertTrue((self.media / "video" / "lekala_far.mp4").is_file())
        self.assertIn("Готово: 1", out)

    def test_skips_ready_missing_and_mp4_files(self):
        (self.media / "video" / "ready.mov").write_bytes(b"mov")
        (self.media / "video" / "ready.mp4").write_bytes(b"mp4")
        (self.media / "video" / "own.mp4").write_bytes(b"mp4")
        self.category("media/video/ready.mov")
        self.category("media/video/own.mp4")
        self.category("media/video/missing.mov")
        self.category(None)

        run, out = self.run_command()

        run.assert_not_called()
        self.assertIn("Готово: 0", out)
        self.assertIn("missing.mov", out)
