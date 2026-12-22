"""Cálculo de preços."""


def apply_discount(price: float, percent: float) -> float:
    if not 0 <= percent <= 100:
        raise ValueError("percent must be between 0 and 100")
    return price * (1 - percent / 100)


def total(prices: list[float], percent: float) -> float:
    return sum(apply_discount(price, percent) for price in prices)
