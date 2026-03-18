"""
bot/client.py
Low-level HTTP wrapper for the Binance Futures Testnet REST API.
Handles authentication (HMAC-SHA256), request signing, and raw HTTP I/O.
"""

import hashlib
import hmac
import logging
import time
from typing import Any
from urllib.parse import urlencode

import httpx

logger = logging.getLogger("trading_bot.client")

BASE_URL = "https://testnet.binancefuture.com"


class BinanceAPIError(Exception):
    """Raised when the Binance API returns a non-2xx response or an error payload."""

    def __init__(self, code: int, msg: str) -> None:
        self.code = code
        self.msg = msg
        super().__init__(f"Binance API error {code}: {msg}")


class BinanceFuturesClient:
    """
    Thin, reusable wrapper around the Binance USDT-M Futures REST API.

    All signed endpoints are handled automatically; callers just pass
    plain parameter dicts — timestamps and signatures are injected here.
    """

    def __init__(self, api_key: str, api_secret: str, timeout: float = 10.0) -> None:
        self._api_key = api_key
        self._api_secret = api_secret.encode()
        self._http = httpx.Client(
            base_url=BASE_URL,
            timeout=timeout,
            headers={
                "X-MBX-APIKEY": api_key,
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _sign(self, params: dict) -> str:
        query = urlencode(params)
        return hmac.new(self._api_secret, query.encode(), hashlib.sha256).hexdigest()

    def _signed_params(self, params: dict) -> dict:
        params["timestamp"] = int(time.time() * 1000)
        params["signature"] = self._sign(params)
        return params

    def _handle_response(self, resp: httpx.Response) -> Any:
        logger.debug("HTTP %s %s → %d", resp.request.method, resp.request.url, resp.status_code)
        try:
            data = resp.json()
        except Exception:
            resp.raise_for_status()
            return resp.text

        if isinstance(data, dict) and "code" in data and data["code"] != 200:
            # Binance error envelope: {"code": -XXXX, "msg": "..."}
            raise BinanceAPIError(data["code"], data.get("msg", "unknown error"))

        resp.raise_for_status()
        return data

    # ------------------------------------------------------------------
    # Public API methods
    # ------------------------------------------------------------------

    def get_exchange_info(self) -> dict:
        """Fetch exchange metadata (symbol rules, filters, etc.)."""
        resp = self._http.get("/fapi/v1/exchangeInfo")
        return self._handle_response(resp)

    def get_account(self) -> dict:
        """Fetch account balances and positions (signed)."""
        params = self._signed_params({})
        resp = self._http.get("/fapi/v2/account", params=params)
        return self._handle_response(resp)

    def place_order(self, **kwargs) -> dict:
        """
        POST /fapi/v1/order (signed).

        Callers pass keyword arguments that map 1-to-1 with Binance
        order parameters (symbol, side, type, quantity, price, …).
        """
        params = self._signed_params({k: v for k, v in kwargs.items() if v is not None})
        logger.info("Placing order → %s", {k: v for k, v in params.items() if k != "signature"})
        resp = self._http.post("/fapi/v1/order", data=params)
        result = self._handle_response(resp)
        logger.info("Order response ← %s", result)
        return result

    def cancel_order(self, symbol: str, order_id: int) -> dict:
        """Cancel an open order by orderId (signed)."""
        params = self._signed_params({"symbol": symbol, "orderId": order_id})
        resp = self._http.delete("/fapi/v1/order", params=params)
        return self._handle_response(resp)

    def get_order(self, symbol: str, order_id: int) -> dict:
        """Query a single order's current state (signed)."""
        params = self._signed_params({"symbol": symbol, "orderId": order_id})
        resp = self._http.get("/fapi/v1/order", params=params)
        return self._handle_response(resp)

    def get_ticker_price(self, symbol: str) -> dict:
        """Fetch the latest mark/index price for a symbol (unsigned)."""
        resp = self._http.get("/fapi/v1/ticker/price", params={"symbol": symbol})
        return self._handle_response(resp)

    def get_open_orders(self, symbol: str | None = None) -> list:
        """Fetch all open orders, optionally filtered by symbol (signed)."""
        params = self._signed_params({"symbol": symbol} if symbol else {})
        resp = self._http.get("/fapi/v1/openOrders", params=params)
        return self._handle_response(resp)

    def close(self) -> None:
        self._http.close()

    # Context-manager support
    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()