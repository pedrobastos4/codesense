from shop.orders import create_order
from .money import round_money


def checkout(items):
    return create_order(items, round_money(1.234))
