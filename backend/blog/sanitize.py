"""HTML абзаца или пункта списка: остаются только жирный, курсив, перенос и ссылка."""

import re
from html import unescape
from urllib.parse import urlsplit

import nh3

TAGS = {"a", "b", "br", "em", "i", "strong"}
SCHEMES = {"http", "https", "mailto", "tel"}
# Редактор статей знает только <b> и <i>: strong и em он бы молча стёр.
ALIASES = {"strong": "b", "em": "i"}

# nh3 печатает нормализованный HTML: у ссылки остаётся не больше одного атрибута href.
_ALIAS = re.compile(r"<(/?)(strong|em)>")
_DEAD_LINK = re.compile(r"<a>(.*?)</a>", re.DOTALL)
_LINK = re.compile(r'<a href="([^"]*)">')


def _host(href):
    try:
        # Браузер читает «\» в адресе как «/»: «/\evil.example» — чужой сайт.
        return (urlsplit(href.replace("\\", "/")).hostname or "").removeprefix("www.")
    except ValueError:
        return "?"


def sanitize_inline_html(html, site_host=""):
    """Внешняя ссылка получает nofollow и новую вкладку, своя — без атрибутов: передаёт вес страницам магазина."""

    def link(match):
        host = _host(unescape(match[1]))
        if not host or host == site_host:
            return match[0]
        return f'{match[0][:-1]} target="_blank" rel="nofollow noopener noreferrer">'

    text = nh3.clean(
        str(html or ""), tags=TAGS, attributes={"a": {"href"}}, url_schemes=SCHEMES, link_rel=None,
    )
    text = _ALIAS.sub(lambda match: f"<{match[1]}{ALIASES[match[2]]}>", text)
    return _LINK.sub(link, _DEAD_LINK.sub(r"\1", text)).strip()


def text_only(html):
    return unescape(nh3.clean(html, tags=set())).strip()
