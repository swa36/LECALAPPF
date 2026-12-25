from django.test import SimpleTestCase, override_settings

from blog.blocks import BlocksError, article_video, clean_blocks, product_ids


def block(kind, **data):
    return {"id": "x", "type": kind, "data": data}


def clean(kind, images=(), **data):
    result = clean_blocks([block(kind, **data)], set(images))
    return result[0]["data"] if result else None


def text(html):
    return clean("paragraph", text=html)["text"]


@override_settings(SITE_URL="https://shop.example")
class CleanBlocksTests(SimpleTestCase):
    def test_unknown_types_and_fields_are_dropped(self):
        result = clean_blocks([
            block("raw", html="<script>1</script>"),
            "мусор",
            {"type": "paragraph"},
            {"type": ["paragraph"], "data": {}},
            block("paragraph", text="Да", align="left"),
        ], set())
        self.assertEqual([item["data"] for item in result], [{"text": "Да"}])

    def test_inline_html_keeps_only_formatting(self):
        self.assertEqual(
            text('<b onclick="x()">А</b><script>x()</script><p>Б</p><img src=x onerror=x()><i>В</i><br>Г'),
            "<b>А</b>Б<i>В</i><br>Г",
        )
        self.assertEqual(text('<strong>Важно</strong> и <em class="x">тихо</em>'), "<b>Важно</b> и <i>тихо</i>")

    def test_unsafe_links_become_text(self):
        for href in ("javascript:alert(1)", " java\tscript:alert(1)", "data:text/html,x"):
            with self.subTest(href=href):
                self.assertEqual(text(f'<a href="{href}">тут</a>'), "тут")

    def test_external_links_are_nofollow_and_own_links_are_not(self):
        external = 'target="_blank" rel="nofollow noopener noreferrer"'
        for href in ("https://drive2.ru/a", "//evil.example", "/\\evil.example", "https://shop.example.evil.ru/"):
            with self.subTest(href=href):
                self.assertIn(external, text(f'<a href="{href}">тут</a>'))
        for href in ("/product/a/", "https://shop.example/a/", "https://www.shop.example/a/"):
            with self.subTest(href=href):
                self.assertEqual(text(f'<a href="{href}" class="z">тут</a>'), f'<a href="{href}">тут</a>')

    def test_declarations_cannot_hide_markup(self):
        for html in (
            "a<![CDATA[x><img src=x onerror=alert(1)>]]>b",
            "a<!DOCTYPE x><!--<img src=x>-->b",
            "a<svg><a href='/x'><style><img src=x onerror=alert(1)></style></a></svg>b",
        ):
            with self.subTest(html=html):
                self.assertNotIn("<img", text(html))

    def test_empty_blocks_are_dropped(self):
        for kind, data in (
            ("paragraph", {"text": "<b> </b><br>&nbsp;"}),
            ("header", {"text": " "}),
            ("list", {"items": ["", "<br>"]}),
            ("list", {"items": "нет"}),
            ("video", {"url": "x"}),
            ("product", {}),
            ("product", {"id": "5"}),
            ("warning", {}),
        ):
            with self.subTest(kind=kind, data=data):
                self.assertIsNone(clean(kind, **data))

    def test_plain_fields_and_defaults(self):
        self.assertEqual(clean("header", text=" Шаг \n 1 ", level=1), {"text": "Шаг 1", "level": 2})
        self.assertEqual(clean("header", text="А", level=3)["level"], 3)
        self.assertEqual(
            clean("list", style="zzz", items=["а", 5, "б"]), {"style": "unordered", "items": ["а", "б"]},
        )

    def test_numbered_list_can_continue(self):
        self.assertEqual(clean("list", style="ordered", items=["а"], start=4)["start"], 4)
        for style, start in (("unordered", 4), ("ordered", 1), ("ordered", "4"), ("ordered", True), ("ordered", -2)):
            with self.subTest(style=style, start=start):
                self.assertNotIn("start", clean("list", style=style, items=["а"], start=start))

    def test_photo_must_belong_to_article(self):
        self.assertEqual(
            clean("photo", images={7}, image=7, caption=" Подпись "), {"image": 7, "caption": "Подпись"},
        )
        for image in (8, "7", True, None, [7]):
            with self.subTest(image=image):
                self.assertIsNone(clean("photo", images={7, 1}, image=image))

    def test_characters_the_database_rejects_are_removed(self):
        broken, fixed = "А\0Б\ud83dВ 😀", "АБВ 😀"
        for kind, field in (("paragraph", "text"), ("header", "text"), ("warning", "text"), ("photo", "caption")):
            with self.subTest(kind=kind):
                self.assertEqual(clean(kind, images={1}, **{"image": 1, field: broken})[field], fixed)
        self.assertEqual(clean("list", items=[broken])["items"], [fixed])
        url = "https://youtu.be/G8xaI99OW4Y"
        self.assertEqual(clean("video", url=f"{url}\0\ud83d"), clean("video", url=url))

    def test_limits(self):
        for raw in (
            {"a": 1},
            [block("paragraph", text="а")] * 301,
            [block("photo", image=1)] * 101,
            [block("paragraph", text="я" * 260_000)],
        ):
            with self.assertRaises(BlocksError):
                clean_blocks(raw, {1})

    def test_ids_are_unique_and_safe(self):
        result = clean_blocks([
            {"id": "ok", "type": "paragraph", "data": {"text": "а"}},
            {"id": "ok", "type": "paragraph", "data": {"text": "б"}},
            {"id": '"><x', "type": "paragraph", "data": {"text": "в"}},
        ], set())
        ids = [item["id"] for item in result]
        self.assertEqual(ids[0], "ok")
        self.assertEqual(len(set(ids)), 3)
        self.assertNotIn('"><x', ids)

    def test_cleaning_is_idempotent(self):
        once = clean_blocks([
            block("paragraph", text='A &amp; B&nbsp;<a href="https://a.example/?x=1&amp;y=2">с</a> <br> 5 &lt; 6'),
            {**block("video", url="https://youtu.be/G8xaI99OW4Y"), "id": "v"},
        ], set())
        self.assertEqual(clean_blocks(once, set()), once)

    def test_products_keep_only_id_and_order(self):
        blocks = clean_blocks([block("product", id=5, price=42), block("product", id=3), block("product", id=5)], [])
        self.assertEqual(product_ids(blocks), [5, 3])
        self.assertEqual(blocks[0]["data"], {"id": 5})


class ArticleVideoTests(SimpleTestCase):
    def test_link_and_embed_code(self):
        src = "https://www.youtube-nocookie.com/embed/G8xaI99OW4Y"
        for value in (
            "https://youtu.be/G8xaI99OW4Y",
            "youtu.be/G8xaI99OW4Y",
            '<iframe width="5" src="//www.youtube.com/embed/G8xaI99OW4Y?a=1&amp;b=2"></iframe>',
        ):
            with self.subTest(value=value):
                self.assertEqual(article_video(value)["src"], src)

    def test_what_the_site_cannot_play_is_rejected(self):
        for value in (
            None, "", "просто текст", "javascript:alert(1)", "https://dzen.ru/video/watch/676941de2711b2340f07ad43",
            "https://evil.example/embed/1", "https://www.youtube.com/", "<iframe></iframe>", "http://[::1",
        ):
            with self.subTest(value=value):
                self.assertIsNone(article_video(value))
