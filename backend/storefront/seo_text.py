"""Шаблоны title и description для страниц машин и разделов."""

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


def category_title(names: list[str], limit: int = TITLE_LIMIT) -> str:
    parts: list[str] = []
    for raw in names:
        name = " ".join(str(raw or "").split())
        if not name:
            continue
        lower = name.lower()
        # Дерево 1С дублирует родителя в имени ребёнка («Toyota» → «Toyota Camry»)
        # или сокращает ребёнка до части родителя: оставляем длинное звено.
        while parts and parts[-1].lower() in lower:
            parts.pop()
        if any(lower in part.lower() for part in parts):
            continue
        parts.append(name)
    # Последнее звено самое точное, по нему и ищут: длинный путь режем с головы.
    while len(parts) > 2 and len(" ".join(parts)) > limit:
        parts.pop(0)
    if len(parts) == 2 and len(" ".join(parts)) > limit:
        parent, leaf = parts
        # Сохраняем назначение раздела, иначе и стекло, и плёнка получат title «AUDI».
        budget = limit - len(leaf) - 1
        if budget >= 12:
            short = truncate_words(parent.split(",")[0], budget).rstrip(" ,.-")
            if short and len(short) <= budget:
                return f"{short} {leaf}"
        parts = [leaf]
    # Одно оставшееся звено может быть длиннее лимита само по себе.
    return truncate_words(" ".join(parts), limit).rstrip(" ,")


def category_seo(names: list[str], count: int) -> dict:
    title = category_title(names)
    description = f"{title}: {_positions(count)}. {_TAIL}"
    return {"title": title, "description": truncate_words(description, DESCRIPTION_LIMIT)}
