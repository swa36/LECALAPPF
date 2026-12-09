from .models import DeliverySettings


def order_parcel(item_count: int) -> dict:
    """Габариты одной посылки и вес с учётом числа строк заказа."""
    parcel = DeliverySettings.load()
    return {
        "weight": parcel.parcel_weight + max(0, item_count - 1) * parcel.parcel_extra_weight,
        "length": parcel.parcel_length,
        "width": parcel.parcel_width,
        "height": parcel.parcel_height,
    }
