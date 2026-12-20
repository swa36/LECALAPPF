import json
import os
import subprocess
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock
from uuid import uuid4

from django.core.management import call_command
from django.test import TestCase, override_settings

from catalog.models import Category
from lekala_ppf.testing import force_admin_login


def _probe_output(video, audio):
    streams = [{"codec_type": "video", "codec_name": video}]
    if audio:
        streams.append({"codec_type": "audio", "codec_name": audio})
    return json.dumps({"streams": streams})


class PrepareCategoryVideosTests(TestCase):
    def setUp(self):
        self.media = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(override_settings(MEDIA_ROOT=str(self.media)))
        (self.media / "video").mkdir()
        self.codecs = {}  # имя файла → (видео, звук) для ответа ffprobe
        self.ffmpeg_fails = False

    def category(self, file):
        return Category.objects.create(uuid_1C=uuid4(), name=f"Раздел {uuid4()}", file=file)

    def mov(self, name, video="h264", audio="aac"):
        (self.media / "video" / name).write_bytes(b"mov")
        self.codecs[name] = (video, audio)
        self.category(f"media/video/{name}")

    def fake_run(self, args, **kwargs):
        if args[0] == "ffprobe":
            video, audio = self.codecs[Path(args[-1]).name]
            return subprocess.CompletedProcess(args, 0, stdout=_probe_output(video, audio))
        Path(args[-1]).write_bytes(b"mp4")
        if self.ffmpeg_fails:
            raise subprocess.CalledProcessError(1, args)
        return subprocess.CompletedProcess(args, 0)

    def run_command(self):
        out = StringIO()
        with mock.patch("catalog.videos.subprocess.run", side_effect=self.fake_run) as run:
            call_command("prepare_category_videos", stdout=out)
        ffmpeg_calls = [c.args[0] for c in run.call_args_list if c.args[0][0] == "ffmpeg"]
        return ffmpeg_calls, out.getvalue()

    def test_h264_aac_is_remuxed_without_reencoding(self):
        self.mov("lekala_far.mov")

        calls, out = self.run_command()

        args = calls[0]
        self.assertIn("copy", args)
        self.assertNotIn("libx264", args)
        self.assertIn("+faststart", args)
        self.assertEqual(Path(args[args.index("-i") + 1]), self.media / "video" / "lekala_far.mov")
        self.assertTrue((self.media / "video" / "lekala_far.mp4").is_file())
        self.assertFalse((self.media / "video" / "lekala_far.tmp.mp4").exists())
        self.assertIn("переупакован", out)
        self.assertIn("Готово: 1", out)

    def test_h264_without_sound_is_remuxed(self):
        self.mov("silent.mov", audio=None)

        calls, _ = self.run_command()

        self.assertIn("copy", calls[0])

    def test_hevc_from_iphone_is_transcoded_to_h264_aac(self):
        self.mov("iphone.mov", video="hevc")

        calls, out = self.run_command()

        args = calls[0]
        self.assertEqual(args[args.index("-c:v") + 1], "libx264")
        self.assertEqual(args[args.index("-c:a") + 1], "aac")
        self.assertEqual(args[args.index("-pix_fmt") + 1], "yuv420p")
        self.assertTrue((self.media / "video" / "iphone.mp4").is_file())
        self.assertIn("перекодирован", out)

    def test_other_audio_codec_is_transcoded(self):
        self.mov("pcm.mov", audio="pcm_s16le")

        calls, _ = self.run_command()

        self.assertIn("libx264", calls[0])

    def test_skips_ready_missing_and_mp4_files(self):
        self.mov("ready.mov")
        (self.media / "video" / "ready.mp4").write_bytes(b"mp4")
        (self.media / "video" / "own.mp4").write_bytes(b"mp4")
        self.category("media/video/own.mp4")
        self.category("media/video/missing.mov")
        self.category(None)

        calls, out = self.run_command()

        self.assertEqual(calls, [])
        self.assertIn("Готово: 0", out)
        self.assertIn("missing.mov", out)

    def test_mov_replaced_after_mp4_is_redone(self):
        self.mov("replaced.mov")
        mp4 = self.media / "video" / "replaced.mp4"
        mp4.write_bytes(b"old mp4")
        os.utime(mp4, (1_000_000, 1_000_000))  # .mp4 старше .mov

        calls, _ = self.run_command()

        self.assertEqual(len(calls), 1)
        self.assertEqual(mp4.read_bytes(), b"mp4")

    def test_failed_ffmpeg_keeps_old_mp4_and_removes_temporary_file(self):
        self.mov("broken.mov")
        mp4 = self.media / "video" / "broken.mp4"
        mp4.write_bytes(b"old mp4")
        os.utime(mp4, (1_000_000, 1_000_000))
        self.ffmpeg_fails = True

        with self.assertRaises(subprocess.CalledProcessError):
            self.run_command()

        self.assertEqual(mp4.read_bytes(), b"old mp4")
        self.assertFalse((self.media / "video" / "broken.tmp.mp4").exists())


class CategoryVideoTriggerTests(TestCase):
    def setUp(self):
        self.delay = self.enterContext(mock.patch("catalog.tasks.prepare_category_videos.delay"))

    def test_new_video_on_category_schedules_preparation(self):
        category = Category.objects.create(uuid_1C=uuid4(), name="Раздел")

        with self.captureOnCommitCallbacks(execute=True):
            category.file = "media/video/new.mov"
            category.save()

        self.delay.assert_called_once()

    def test_saving_category_without_video_change_does_nothing(self):
        category = Category.objects.create(uuid_1C=uuid4(), name="Раздел", file="media/video/a.mov")
        self.delay.reset_mock()

        with self.captureOnCommitCallbacks(execute=True):
            category.name = "Новое имя"  # так сохраняет категорию обмен с 1С
            category.save()

        self.delay.assert_not_called()


