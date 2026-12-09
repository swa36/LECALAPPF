from django.conf import settings


def order_parcel(item_count: int) -> dict:
    """Габариты одной посылки и вес с учётом числа строк заказа."""
    parcel = settings.DELIVERY_PARCEL
    return {
        "weight": parcel["weight"] + max(0, item_count - 1) * parcel["extra_weight"],
        "length": parcel["length"],
        "width": parcel["width"],
        "height": parcel["height"],
    }
