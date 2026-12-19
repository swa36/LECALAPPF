"""Каталог машин Авито (Autocatalog.xml) и разбор наименований товаров по нему.

1С берёт марки, модели и поколения из этого же каталога, поэтому коды Авито у
найденных здесь поколений совпадут с теми, что потом пришлёт 1С.
Модуль без Django: разбор проверяется на любом списке наименований.
"""
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

CATALOG_URL = "https://www.avito.ru/web/1/catalogs/content/feed/Autocatalog.xml"

# Папка марки на сайте → марка в Авито, когда написание не совпадает.
MAKE_ALIASES = {
    "lada": "вазlada", "ladaваз": "вазlada",
    "lynkandco": "lynkco",
    "moskvich": "москвич",
    "uaz": "уаз",
    "greatwaii": "greatwall",
    "lixiang": "liauto",
}
# Как марку пишут в наименованиях, если не как папку и не как в Авито.
MAKE_NAME_FORMS = {
    "вазlada": ["LADA", "ВАЗ"],
    "lynkco": ["Lynk and Co", "Lynk & Co"],
    "москвич": ["Moskvich", "Москвич"],
    "уаз": ["UAZ", "УАЗ"],
    "greatwall": ["Great Wall"],
    "liauto": ["LiXiang", "Li Auto", "Li"],
}
# Сокращения в наименованиях → как в Авито (после этого модель ищется по префиксу).
MODEL_REWRITES = [
    (re.compile(r"(?<![\w-])([\w]+)-series", re.I), r"\1 серия"),
    (re.compile(r"(?<![\w-])([A-Z]{1,3})-class", re.I), r"\1-класс"),
    (re.compile(r"(?<!\w)LC(?=\s)"), "Land Cruiser"),
]
YEARS_RE = re.compile(r"^(FL\s*)?(\d{4})\s*(?:(-)\s*(\d{4})?)?$", re.I)
GEN_LABEL_RE = re.compile(r"^(.*?)\s*\((\d{4})—(\d{4})\)$")
RESTYLING_RE = re.compile(r"\s*(рестайлинг(?:\s*\d)?|FL)\s*", re.I)
OPEN_END = 9999


def norm(text: str) -> str:
    """Для сравнения: без регистра, пробелов и знаков, ё = е."""
    return re.sub(r"[\W_]+", "", (text or "").lower().replace("ё", "е"))


@dataclass
class Generation:
    avito_id: str
    label: str          # «III рестайлинг» — как в 1С
    base: str           # «III»
    restyling: bool
    year_from: int
    year_to: int


@dataclass
class Model:
    avito_id: str
    name: str
    generations: list = field(default_factory=list)


@dataclass
class Make:
    avito_id: str
    name: str
    models: dict = field(default_factory=dict)  # norm(name) → Model


@dataclass
class Match:
    make: Make
    model: Model
    generation: Generation


def parse_generation(avito_id: str, name: str) -> Generation | None:
    found = GEN_LABEL_RE.match(name.strip())
    if not found:
        return None
    label = found.group(1).strip()
    base = RESTYLING_RE.sub(" ", label).strip()
    return Generation(avito_id, label, base, label != base, int(found.group(2)), int(found.group(3)))


def load_catalog(source) -> dict:
    """norm(марка) → Make. source — путь или файловый объект Autocatalog.xml."""
    makes, make, model = {}, None, None
    for event, element in ET.iterparse(source, events=("start", "end")):
        tag = element.tag
        if event == "start" and "name" in element.attrib:
            # Make/Model/Generation с name — узлы дерева; внутри Modification те же теги без name.
            if tag == "Make":
                make = makes.setdefault(norm(element.get("name")), Make(element.get("id"), element.get("name")))
            elif tag == "Model" and make is not None:
                model = make.models.setdefault(norm(element.get("name")),
                                               Model(element.get("id"), element.get("name")))
            elif tag == "Generation" and model is not None:
                generation = parse_generation(element.get("id"), element.get("name"))
                if generation and all(g.avito_id != generation.avito_id for g in model.generations):
                    model.generations.append(generation)
        elif event == "end" and tag == "Modification":
            element.clear()
    return makes


