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
    "вазlada": ["LADA (ВАЗ)", "LADA", "ВАЗ"],
    "lynkco": ["Lynk and Co", "Lynk & Co"],
    "москвич": ["Moskvich", "Москвич"],
    "уаз": ["UAZ", "УАЗ"],
    "greatwall": ["Great Wall"],
    "liauto": ["LiXiang", "Li Auto", "Li"],
}
# Опечатки и сокращения в наименованиях товаров (применяются ко всему наименованию).
TEXT_FIXES = [
    (re.compile(r"\bPalisad\b", re.I), "Palisade"),
    (re.compile(r"\bRenegate\b", re.I), "Renegade"),
    (re.compile(r"\bQashgai\b", re.I), "Qashqai"),
    (re.compile(r"\bLyrig\b", re.I), "Lyriq"),
    (re.compile(r"\bMitsubichi\b", re.I), "Mitsubishi"),
    (re.compile(r"\bArizzo\b", re.I), "Arrizo"),
    (re.compile(r"-seres\b", re.I), "-series"),
    (re.compile(r"-сlass\b", re.I), "-class"),  # кириллическая «с»
    (re.compile(r"\bRR\s+(?=Velar|Sport|Evoque)"), "Range Rover "),
    (re.compile(r"\b2121\s*/\s*4\s*\*\s*4\b"), "2121"),
    (re.compile(r"\bTiggo 9\b(.*?)\s*China\b", re.I), r"Tiggo 9 China\1"),
    (re.compile(r"\b(BMW\s+\d)\s+(?=Gran Coupe)", re.I), r"\1 серия "),
    (re.compile(r"\b(BMW\s+\d)(?=\s*\()", re.I), r"\1 серия"),
    # годы без скобок: «Bestune B70 2020-2025 МАТ», «Palisade 2018 -»
    (re.compile(r"(?<![(\d/-])\b((?:19|20)\d{2})\s*-\s*((?:19|20)\d{2})?(?![\d)])"), r"(\1-\2)"),
]
# Сокращения → как в Авито (после этого модель ищется по префиксу).
MODEL_REWRITES = [
    (re.compile(r"(?<![\w-])([\w]+)-series", re.I), r"\1 серия"),
    (re.compile(r"(?<![\w-])([A-Z]{1,3})-class", re.I), r"\1-класс"),
    (re.compile(r"(?<!\w)LC(?=\s)"), "Land Cruiser"),
]
# Модель называется в Авито иначе или числится у другой марки: «Марка|Модель».
MODEL_ALIASES = {
    "byd": [(r"Leopard\s*5", ["Fang Cheng Bao|Bao 5 (Leopard 5)"]), (r"Leopard\s*8", ["Fang Cheng Bao|Leopard 8"]),
            (r"Han(?!\s*(?:DM|EV|L)\b)", ["Han DM", "Han EV"]), (r"Qin(?!\s*(?:Plus|Pro|L)\b)", ["Qin Pro"]),
            (r"Atto\s*3", ["Yuan Plus"])],
    "changan": [(r"Deepal\s*S07", ["Shenlan (Deepal) S07"]), (r"Qiyuan\s*A06", ["Qiyuan|A06"])],
    "volkswagen": [(r"ID\.?\s*6", ["ID.6 Crozz", "ID.6 X"]), (r"Lamando(?=\s*\(II\))", ["Lamando L"])],
    "seres": [(r"M9\b", ["AITO|M9"])],
    "mini": [(r"Clubman", ["Cooper Clubman"]), (r"Countryman", ["Cooper Countryman"]), (r"Hatch", ["Cooper"]),
             (r"Aceman", ["Aceman E", "Aceman SE"])],
    "вазlada": [(r"2121(?:\s*/\s*4\s*[*x]\s*4|\s*\(\s*4\s*[*x]\s*4\s*\))?", ["4x4 (Нива)"])],
    "toyota": [(r"Land Cruiser(?=\s*150\b)", ["Land Cruiser Prado"])],
    "porsche": [(r"Cayman\s*718", ["718 Cayman"])],
    "chery": [(r"Tiggo\s*9\s*China", ["Tiggo 9 (China)"])],
}
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10}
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
        self.generations = {g.avito_id: (make, model, g) for make in makes.values()
                            for model in make.models.values() for g in model.generations}
        self.precedents = {}  # машина из наименования → поколения, которые выбрала 1С

    def car_key(self, name: str, folder: str | None) -> str | None:
        """«…фар Toyota Camry (2017-2024) в.1» → «camry20172024»: машина без зоны и вариантов."""
        name = self._apply(TEXT_FIXES, name)
        make = self.find_make(folder, name)
        if make is None:
            return None
        span = self._make_span(name, folder or "", make)
        if span is None:
            return None
        rest = name[span.end():]
        close = rest.rfind(")")
        key = norm(rest[:close + 1] if close >= 0 else rest)
        return f"{norm(make.name)}|{key}" if key else None

    def learn(self, name: str, folder: str | None, avito_ids) -> None:
        """Запоминает выбор 1С для товара с машинами: такие же машины в других товарах — так же."""
        key = self.car_key(name, folder)
        known = [self.generations[i] for i in avito_ids if i in self.generations]
        if key and known:
            self.precedents.setdefault(key, {}).update({g.avito_id: (mk, mo, g) for mk, mo, g in known})

    def find_make(self, folder: str | None, name: str = "") -> Make | None:
        key = norm(folder or "")
        make = self.makes.get(MAKE_ALIASES.get(key, key)) if key else None
        if make is None and name:
            # товар не в папке марки: марка — самое длинное название из каталога в наименовании
            words = [m for m in self.makes.values() if len(m.name) >= 4
                     and re.search(r"(?<!\w)" + re.escape(m.name) + r"(?!\w)", name, re.I)]
            make = max(words, key=lambda m: len(m.name), default=None)
        return make

    def _make_span(self, name: str, folder: str, make: Make):
        forms = [form for form in [folder.strip(), make.name, *MAKE_NAME_FORMS.get(norm(make.name), [])] if form]
        best = None
        for form in sorted(set(forms), key=len, reverse=True):
            found = re.search(r"(?<!\w)" + re.escape(form) + r"(?!\w)", name, re.I)
            if found and (best is None or found.start() < best.start()):
                best = found
        return best

    @staticmethod
    def _apply(rules, text: str) -> str:
        for pattern, replacement in rules:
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

    def _alias(self, make: Make, piece: str):
        """[(Make, Model)] и остаток куска по MODEL_ALIASES или None."""
        for pattern, targets in MODEL_ALIASES.get(norm(make.name), []):
            found = re.match(pattern, piece, re.I)
            if not found:
                continue
            pairs = []
            for target in targets:
                make_name, _, model_name = target.rpartition("|")
                target_make = self.makes.get(norm(make_name)) if make_name else make
                model = target_make and target_make.models.get(norm(model_name))
                if model is not None:
                    pairs.append((target_make, model))
            if pairs:
                return pairs, piece[found.end():].strip(" -")
        return None

    def _models(self, make: Make, model_part: str):
        """[(Make, Model, остаток после названия модели)]; «L6/L7/L8» — несколько моделей."""
        found = []
        for piece in model_part.split("/"):
            piece = piece.strip()
            alias = self._alias(make, piece)
            if alias is not None:
                pairs, rest = alias
                found += [(pair_make, model, rest) for pair_make, model in pairs]
                continue
            best = self._longest_model(make, piece)
            if best is None and found:
                # «F7/F7x», «L6/L7»: вторая часть без общей приставки
                prefix = found[0][1].name
                best = self._longest_model(make, prefix[:max(len(prefix) - len(piece), 0)] + piece)
            if best is None:
                return []
            model_key, model = best
            consumed = 0
            # отрезаем название модели от начала куска с учётом пробелов и дефисов
            for index in range(len(piece) + 1):
                if norm(piece[:index]) == model_key:
                    consumed = index
            found.append((make, model, piece[consumed:].strip(" -")))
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
    def _by_code(generations: list, codes: list) -> list:
        wanted = {norm(part) for code in codes for part in code.split("/")} - {""}
        return [g for g in generations
                if norm(g.base) in {norm(code) for code in codes}
                or wanted & {norm(part) for part in g.base.split("/")}]

    @staticmethod
    def _by_ordinal(generations: list, codes: list) -> list:
        """«(IV)», когда в Авито поколения названы кодами кузова (W205, Mk7, SJ): четвёртое по счёту."""
        numbers = [ROMAN[code.upper()] for code in codes if code.upper() in ROMAN]
        if not numbers:
            return []
        firsts = [g.base for g in sorted(generations, key=lambda g: g.year_from) if not g.restyling]
        if len(firsts) != len(set(firsts)) or numbers[0] > len(firsts):
            return []  # кузов повторяется (W463 в 1990 и 2018) — счёт ненадёжен
        base = firsts[numbers[0] - 1]
        tokens = {norm(part) for part in base.split("/")}
        # у рестайлинга набор кузовов бывает шире: «W204/S204» → «W204/S204/С204 рестайлинг»
        return [g for g in generations
                if g.base == base or (g.restyling and tokens & {norm(part) for part in g.base.split("/")})]

    @staticmethod
    def _by_years(candidates: list, years) -> list:
        """«(2021-)» — поколение с этого года и его рестайлинги; «(2017-2024)» — начавшиеся внутри."""
        year_from, year_to = years
        if year_to == OPEN_END:
            alive = [g for g in candidates if g.year_to >= year_from]
            started = ([g for g in alive if g.year_from <= year_from]
                       or [g for g in alive if g.year_from <= year_from + 1])
            if not started:
                return []
            anchor_year = max(g.year_from for g in started)
            bases = {g.base for g in started if g.year_from == anchor_year}
            return [g for g in alive if g.base in bases and g.year_from >= anchor_year]
        inside = [g for g in candidates
                  if year_from - 1 <= g.year_from < max(year_to - 2, year_from + 1)
                  and g.year_to >= min(year_from + 2, year_to)]
        if inside:
            return inside
        return [g for g in candidates if min(year_to, g.year_to) - max(year_from, g.year_from) > 0]

    def _choose(self, model: Model, codes: list, years, restyling: bool) -> list:
        """Поколения модели по коду поколения и годам — по тем же правилам, что у 1С.

        «(I) (2021-)» — поколение I и все его рестайлинги; «(FL 2021-)» — только рестайлинги;
        «(2017-2024)» — поколения, начавшиеся в этом промежутке, без уходящих на его начале.
        Код, противоречащий годам, уступает годам; годы, которых нет в Авито, — коду.
        """
        def only_restyling(generations):
            return [g for g in generations if g.restyling] or generations if restyling else generations

        by_code = self._by_code(model.generations, codes)
        ordinal = [] if by_code else self._by_ordinal(model.generations, codes)
        if years is None:
            if by_code or ordinal:
                return only_restyling(by_code or ordinal)
            return []
        if by_code:
            chosen = self._by_years(only_restyling(by_code), years)
            if chosen:
                return chosen
        chosen = self._by_years(only_restyling(model.generations), years)
        if not chosen and restyling:
            chosen = self._by_years(model.generations, years)
        return chosen or only_restyling(by_code or ordinal)

    def _siblings(self, make: Make, model: Model, codes: list) -> list:
        """«BMW 2-series (F44)»: код F44 есть только у «2 серия Gran Coupe»."""
        found = []
        for other in make.models.values():
            if other is not model and norm(other.name).startswith(norm(model.name)):
                found += [(other, g) for g in self._by_code(other.generations, codes)]
        if not found:
            return []
        shortest = min(len(other.name) for other, _ in found)  # «GLC Coupe», а не «GLC AMG Coupe»
        return [(other, g) for other, g in found if len(other.name) == shortest]

    def match(self, name: str, folder: str | None) -> tuple[list[Match], str]:
        """Поколения, к которым подходит товар, и пояснение, если не нашлось ни одного."""
        precedent = self.precedents.get(self.car_key(name, folder))
        if precedent:
            return [Match(mk, mo, g) for mk, mo, g in precedent.values()], ""
        name = self._apply(TEXT_FIXES, name)
        make = self.find_make(folder, name)
        if make is None:
            return [], f"марки «{(folder or '').strip()}» нет в каталоге Авито"
        span = self._make_span(name, folder or "", make)
        if span is None:
            return [], "марка не найдена в наименовании"
        rest = self._apply(MODEL_REWRITES, name[span.end():])
        paren = rest.find("(")
        model_part = rest if paren < 0 else rest[:paren]
        models = self._models(make, model_part)
        if not models and not model_part.strip() and len(make.models) == 1:
            models = [(make, next(iter(make.models.values())), "")]  # «Nordcross (I) (2025-)»
        if not models:
            return [], "модель не найдена в каталоге Авито"
        codes, years, restyling = self._parse_groups(rest)
        matches = []
        for model_make, model, tail in models:
            all_codes = ([tail.split()[0]] if tail else []) + codes
            chosen = self._choose(model, all_codes, years, restyling)
            if not chosen and all_codes:
                siblings = self._siblings(model_make, model, all_codes)
                matches += [Match(model_make, other, g) for other, g in siblings]
                if siblings:
                    continue
            if not chosen and years is None and len({g.base for g in model.generations}) == 1:
                # у модели одно поколение с рестайлингами: «Range Rover Velar», «Tiggo 7 Pro (I)»
                chosen = [g for g in model.generations if g.restyling] if restyling else model.generations
            matches += [Match(model_make, model, g) for g in chosen]
        if not matches:
            return [], "не удалось определить поколение" if years or codes else "в наименовании нет годов и поколения"
        unique = {m.generation.avito_id: m for m in matches}
        return list(unique.values()), ""
