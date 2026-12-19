from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


@register.filter
def money(value):
    """2400.5 → «2 400,50» (неразрывный пробел между разрядами), как в счёте."""
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        return value
    return f"{amount:,.2f}".replace(",", "\u00a0").replace(".", ",")