class Matcher:
    def __init__(self, makes: dict):
        self.makes = makes

    def find_make(self, folder: str | None) -> Make | None:
        if not folder:
            return None
        key = norm(folder)
        return self.makes.get(MAKE_ALIASES.get(key, key))

    def _make_span(self, name: str, folder: str, make: Make):
        forms = [folder.strip(), make.name, *MAKE_NAME_FORMS.get(norm(make.name), [])]
        best = None
        for form in sorted(set(forms), key=len, reverse=True):
            found = re.search(r"(?<!\w)" + re.escape(form) + r"(?!\w)", name, re.I)
            if found and (best is None or found.start() < best.start()):
                best = found
        return best

    @staticmethod
    def _rewrite(text: str) -> str:
        for pattern, replacement in MODEL_REWRITES:
            text = pattern.sub(replacement, text)
        return text

    @staticmethod
    def _longest_model(make: Make, text: str):
        key = norm(text)
        best = None
        for model_key, model in make.models.items():
            # «GLA-класс» в Авито пишут в наименованиях и как «GLA»
            for variant in {model_key, model_key.removesuffix("класс")}:
                if variant and key.startswith(variant) and (best is None or len(variant) > len(best[0])):
                    best = (variant, model)
        return best

    def _models(self, make: Make, model_part: str):
        """[(Model, остаток после названия модели)]; «L6/L7/L8» — несколько моделей."""
        found = []
        for piece in model_part.split("/"):
            piece = piece.strip()
            best = self._longest_model(make, piece)
            if best is None and found:
                # «F7/F7x», «L6/L7»: вторая часть без общей приставки
                prefix = found[0][0].name
                best = self._longest_model(make, prefix[:max(len(prefix) - len(piece), 0)] + piece)
            if best is None:
                return []
            model_key, model = best
            consumed, rest = 0, piece
            # отрезаем название модели от начала куска с учётом пробелов и дефисов
            for index in range(len(piece) + 1):
                if norm(piece[:index]) == model_key:
                    consumed = index
            rest = piece[consumed:].strip(" -")
            found.append((model, rest))
        return found

    @staticmethod
    def _parse_groups(text: str):
        codes, years, restyling = [], None, False
        for group in re.findall(r"\(([^()]*)\)", text):
            group = group.strip()
            year = YEARS_RE.match(group)
            if year and years is None:
                restyling = restyling or bool(year.group(1))
                year_to = int(year.group(4)) if year.group(4) else (OPEN_END if year.group(3) else int(year.group(2)))
                years = (int(year.group(2)), year_to)
            elif not year:
                if RESTYLING_RE.search(group):
                    restyling = True
                code = RESTYLING_RE.sub(" ", group).strip()
                if code:
                    codes.append(code)
        return codes, years, restyling

    @staticmethod
    def _choose(model: Model, codes: list, years, restyling: bool) -> list:
        """Поколения модели по коду поколения и годам — по тем же правилам, что у 1С.

        «(I) (2021-)» — поколение I и все его рестайлинги; «(FL 2021-)» — только рестайлинги;
        «(2017-2024)» — поколения, начавшиеся в этом промежутке, без уходящих на его начале.
        """
        candidates = model.generations
        wanted = {norm(part) for code in codes for part in code.split("/")} - {""}
        by_code = [g for g in candidates
                   if norm(g.base) in {norm(code) for code in codes}
                   or wanted & {norm(part) for part in g.base.split("/")}]
        if by_code:
            candidates = by_code
        elif codes and years is None:
            return []
        if restyling:
            candidates = [g for g in candidates if g.restyling] or candidates
        if years is None:
            return candidates if by_code else []
        year_from, year_to = years
        if year_to == OPEN_END:
            alive = [g for g in candidates if g.year_to >= year_from]
            started = ([g for g in alive if g.year_from <= year_from]
                       or [g for g in alive if g.year_from <= year_from + 1])
            if not started:
                return []
            anchor_year = max(g.year_from for g in started)
            anchors = [g for g in started if g.year_from == anchor_year]
            if len({g.base for g in anchors}) != 1:
                return []
            base = anchors[0].base
            return [g for g in alive if g.base == base and g.year_from >= anchor_year]
        inside = [g for g in candidates
                  if year_from - 1 <= g.year_from < max(year_to - 2, year_from + 1)
                  and g.year_to >= min(year_from + 2, year_to)]
        if inside:
            return inside
        return [g for g in candidates if min(year_to, g.year_to) - max(year_from, g.year_from) > 0]

    def match(self, name: str, folder: str | None) -> tuple[list[Match], str]:
        """Поколения, к которым подходит товар, и пояснение, если не нашлось ни одного."""
        make = self.find_make(folder)
        if make is None:
            return [], f"марки «{(folder or '').strip()}» нет в каталоге Авито"
        span = self._make_span(name, folder, make)
        if span is None:
            return [], "марка не найдена в наименовании"
        rest = self._rewrite(name[span.end():])
        paren = rest.find("(")
        model_part = rest if paren < 0 else rest[:paren]
        models = self._models(make, model_part)
        if not models:
            return [], "модель не найдена в каталоге Авито"
        codes, years, restyling = self._parse_groups(rest)
        matches = []
        for model, tail in models:
            tail_codes = [tail.split()[0]] if tail else []
            chosen = self._choose(model, tail_codes + codes, years, restyling)
            matches += [Match(make, model, g) for g in chosen]
        if not matches:
            return [], "не удалось определить поколение" if years or codes else "в наименовании нет годов и поколения"
        unique = {m.generation.avito_id: m for m in matches}
        return list(unique.values()), ""
