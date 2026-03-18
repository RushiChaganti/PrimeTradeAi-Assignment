"""
bot/orders.py
Business logic for order placement.
Sits between the CLI and the raw HTTP client.
"""

from __future__ import annotations

import logging
from typing import Any

from bot.client import BinanceFuturesClient, BinanceAPIError
from bot.validators import validate_all

logger = logging.getLogger("trading_bot.orders")


def _fmt(label: str, value: Any, width: int = 20) -> str:
    return f"  {label:<{width}} {value}"


def print_order_summary(params: dict) -> None:
    """Pretty-print the order request before it is sent."""
    print("\n" + "═" * 46)
    print("  ORDER REQUEST SUMMARY")
    print("═" * 46)
    print(_fmt("Symbol:", params["symbol"]))
    print(_fmt("Side:", params["side"]))
    print(_fmt("Type:", params["type"]))
    print(_fmt("Quantity:", params["quantity"]))
    if params.get("price"):
        print(_fmt("Price:", params["price"]))
    if params.get("stopPrice"):
        print(_fmt("Stop Price:", params["stopPrice"]))
    print("═" * 46)


def print_order_response(resp: dict) -> None:
    """Pretty-print the API response after a successful order."""
    print("\n" + "─" * 46)
    print("  ORDER RESPONSE")
    print("─" * 46)
    print(_fmt("Order ID:", resp.get("orderId", "N/A")))
    print(_fmt("Client Order ID:", resp.get("clientOrderId", "N/A")))
    print(_fmt("Status:", resp.get("status", "N/A")))
    print(_fmt("Symbol:", resp.get("symbol", "N/A")))
    print(_fmt("Side:", resp.get("side", "N/A")))
    print(_fmt("Type:", resp.get("type", "N/A")))
    print(_fmt("Orig Qty:", resp.get("origQty", "N/A")))
    print(_fmt("Executed Qty:", resp.get("executedQty", "N/A")))
    avg = resp.get("avgPrice") or resp.get("price") or "N/A"
    print(_fmt("Avg / Limit Price:", avg))
    print("─" * 46)


def place_order(
    client: BinanceFuturesClient,
    *,
    symbol: str,
    side: str,
    order_type: str,
    quantity: str | float,
    price: str | float | None = None,
    stop_price: str | float | None = None,
) -> dict:
    """
    Validate inputs, print summary, call the API, and return the response dict.
    Raises ValueError for bad inputs and BinanceAPIError for API-level failures.
    """
    # --- Validate ---
    params = validate_all(
        symbol=symbol,
        side=side,
        order_type=order_type,
        quantity=quantity,
        price=price,
        stop_price=stop_price,
    )
    logger.info("Validated order params: %s", params)

    # --- Summarise ---
    print_order_summary(params)

    # --- Send ---
    try:
        resp = client.place_order(**params)
    except BinanceAPIError as exc:
        logger.error("API error while placing order: %s", exc)
        raise
    except Exception as exc:
        logger.exception("Unexpected error while placing order")
        raise

    # --- Report ---
    print_order_response(resp)
    print("\n  ✅  Order placed successfully!\n")
    return resp