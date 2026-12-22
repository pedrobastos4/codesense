from . import cart
from .money import round_money


def create_order(items, total):
    return {"items": items, "total": round_money(total), "retry": cart.checkout}
