from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .cart import checkout


def round_money(value):
    return round(value, 2)
