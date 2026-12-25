"""Главный адрес товара среди поколений одной модели.

Один комплект часто подходит нескольким поколениям, и его страницы отличаются только подписью.
Для поисковика главная — страница самого раннего поколения: canonical остальных ведёт на неё,
в sitemap попадает только она, туда же ведут старые адреса Битрикса.
Другая модель или другое название на сайте — другой поисковый запрос, у них свой главный адрес.
"""


def generation_order(year_from, generation_id):
    """Порядок выбора главного поколения. id не меняется при обмене с 1С, поэтому адрес устойчив."""
    return year_from, generation_id


def earliest_link(links):
    return min(links, key=lambda link: generation_order(link.generation.year_from, link.generation_id))


def canonical_link(link, links):
    """links — все связки товара с select_related("generation")."""
    return earliest_link(
        other for other in links
        if other.generation.car_model_id == link.generation.car_model_id and other.site_name == link.site_name
    )
