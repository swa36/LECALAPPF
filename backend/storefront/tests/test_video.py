from django.test import SimpleTestCase

from storefront.video import video_source


class VideoSourceTests(SimpleTestCase):
    def assertSource(self, url, kind, provider, src):
        self.assertEqual(video_source(url, "Видео"), {
            "kind": kind, "title": "Видео", "provider": provider, "url": url, "src": src,
        })

    def test_rutube_public_private_and_shorts(self):
        self.assertSource(
            "https://rutube.ru/video/fc3248ca03890261c46b7a94363d6f69/",
            "embed", "Rutube", "https://rutube.ru/play/embed/fc3248ca03890261c46b7a94363d6f69/",
        )
        self.assertSource(
            "https://rutube.ru/video/private/fc3248ca03890261c46b7a94363d6f69/?p=2OtMYfWKRD0bx8KatYT9xg",
            "embed", "Rutube",
            "https://rutube.ru/play/embed/fc3248ca03890261c46b7a94363d6f69/?p=2OtMYfWKRD0bx8KatYT9xg",
        )
        self.assertSource(
            "https://rutube.ru/shorts/a9415d6aac9aba3dd0233c16671b9149/",
            "embed", "Rutube", "https://rutube.ru/play/embed/a9415d6aac9aba3dd0233c16671b9149/",
        )

    def test_vk_video(self):
        self.assertSource(
            "https://vkvideo.ru/video155421552_456239372",
            "embed", "VK Видео", "https://vkvideo.ru/video_ext.php?oid=155421552&id=456239372&hd=2",
        )
        self.assertSource(
            "https://vk.com/video-22822305_456242110",
            "embed", "VK Видео", "https://vkvideo.ru/video_ext.php?oid=-22822305&id=456242110&hd=2",
        )
        self.assertSource(
            "https://vk.com/club1?z=video-1_2%2Fpl_cat_trends",
            "embed", "VK Видео", "https://vkvideo.ru/video_ext.php?oid=-1&id=2&hd=2",
        )

    def test_youtube_watch_short_link_and_shorts(self):
        src = "https://www.youtube-nocookie.com/embed/G8xaI99OW4Y"
        self.assertSource("https://www.youtube.com/shorts/G8xaI99OW4Y?feature=share", "embed", "YouTube", src)
        self.assertSource("https://www.youtube.com/watch?v=G8xaI99OW4Y&t=3", "embed", "YouTube", src)
        self.assertSource("https://youtu.be/G8xaI99OW4Y", "embed", "YouTube", src)

    def test_dzen_and_unknown_hosts_are_links(self):
        self.assertSource("https://dzen.ru/video/watch/676941de2711b2340f07ad43", "link", "Дзен", None)
        self.assertSource("https://disk.yandex.ru/i/hz1iBL5UD6IQOA", "link", "Яндекс Диск", None)
        self.assertSource("https://example.com/film", "link", "example.com", None)

    def test_garbage_is_ignored(self):
        for value in ("", "   ", "не ссылка", "ftp://example.com/film", "javascript:alert(1)"):
            with self.subTest(value=value):
                self.assertIsNone(video_source(value, "Видео"))

    def test_value_is_trimmed(self):
        self.assertEqual(video_source(" https://youtu.be/G8xaI99OW4Y\t", "Видео")["url"], "https://youtu.be/G8xaI99OW4Y")

    def test_addresses_from_embed_code(self):
        self.assertSource(
            "https://vk.com/video_ext.php?oid=-12&id=34&hash=ab12",
            "embed", "VK Видео", "https://vkvideo.ru/video_ext.php?oid=-12&id=34&hd=2&hash=ab12",
        )
        self.assertSource("https://vk.com/video_ext.php?oid=x&id=34", "link", "VK Видео", None)
        self.assertSource(
            "https://www.youtube-nocookie.com/embed/G8xaI99OW4Y",
            "embed", "YouTube", "https://www.youtube-nocookie.com/embed/G8xaI99OW4Y",
        )
