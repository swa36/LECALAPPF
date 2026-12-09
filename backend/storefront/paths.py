TOP_LEVEL_PAGE_SLUGS = ("delivery", "payment", "about", "contact", "wholesale", "rules", "policy")


def category_path(category) -> str | None:
    if category.slug_path:
        return f"/catalog/{category.slug_path}/"
    return None


def make_path(make) -> str:
    return f"/cars/{make.slug}/"


def model_path(car_model) -> str:
    return f"{make_path(car_model.make)}{car_model.slug}/"


def generation_path(generation) -> str:
    return f"{model_path(generation.car_model)}{generation.slug}/"


def product_path(product) -> str:
    return f"/product/{product.slug}/"


def link_path(link) -> str:
    return f"{generation_path(link.generation)}{link.product.slug}/"


def page_path(page) -> str:
    if page.slug in TOP_LEVEL_PAGE_SLUGS:
        return f"/{page.slug}/"
    return f"/info/{page.slug}/"
