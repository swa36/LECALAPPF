from django.db.models import QuerySet

from catalog.models import Category, Product
from vehicles.models import Applicability


def hidden_category_ids() -> set[int]:
    categories = Category.objects.order_by("tree_id", "lft").values_list(
        "pk", "tree_id", "lft", "rght", "show_on_site"
    )
    hidden = set()
    hidden_tree = None
    hidden_right = 0
    for pk, tree_id, left, right, show_on_site in categories:
        if tree_id == hidden_tree and left < hidden_right:
            hidden.add(pk)
        elif not show_on_site:
            hidden.add(pk)
            hidden_tree = tree_id
            hidden_right = right
    return hidden


def visible_products() -> QuerySet[Product]:
    return Product.objects.filter(is_archive=False).exclude(category_id__in=hidden_category_ids())


def visible_links(products: QuerySet[Product] | None = None) -> QuerySet[Applicability]:
    if products is None:
        products = visible_products()
    return Applicability.objects.filter(product__in=products)


def is_visible(product) -> bool:
    return not product.is_archive and (
        product.category_id is None or product.category_id not in hidden_category_ids()
    )
