from django.utils.text import slugify

_TRANSLIT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh", "з": "z",
    "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh",
    "щ": "shch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}


def transliterate(text: str) -> str:
    return "".join(_TRANSLIT.get(char, char) for char in text.lower())


def _truncate(root: str, limit: int) -> str:
    if len(root) <= limit or root[limit] == "-":
        return root[:limit]
    head = root[:limit]
    return head.rpartition("-")[0] or head


def unique_slug(model_cls, base: str, max_length: int = 160, **scope) -> str:
    """Slug из названия (кириллица транслитерируется), уникальный в пределах scope."""
    root = slugify(transliterate(base)) or "x"
    slug, counter = _truncate(root, max_length), 2
    while model_cls.objects.filter(slug=slug, **scope).exists():
        suffix = f"-{counter}"
        slug = _truncate(root, max_length - len(suffix)) + suffix
        counter += 1
    return slug
