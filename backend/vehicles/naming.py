"""Наименование товара для сайта по шаблону из 1С (ТЗ 1С, раздел 5.1)."""


def format_years(year_from: int, year_to: int, in_production: bool) -> str:
    """{years}: «2024-» если выпускается, «2026» если год один, иначе «2015-2022»."""
    if in_production:
        return f"{year_from}-"
    if year_from == year_to:
        return str(year_from)
    return f"{year_from}-{year_to}"


def render_site_name(template: str, *, make: str, model: str, generation: str,
                     year_from: int, year_to: int, in_production: bool) -> str:
    """Подставляет машину в шаблон. Неизвестные подстановки остаются как есть."""
    values = {
        "{make}": make,
        "{model}": model,
        "{generation}": generation,
        "{yearFrom}": str(year_from),
        "{yearTo}": "" if in_production else str(year_to),
        "{years}": format_years(year_from, year_to, in_production),
    }
    result = template
    for placeholder, value in values.items():
        result = result.replace(placeholder, value)
    return result