class PrepareCategoryVideosTaskTests(TestCase):
    def test_second_run_is_skipped_while_first_holds_the_lock(self):
        from catalog.tasks import prepare_category_videos

        with mock.patch("django.core.cache.cache.add", return_value=False), \
                mock.patch("catalog.videos.prepare_category_videos") as prepare:
            self.assertIsNone(prepare_category_videos())

        prepare.assert_not_called()


class CategoryAdminVideoUploadTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        self.media = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(override_settings(MEDIA_ROOT=str(self.media)))
        self.delay = self.enterContext(mock.patch("catalog.tasks.prepare_category_videos.delay"))
        admin_user = get_user_model().objects.create_superuser("admin", "a@example.com", "pass")
        force_admin_login(self.client, admin_user)
        self.category = Category.objects.create(uuid_1C=uuid4(), name="Лекала салона")

    def post(self, upload):
        from django.core.files.uploadedfile import SimpleUploadedFile

        data = {
            "uuid_1C": str(self.category.uuid_1C),
            "name": self.category.name,
            "show_on_site": "on",
            "video_instruction_url": "",
            "file": "",
            "documents-TOTAL_FORMS": "0",
            "documents-INITIAL_FORMS": "0",
            "documents-MIN_NUM_FORMS": "0",
            "documents-MAX_NUM_FORMS": "1000",
            "upload_video": SimpleUploadedFile(*upload),
        }
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(f"/admin/catalog/category/{self.category.pk}/change/", data)

    def test_uploaded_mov_is_saved_to_media_video_and_prepared(self):
        response = self.post(("Салон новый.mov", b"mov", "video/quicktime"))

        self.assertEqual(response.status_code, 302, getattr(response, "context", None) and
                         response.context["adminform"].form.errors)
        self.category.refresh_from_db()
        self.assertEqual(self.category.file, "media/video/salon-novyy.mov")
        self.assertEqual((self.media / self.category.file.removeprefix("media/")).read_bytes(), b"mov")
        self.delay.assert_called_once()

    def test_same_name_does_not_overwrite_other_video(self):
        (self.media / "video").mkdir()
        (self.media / "video" / "salon.mov").write_bytes(b"old")

        self.post(("salon.mov", b"new", "video/quicktime"))

        self.category.refresh_from_db()
        self.assertNotEqual(self.category.file, "media/video/salon.mov")
        self.assertEqual((self.media / "video" / "salon.mov").read_bytes(), b"old")

    def test_other_formats_are_rejected(self):
        response = self.post(("clip.avi", b"avi", "video/x-msvideo"))

        self.assertEqual(response.status_code, 200)
        self.assertIn("upload_video", response.context["adminform"].form.errors)
        self.delay.assert_not_called()


class CategoryAdminVideoChoiceTests(CategoryAdminVideoUploadTests.__base__):
    """Список видео строится от MEDIA_ROOT, а не от папки, из которой запущен процесс."""

    def setUp(self):
        from django.contrib.auth import get_user_model

        self.media = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(override_settings(MEDIA_ROOT=str(self.media)))
        self.enterContext(mock.patch("catalog.tasks.prepare_category_videos.delay"))
        (self.media / "video").mkdir()
        (self.media / "video" / "salon.mov").write_bytes(b"mov")
        (self.media / "video" / "salon.mp4").write_bytes(b"mp4")
        (self.media / "video" / "notes.txt").write_bytes(b"txt")
        elsewhere = self.enterContext(TemporaryDirectory())
        cwd = os.getcwd()
        os.chdir(elsewhere)
        self.addCleanup(os.chdir, cwd)
        force_admin_login(self.client, get_user_model().objects.create_superuser("admin", "a@example.com", "pass"))
        self.category = Category.objects.create(uuid_1C=uuid4(), name="Лекала салона", file="media/video/old.mov")

    def form(self):
        response = self.client.get(f"/admin/catalog/category/{self.category.pk}/change/")
        self.assertEqual(response.status_code, 200)
        return response.context["adminform"].form

    def test_choices_come_from_media_root(self):
        values = [value for value, _ in self.form().fields["file"].choices]
        self.assertEqual(values, ["", "media/video/old.mov", "media/video/salon.mov", "media/video/salon.mp4"])

    def test_picked_video_is_saved_in_stored_format(self):
        data = {
            "uuid_1C": str(self.category.uuid_1C), "name": self.category.name, "show_on_site": "on",
            "video_instruction_url": "", "file": "media/video/salon.mov",
            "documents-TOTAL_FORMS": "0", "documents-INITIAL_FORMS": "0",
            "documents-MIN_NUM_FORMS": "0", "documents-MAX_NUM_FORMS": "1000",
        }
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(f"/admin/catalog/category/{self.category.pk}/change/", data)
        self.assertEqual(response.status_code, 302)
        self.category.refresh_from_db()
        self.assertEqual(self.category.file, "media/video/salon.mov")

        data["file"] = ""
        self.client.post(f"/admin/catalog/category/{self.category.pk}/change/", data)
        self.category.refresh_from_db()
        self.assertIsNone(self.category.file)
