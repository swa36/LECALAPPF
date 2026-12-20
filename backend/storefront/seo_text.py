"""Шаблоны title и description для страниц машин и разделов."""

import re
from typing import Literal

TITLE_LIMIT = 60
DESCRIPTION_LIMIT = 160
_TAIL = "В наличии, доставка по России."


def plural(n: int, one: str, few: str, many: str) -> str:
    if n % 100 in range(11, 15):
        return many
    if n % 10 == 1:
        return one
    if n % 10 in (2, 3, 4):
        return few
    return many


def truncate_words(text: str, limit: int) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    prefix = text[:limit]
    if prefix[-1].isspace() or text[limit].isspace():
        return prefix.rstrip()
    return prefix.rsplit(maxsplit=1)[0]


def _positions(count: int) -> str:
    return f"{count} {plural(count, 'позиция', 'позиции', 'позиций')}"


def vehicle_seo(kind: Literal["make", "model", "generation"], name: str, count: int, models: int = 0) -> dict:
    title = f"Лекала PPF для {name}"
    if len(title) > TITLE_LIMIT:
        title = truncate_words(name, TITLE_LIMIT)
    if kind == "make":
        scope = f"{models} {plural(models, 'модель', 'модели', 'моделей')}, {_positions(count)}"
    elif kind == "model":
        scope = f"все поколения, {_positions(count)}"
    else:
        scope = _positions(count)
    description = f"Готовые лекала для оклейки {name} полиуретановой плёнкой: {scope}. {_TAIL}"
    return {"title": title, "description": truncate_words(description, DESCRIPTION_LIMIT)}


# Назначение раздела пишут фразой со строчными русскими словами («Лекала для фар»),
# марки и модели из 1С — нет («AUDI», «LADA (ВАЗ)», «X5», «Универсальные»).
_PURPOSE_WORD = re.compile(r"(?<!\w)[а-яё]{2,}(?!\w)")
# Назначение задают корень и его прямые разделы, глубже в дереве 1С только машины.
_PURPOSE_DEPTH = 1

MakeNames = frozenset[tuple[str, ...]]


def make_tokens(name: str) -> tuple[str, ...]:
    """Слова названия без регистра и знаков: «Mercedes-Benz» и «MERCEDES BENZ» совпадают."""
    return tuple(re.findall(r"[a-zа-яё0-9]+", str(name or "").lower()))


def _is_vehicle(name: str, makes: MakeNames) -> bool:
    """Звено — машина, если начинается с марки из справочника 1С (не зависит от регистра:
    «Москвич (все модели)»). Без справочника — по отсутствию строчных русских слов."""
    tokens = make_tokens(name)
    if any(tokens[:len(make)] == make for make in makes if make):
        return True
    return not _PURPOSE_WORD.search(name)


def _category_chain(names: list[str], makes: MakeNames = frozenset()) -> tuple[str, list[str]]:
    """Назначение раздела и звенья под ним (марка, модель) по пути от корня."""
    parts: list[tuple[int, str]] = []
    for depth, raw in enumerate(names):
        name = " ".join(str(raw or "").split())
        if not name:
            continue
        lower = name.lower()
        # Дерево 1С дублирует родителя в имени ребёнка («Toyota» → «Toyota Camry»)
        # или сокращает ребёнка до части родителя: оставляем длинное звено.
        while parts and parts[-1][1].lower() in lower:
            parts.pop()
        if any(lower in part.lower() for _, part in parts):
            continue
        parts.append((depth, name))
    if not parts:
        return "", []
    # Самое точное назначение — самое глубокое: «Лекала для фар» точнее корня «Готовые лекала для оклейки».
    purpose = max(
        (i for i, (depth, name) in enumerate(parts) if depth <= _PURPOSE_DEPTH and not _is_vehicle(name, makes)),
        default=0,
    )
    return parts[purpose][1], [name for _, name in parts[purpose + 1:]]


def _short_purpose(purpose: str) -> str:
    # «Защитное стекло экранов мультимедиа, приборных панелей, …» → до первой запятой.
    return purpose.split(",")[0].rstrip(" ,.-") or purpose


def category_heading(names: list[str], makes: MakeNames = frozenset()) -> str:
    """H1 раздела: назначение и машина целиком, без обрезки."""
    purpose, tail = _category_chain(names, makes)
    if not tail:
        return purpose
    return " ".join([_short_purpose(purpose), *tail])


def category_title(names: list[str], limit: int = TITLE_LIMIT, makes: MakeNames = frozenset()) -> str:
    purpose, tail = _category_chain(names, makes)
    if not tail:
        # Одно звено может быть длиннее лимита само по себе.
        return truncate_words(purpose, limit).rstrip(" ,")
    full = " ".join([purpose, *tail])
    if len(full) <= limit:
        return full
    short = _short_purpose(purpose)
    tail_text = " ".join(tail)
    # Сохраняем назначение раздела, иначе и стекло, и плёнка получат title «AUDI».
    budget = limit - len(tail_text) - 1
    if budget >= 12:
        cut = truncate_words(short, budget).rstrip(" ,.-")
        if cut:
            return f"{cut} {tail_text}"
    # Последнее звено самое точное, по нему и ищут: длинный путь режем с головы.
    while len(tail) > 1 and len(" ".join(tail)) > limit:
        tail = tail[1:]
    return truncate_words(" ".join(tail), limit).rstrip(" ,")


def category_seo(names: list[str], count: int, makes: MakeNames = frozenset()) -> dict:
    title = category_title(names, makes=makes)
    description = f"{title}: {_positions(count)}. {_TAIL}"
    return {"title": title, "description": truncate_words(description, DESCRIPTION_LIMIT)}
