"""
bot/validators.py
All input validation lives here so the CLI layer stays clean.
Raises ValueError with human-friendly messages on bad input.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

VALID_SIDES = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP_MARKET"}
VALID_TIME_IN_FORCE = {"GTC", "IOC", "FOK", "GTX"}


def validate_symbol(symbol: str) -> str:
    s = symbol.strip().upper()
    if not s.isalnum() or len(s) < 3:
        raise ValueError(f"Invalid symbol '{symbol}'. Example valid value: BTCUSDT")
    return s


def validate_side(side: str) -> str:
    s = side.strip().upper()
    if s not in VALID_SIDES:
        raise ValueError(f"Side must be one of {VALID_SIDES}, got '{side}'")
    return s


def validate_order_type(order_type: str) -> str:
    t = order_type.strip().upper()
    if t not in VALID_ORDER_TYPES:
        raise ValueError(f"Order type must be one of {VALID_ORDER_TYPES}, got '{order_type}'")
    return t


def validate_quantity(quantity: str | float) -> str:
    try:
        qty = Decimal(str(quantity))
    except InvalidOperation:
        raise ValueError(f"Quantity must be a positive number, got '{quantity}'")
    if qty <= 0:
        raise ValueError(f"Quantity must be > 0, got {qty}")
    # Return as plain string to avoid scientific notation
    return format(qty, "f")


def validate_price(price: str | float | None, order_type: str) -> str | None:
    if order_type == "MARKET":
        if price is not None:
            raise ValueError("Price must not be provided for MARKET orders")
        return None

    # LIMIT and STOP_MARKET require a price
    if price is None:
        raise ValueError(f"Price is required for {order_type} orders")
    try:
        p = Decimal(str(price))
    except InvalidOperation:
        raise ValueError(f"Price must be a positive number, got '{price}'")
    if p <= 0:
        raise ValueError(f"Price must be > 0, got {p}")
    return format(p, "f")


def validate_stop_price(stop_price: str | float | None, order_type: str) -> str | None:
    """Stop price is only relevant for STOP_MARKET orders."""
    if order_type != "STOP_MARKET":
        return None
    if stop_price is None:
        raise ValueError("stopPrice is required for STOP_MARKET orders")
    try:
        sp = Decimal(str(stop_price))
    except InvalidOperation:
        raise ValueError(f"stopPrice must be a positive number, got '{stop_price}'")
    if sp <= 0:
        raise ValueError(f"stopPrice must be > 0, got {sp}")
    return format(sp, "f")


def validate_all(
    *,
    symbol: str,
    side: str,
    order_type: str,
    quantity: str | float,
    price: str | float | None = None,
    stop_price: str | float | None = None,
) -> dict:
    """
    Validate every field and return a clean dict ready to be passed
    straight into BinanceFuturesClient.place_order().
    """
    vt = validate_order_type(order_type)
    return {
        "symbol": validate_symbol(symbol),
        "side": validate_side(side),
        "type": vt,
        "quantity": validate_quantity(quantity),
        "price": validate_price(price, vt),
        "stopPrice": validate_stop_price(stop_price, vt),
        "timeInForce": "GTC" if vt == "LIMIT" else None,
    }