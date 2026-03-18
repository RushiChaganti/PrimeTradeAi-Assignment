"""
cli.py — Binance Futures Testnet trading bot CLI.

Usage:
    python cli.py place --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01
    python cli.py place --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.1 --price 3200
    python cli.py place --symbol BTCUSDT --side SELL --type STOP_MARKET --quantity 0.01 --stop-price 55000
    python cli.py --help
"""
import argparse
import sys

from bot.client import BinanceFuturesClient, BinanceAPIError
from bot.config import Config
from bot.logging_config import setup_logging
from bot.orders import place_order

# ── Friendly API error messages (mirrors Telegram bot) ────────────────────────
_ERR = {
    -1121: "Invalid symbol — check it exists on the testnet (e.g. BTCUSDT).",
    -2010: "Order rejected — insufficient balance or would immediately trigger.",
    -1111: "Quantity precision too high — use fewer decimal places.",
    -1013: "Quantity or price is outside the allowed range for this symbol.",
    -2011: "Order not found — may already be filled or cancelled.",
    -1100: "Invalid parameter sent to the API.",
}

def _api_err(e: BinanceAPIError) -> str:
    detail = _ERR.get(e.code, e.msg)
    return f"API error [{e.code}]: {detail}"


# ── Sub-command: place ────────────────────────────────────────────────────────

def cmd_place(args: argparse.Namespace) -> None:
    cfg = Config.load_binance_only()
    with BinanceFuturesClient(cfg.binance_api_key, cfg.binance_api_secret) as client:
        try:
            place_order(
                client,
                symbol=args.symbol,
                side=args.side,
                order_type=args.type,
                quantity=args.quantity,
                price=args.price,
                stop_price=args.stop_price,
            )
        except ValueError as exc:
            print(f"\n  ❌  Validation error: {exc}\n", file=sys.stderr)
            sys.exit(2)
        except BinanceAPIError as exc:
            print(f"\n  ❌  {_api_err(exc)}\n", file=sys.stderr)
            sys.exit(3)
        except Exception as exc:
            print(f"\n  ❌  Unexpected error: {exc}\n", file=sys.stderr)
            sys.exit(4)


# ── Argument parser ───────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trading_bot",
        description="Binance Futures Testnet (USDT-M) trading bot",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Print DEBUG-level logs to console as well as the log file",
    )

    sub = parser.add_subparsers(dest="command", required=True)
    place = sub.add_parser("place", help="Place a new futures order")

    place.add_argument("--symbol", "-s", required=True, metavar="SYMBOL",
                       help="Trading pair, e.g. BTCUSDT")
    place.add_argument("--side", required=True, choices=["BUY", "SELL"], type=str.upper,
                       help="BUY or SELL")
    place.add_argument("--type", "-t", required=True, dest="type",
                       choices=["MARKET", "LIMIT", "STOP_MARKET"], type=str.upper,
                       help="MARKET, LIMIT, or STOP_MARKET")
    place.add_argument("--quantity", "-q", required=True, metavar="QTY",
                       help="Order quantity in base asset, e.g. 0.01")
    place.add_argument("--price", "-p", default=None, metavar="PRICE",
                       help="Limit price — required for LIMIT orders")
    place.add_argument("--stop-price", default=None, metavar="STOP_PRICE", dest="stop_price",
                       help="Stop trigger price — required for STOP_MARKET orders")
    return parser


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    setup_logging(verbose=args.verbose)
    {"place": cmd_place}[args.command](args)

if __name__ == "__main__":
    main()