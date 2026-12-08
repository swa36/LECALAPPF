from django.db import transaction

from vehicles.slugs import unique_slug


def product_slug(product, Product=None) -> str:
    return unique_slug(Product or type(product), product.name, max_length=80)


def category_slug(category, Category=None) -> str:
    return unique_slug(Category or type(category), category.name, parent_id=category.parent_id)


@transaction.atomic
def refresh_category_paths(Category=None) -> int:
    if Category is None:
        from .models import Category

    paths = {}
    changed = []
    for category in Category.objects.order_by('level', 'pk'):
        slug = category.slug or category_slug(category, Category)
        parent_path = paths.get(category.parent_id)
        path = f'{parent_path}/{slug}' if parent_path else slug
        paths[category.pk] = path
        if (slug, path) != (category.slug, category.slug_path):
            if slug != category.slug:
                # Следующая категория с таким же именем должна увидеть занятый slug.
                Category.objects.filter(pk=category.pk).update(slug=slug)
            category.slug = slug
            category.slug_path = path
            changed.append(category)

    if changed:
        # При перестройке дерева новый путь может совпасть со старым путём другой ветки.
        Category.objects.filter(pk__in=[category.pk for category in changed]).update(slug_path=None)
        Category.objects.bulk_update(changed, ['slug_path'])
    return len(changed)
