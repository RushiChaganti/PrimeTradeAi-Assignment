"""Telegram bot for Binance Futures Testnet."""
from __future__ import annotations
import asyncio, logging
from datetime import datetime, timezone
from pathlib import Path
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application, CallbackQueryHandler, CommandHandler,
    ContextTypes, ConversationHandler, MessageHandler, filters,
)
from bot.client import BinanceFuturesClient, BinanceAPIError
from bot.config import Config
from bot.validators import validate_price, validate_quantity, validate_stop_price, validate_symbol

logger = logging.getLogger("trading_bot.telegram")
LOG_FILE = Path("logs/trading_bot.log")
MD = ParseMode.MARKDOWN
BOT_START = datetime.now(timezone.utc)

# Conversation states
(ASK_SYMBOL, ASK_SIDE, ASK_TYPE, ASK_QUANTITY,
 ASK_PRICE, ASK_STOP_PRICE, CONFIRM,
 WATCH_SYMBOL, WATCH_TARGET, WATCH_DIRECTION,
 CANCEL_ORDER_ID) = range(11)
UD = "order"

# Friendly API error messages
_ERR = {
    -1121: "Invalid symbol — check it exists on the testnet (e.g. BTCUSDT).",
    -2010: "Order rejected — insufficient balance or would immediately trigger.",
    -1111: "Quantity precision too high — use fewer decimal places.",
    -1013: "Quantity or price is outside the allowed range for this symbol.",
    -2011: "Order not found — may already be filled or cancelled.",
    -1100: "Invalid parameter sent to the API.",
}

HELP_TEXT = (
    "📖 *Command Reference*\n\n"
    "*Orders*\n"
    "  /order        — guided order placement \\(MARKET / LIMIT / STOP\\_MARKET\\)\n"
    "  /orders       — list all open orders\n"
    "  /cancelorder  — cancel an open order by ID\n\n"
    "*Market Data*\n"
    "  /price        — live price of any symbol\n"
    "  /watch        — alert when symbol price crosses your target\n"
    "  /unwatch      — stop watching a symbol\n\n"
    "*Account*\n"
    "  /balance      — USDT wallet balance\n"
    "  /positions    — open positions with unrealised PnL\n\n"
    "*Bot*\n"
    "  /logs         — tail the last N lines of trading\\_bot\\.log\n"
    "  /status       — bot uptime \\+ active watchers\n"
    "  /cancel       — abort current conversation\n"
    "  /help         — full command reference\n\n"
    "_Any other text shows this help automatically\\._"
)

# ── Shared utils ──────────────────────────────────────────────────────────────

def _c(cfg: Config) -> BinanceFuturesClient:
    return BinanceFuturesClient(cfg.binance_api_key, cfg.binance_api_secret)

def _kbd(rows: list[list[str]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton(t, callback_data=t) for t in r] for r in rows])

def _allowed(cfg: Config, upd: Update) -> bool:
    uid = upd.effective_user.id
    if cfg.telegram_allowed_users and uid not in cfg.telegram_allowed_users:
        logger.warning("Unauthorised uid=%s", uid); return False
    return True

def _err(e: BinanceAPIError) -> str:
    return f"❌ *Error {e.code}*\n{_ERR.get(e.code, e.msg)}"

def _uptime() -> str:
    s = int((datetime.now(timezone.utc) - BOT_START).total_seconds())
    h, r = divmod(s, 3600); m, s = divmod(r, 60)
    return f"{h}h {m}m {s}s"

async def _reply(upd: Update, text: str, **kw) -> None:
    await upd.effective_message.reply_text(text, parse_mode=MD, **kw)

async def _send_help(upd: Update, prefix: str = "") -> None:
    await _reply(upd, (prefix + "\n\n" if prefix else "") + HELP_TEXT)

# ── Auth + error handlers ─────────────────────────────────────────────────────

async def fallback_help(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    logger.debug("Unknown msg uid=%s: %s", upd.effective_user.id, upd.message.text)
    await _send_help(upd, "I didn't understand that.")

async def error_handler(upd: object, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Unhandled: %s", ctx.error)
    if isinstance(upd, Update) and upd.effective_message:
        await upd.effective_message.reply_text("⚠️ Unexpected error logged. Use /cancel to reset.")

# ── Simple commands ───────────────────────────────────────────────────────────

async def cmd_start(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not _allowed(ctx.bot_data["cfg"], upd): return await _reply(upd, "⛔ Not authorised.")
    await _reply(upd, "👋 *Binance Futures Testnet Bot*\n\nUse /help to see all commands.")

async def cmd_help(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    await _send_help(upd)

async def cmd_status(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not _allowed(ctx.bot_data["cfg"], upd): return
    w = ctx.bot_data.get("watchers", {})
    lines = [f"  {'📈' if v['direction']=='above' else '📉'} `{v['symbol']}` {v['direction']} `{v['target']:,.4f}`" for v in w.values()]
    await _reply(upd, f"🤖 *Status*\n  Uptime: `{_uptime()}`\n  Network: Testnet\n\n*Watchers ({len(w)}):*\n" + ("\n".join(lines) or "  _None_"))

async def cmd_logs(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not _allowed(ctx.bot_data["cfg"], upd): return
    n = min(int(ctx.args[0]), 50) if ctx.args and ctx.args[0].isdigit() else 20
    if not LOG_FILE.exists(): return await upd.message.reply_text("📭 No log file yet.")
    lines = LOG_FILE.read_text(encoding="utf-8").splitlines()
    text = f"📄 Last {min(n,len(lines))} lines:\n\n" + "\n".join(lines[-n:])
    await upd.message.reply_text(text[-4000:] if len(text) > 4000 else text)

async def cmd_unwatch(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not _allowed(ctx.bot_data["cfg"], upd): return
    if not ctx.args: return await _reply(upd, "Usage: `/unwatch BTCUSDT`")
    key = f"{upd.effective_chat.id}:{ctx.args[0].upper()}"
    if key in ctx.bot_data.get("watchers", {}):
        del ctx.bot_data["watchers"][key]; await _reply(upd, f"🗑 Watcher removed.")
    else:
        await _reply(upd, "⚠️ No active watcher found. Use /status to see all watchers.")

# ── Account commands ──────────────────────────────────────────────────────────

async def _account_cmd(upd: Update, cfg: Config, builder) -> None:
    """Generic pattern: fetch account, extract data, reply."""
    msg = await upd.message.reply_text("⏳ Fetching…")
    try:
        with _c(cfg) as client: data = client.get_account()
        text = builder(data)
    except BinanceAPIError as e: text = _err(e)
    except Exception: logger.exception("Account cmd error"); text = "❌ Unexpected error — check /logs."
    await msg.edit_text(text, parse_mode=MD)

async def cmd_balance(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not _allowed(ctx.bot_data["cfg"], upd): return
    def build(data):
        assets = [a for a in data.get("assets", []) if float(a.get("walletBalance", 0)) > 0]
        if not assets: return "💰 No balances found."
        return "💰 *Balances*\n" + "\n".join(
            f"  `{a['asset']:<6}` wallet:`{float(a['walletBalance']):.4f}` PnL:`{float(a.get('unrealizedProfit',0)):+.4f}`"
            for a in assets)
    await _account_cmd(upd, ctx.bot_data["cfg"], build)

async def cmd_positions(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not _allowed(ctx.bot_data["cfg"], upd): return
    def build(data):
        pos = [p for p in data.get("positions", []) if float(p.get("positionAmt", 0)) != 0]
        if not pos: return "📭 No open positions."
        return "📊 *Positions*\n" + "\n".join(
            f"  *{p['symbol']}* {'LONG 🟢' if float(p['positionAmt'])>0 else 'SHORT 🔴'}\n"
            f"    Qty:`{p['positionAmt']}` Entry:`{float(p['entryPrice']):.4f}` PnL:`{float(p.get('unrealizedProfit',0)):+.4f}`"
            for p in pos)
    await _account_cmd(upd, ctx.bot_data["cfg"], build)

async def cmd_price(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not _allowed(ctx.bot_data["cfg"], upd): return
    if not ctx.args: return await _reply(upd, "Usage: `/price BTCUSDT`")
    try: symbol = validate_symbol(ctx.args[0])
    except ValueError as e: return await _reply(upd, f"⚠️ *Invalid symbol*\n{e}")
    msg = await upd.message.reply_text(f"⏳ Fetching `{symbol}`…", parse_mode=MD)
    try:
        with _c(ctx.bot_data["cfg"]) as client: price = float(client.get_ticker_price(symbol)["price"])
        await msg.edit_text(f"💹 *{symbol}*\n  Price: `{price:,.4f} USDT`", parse_mode=MD)
    except BinanceAPIError as e: await msg.edit_text(_err(e), parse_mode=MD)
    except Exception: logger.exception("Price error"); await msg.edit_text("❌ Unexpected error.")

async def cmd_orders(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not _allowed(ctx.bot_data["cfg"], upd): return
    symbol = ctx.args[0].upper() if ctx.args else None
    msg = await upd.message.reply_text("⏳ Fetching orders…")
    try:
        with _c(ctx.bot_data["cfg"]) as client: orders = client.get_open_orders(symbol=symbol)
        if not orders: text = "📭 No open orders."
        else:
            rows = [f"  `{o['orderId']}` *{o['symbol']}* {o['side']} {o['type']} qty:`{o['origQty']}`" + (f" price:`{o['price']}`" if float(o.get("price",0))>0 else "") for o in orders[:10]]
            text = f"📋 *Open Orders ({len(orders)})*\n" + "\n".join(rows) + (f"\n_…and {len(orders)-10} more_" if len(orders)>10 else "")
    except BinanceAPIError as e: text = _err(e)
    except Exception: logger.exception("Orders error"); text = "❌ Unexpected error."
    await msg.edit_text(text, parse_mode=MD)

# ── /order conversation ───────────────────────────────────────────────────────

async def cmd_order(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    if not _allowed(ctx.bot_data["cfg"], upd): return ConversationHandler.END
    ctx.user_data[UD] = {}
    await _reply(upd, "📝 *New Order*\n\nEnter symbol _(e.g. `BTCUSDT`)_:")
    return ASK_SYMBOL

async def got_symbol(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    try: sym = validate_symbol(upd.message.text.strip())
    except ValueError as e:
        await _reply(upd, f"⚠️ *Invalid symbol*\n{e}\n\nTry again:"); return ASK_SYMBOL
    ctx.user_data[UD]["symbol"] = sym
    await _reply(upd, f"Symbol: `{sym}`\n\nChoose side:", reply_markup=_kbd([["BUY","SELL"]]))
    return ASK_SIDE

async def got_side(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    q = upd.callback_query; await q.answer()
    ctx.user_data[UD]["side"] = q.data
    await q.edit_message_text(f"Side: `{q.data}`\n\nChoose type:", parse_mode=MD,
                               reply_markup=_kbd([["MARKET","LIMIT","STOP_MARKET"]]))
    return ASK_TYPE

async def got_type(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    q = upd.callback_query; await q.answer()
    ctx.user_data[UD]["type"] = q.data
    await q.edit_message_text(f"Type: `{q.data}`\n\nEnter quantity _(e.g. `0.01`)_:", parse_mode=MD)
    return ASK_QUANTITY

async def got_quantity(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    try: qty = validate_quantity(upd.message.text.strip())
    except ValueError as e:
        await _reply(upd, f"⚠️ *Invalid quantity*\n{e}\n\nTry again:"); return ASK_QUANTITY
    ctx.user_data[UD]["quantity"] = qty
    t = ctx.user_data[UD]["type"]
    if t == "LIMIT":   await _reply(upd, f"Qty: `{qty}`\n\nEnter limit price:"); return ASK_PRICE
    if t == "STOP_MARKET": await _reply(upd, f"Qty: `{qty}`\n\nEnter stop price:"); return ASK_STOP_PRICE
    return await _show_confirm(upd, ctx)

async def got_price(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    try: ctx.user_data[UD]["price"] = validate_price(upd.message.text.strip(), "LIMIT")
    except ValueError as e:
        await _reply(upd, f"⚠️ *Invalid price*\n{e}\n\nTry again:"); return ASK_PRICE
    return await _show_confirm(upd, ctx)

async def got_stop_price(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    try: ctx.user_data[UD]["stopPrice"] = validate_stop_price(upd.message.text.strip(), "STOP_MARKET")
    except ValueError as e:
        await _reply(upd, f"⚠️ *Invalid stop price*\n{e}\n\nTry again:"); return ASK_STOP_PRICE
    return await _show_confirm(upd, ctx)

async def _show_confirm(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    d = ctx.user_data[UD]
    lines = ["📋 *Order Summary*",
             f"  Symbol : `{d['symbol']}`", f"  Side   : `{d['side']}`",
             f"  Type   : `{d['type']}`",   f"  Qty    : `{d['quantity']}`"]
    if d.get("price"):     lines.append(f"  Price  : `{d['price']}`")
    if d.get("stopPrice"): lines.append(f"  Stop   : `{d['stopPrice']}`")
    text = "\n".join(lines) + "\n\nConfirm order?"
    kb = _kbd([["✅ Confirm","❌ Cancel"]])
    if upd.callback_query: await upd.callback_query.edit_message_text(text, parse_mode=MD, reply_markup=kb)
    else: await upd.message.reply_text(text, parse_mode=MD, reply_markup=kb)
    return CONFIRM

async def got_confirm(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    q = upd.callback_query; await q.answer()
    if q.data == "❌ Cancel":
        ctx.user_data.pop(UD, None); await q.edit_message_text("🚫 Order cancelled.")
        return ConversationHandler.END
    d = ctx.user_data[UD]; await q.edit_message_text("⏳ Placing order…")
    try:
        with _c(ctx.bot_data["cfg"]) as client:
            resp = client.place_order(symbol=d["symbol"], side=d["side"], type=d["type"],
                                      quantity=d["quantity"], price=d.get("price"),
                                      stopPrice=d.get("stopPrice"),
                                      timeInForce="GTC" if d["type"]=="LIMIT" else None)
        avg = resp.get("avgPrice") or resp.get("price") or "—"
        logger.info("Order placed uid=%s id=%s", upd.effective_user.id, resp.get("orderId"))
        await q.edit_message_text(
            f"✅ *Order Placed*\n  ID:`{resp['orderId']}` Status:`{resp['status']}`\n"
            f"  Executed:`{resp['executedQty']}/{resp['origQty']}` AvgPrice:`{avg}`", parse_mode=MD)
    except BinanceAPIError as e:
        logger.error("Order error uid=%s: %s", upd.effective_user.id, e)
        await q.edit_message_text(_err(e), parse_mode=MD)
    except Exception:
        logger.exception("Order unexpected uid=%s", upd.effective_user.id)
        await q.edit_message_text("❌ Unexpected error — check /logs.")
    ctx.user_data.pop(UD, None); return ConversationHandler.END

# ── /watch conversation ───────────────────────────────────────────────────────

async def cmd_watch(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    if not _allowed(ctx.bot_data["cfg"], upd): return ConversationHandler.END
    ctx.user_data["watch"] = {}
    await _reply(upd, "👁 *Price Alert*\n\nEnter symbol to watch _(e.g. `BTCUSDT`)_:")
    return WATCH_SYMBOL

async def watch_got_symbol(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    try: ctx.user_data["watch"]["symbol"] = validate_symbol(upd.message.text.strip())
    except ValueError as e:
        await _reply(upd, f"⚠️ *Invalid symbol*\n{e}\n\nTry again:"); return WATCH_SYMBOL
    await _reply(upd, f"Symbol: `{ctx.user_data['watch']['symbol']}`\n\nEnter target price:")
    return WATCH_TARGET

async def watch_got_target(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        t = float(upd.message.text.strip())
        assert t > 0
        ctx.user_data["watch"]["target"] = t
    except (ValueError, AssertionError):
        await _reply(upd, "⚠️ Enter a valid positive price:"); return WATCH_TARGET
    await _reply(upd, f"Target: `{t:,.4f}`\n\nAlert when:", reply_markup=_kbd([["📈 ABOVE target","📉 BELOW target"]]))
    return WATCH_DIRECTION

async def watch_got_direction(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    q = upd.callback_query; await q.answer()
    w = ctx.user_data["watch"]
    w["direction"] = "above" if "ABOVE" in q.data else "below"
    w["chat_id"] = upd.effective_chat.id
    ctx.bot_data.setdefault("watchers", {})[f"{w['chat_id']}:{w['symbol']}"] = w
    arrow = "📈" if w["direction"] == "above" else "📉"
    logger.info("Watcher set: %s %s %.4f uid=%s", w["symbol"], w["direction"], w["target"], upd.effective_user.id)
    await q.edit_message_text(
        f"{arrow} *Alert set!*\n  `{w['symbol']}` goes *{w['direction']}* `{w['target']:,.4f}`\n\n_/unwatch {w['symbol']} to remove_",
        parse_mode=MD)
    return ConversationHandler.END

async def _watcher_loop(app: Application) -> None:
    cfg: Config = app.bot_data["cfg"]
    logger.info("Watcher loop started.")
    while True:
        await asyncio.sleep(10)
        watchers = app.bot_data.get("watchers", {})
        if not watchers: continue
        triggered = []
        try:
            with _c(cfg) as client:
                for key, w in list(watchers.items()):
                    try:
                        price = float(client.get_ticker_price(w["symbol"])["price"])
                        if (w["direction"]=="above" and price>=w["target"]) or (w["direction"]=="below" and price<=w["target"]):
                            triggered.append((key, w, price))
                    except Exception: pass
        except Exception: logger.exception("Watcher loop error"); continue
        for key, w, price in triggered:
            arrow = "📈" if w["direction"]=="above" else "📉"
            try:
                await app.bot.send_message(chat_id=w["chat_id"], parse_mode=MD,
                    text=f"{arrow} *Alert!* `{w['symbol']}` is `{price:,.4f}` ({w['direction']} target `{w['target']:,.4f}`)\n\n_Use /order to act._")
                logger.info("Alert fired: %s %.4f", w["symbol"], price)
            except Exception: logger.exception("Alert send failed: %s", w["symbol"])
            del app.bot_data["watchers"][key]

# ── /cancelorder conversation ─────────────────────────────────────────────────

async def cmd_cancelorder(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    if not _allowed(ctx.bot_data["cfg"], upd): return ConversationHandler.END
    if ctx.args and len(ctx.args) == 2: return await _do_cancel(upd, ctx, ctx.args[0].upper(), ctx.args[1])
    await _reply(upd, "Enter `SYMBOL ORDERID` _(e.g. `BTCUSDT 4201839271`)_:"); return CANCEL_ORDER_ID

async def cancelorder_got_id(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    parts = upd.message.text.strip().split()
    if len(parts) != 2:
        await _reply(upd, "⚠️ Format: `SYMBOL ORDERID` — try again:"); return CANCEL_ORDER_ID
    return await _do_cancel(upd, ctx, parts[0].upper(), parts[1])

async def _do_cancel(upd: Update, ctx: ContextTypes.DEFAULT_TYPE, symbol: str, order_id: str) -> int:
    try: symbol = validate_symbol(symbol)
    except ValueError as e:
        await _reply(upd, f"⚠️ *Invalid symbol*\n{e}"); return ConversationHandler.END
    if not order_id.isdigit():
        await _reply(upd, "⚠️ Order ID must be a number."); return ConversationHandler.END
    msg = await upd.effective_message.reply_text(f"⏳ Cancelling `{order_id}`…", parse_mode=MD)
    try:
        with _c(ctx.bot_data["cfg"]) as client: resp = client.cancel_order(symbol, int(order_id))
        logger.info("Cancelled %s %s", symbol, order_id)
        await msg.edit_text(f"🗑 *Cancelled* `{resp['orderId']}` — Status: `{resp['status']}`", parse_mode=MD)
    except BinanceAPIError as e: await msg.edit_text(_err(e), parse_mode=MD)
    except Exception: logger.exception("Cancel error"); await msg.edit_text("❌ Unexpected error.")
    return ConversationHandler.END

async def cmd_cancel(upd: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    ctx.user_data.pop(UD, None); ctx.user_data.pop("watch", None)
    await upd.message.reply_text("🚫 Operation cancelled."); return ConversationHandler.END

# ── App builder ───────────────────────────────────────────────────────────────

def _conv(entry, states, cancel_only=False) -> ConversationHandler:
    fb = [CommandHandler("cancel", cmd_cancel)]
    if not cancel_only:
        fb.append(MessageHandler(filters.TEXT & ~filters.COMMAND, fallback_help))
    return ConversationHandler(entry_points=entry, states=states, fallbacks=fb,
                                allow_reentry=True, per_message=False)

def build_app(cfg: Config) -> Application:
    app = Application.builder().token(cfg.telegram_bot_token).build()
    app.bot_data.update({"cfg": cfg, "watchers": {}})

    TXT = filters.TEXT & ~filters.COMMAND
    convs = [
        _conv([CommandHandler("order", cmd_order)], {
            ASK_SYMBOL:     [MessageHandler(TXT, got_symbol)],
            ASK_SIDE:       [CallbackQueryHandler(got_side)],
            ASK_TYPE:       [CallbackQueryHandler(got_type)],
            ASK_QUANTITY:   [MessageHandler(TXT, got_quantity)],
            ASK_PRICE:      [MessageHandler(TXT, got_price)],
            ASK_STOP_PRICE: [MessageHandler(TXT, got_stop_price)],
            CONFIRM:        [CallbackQueryHandler(got_confirm)],
        }),
        _conv([CommandHandler("watch", cmd_watch)], {
            WATCH_SYMBOL:    [MessageHandler(TXT, watch_got_symbol)],
            WATCH_TARGET:    [MessageHandler(TXT, watch_got_target)],
            WATCH_DIRECTION: [CallbackQueryHandler(watch_got_direction)],
        }),
        _conv([CommandHandler("cancelorder", cmd_cancelorder)], {
            CANCEL_ORDER_ID: [MessageHandler(TXT, cancelorder_got_id)],
        }),
    ]

    for cmd, fn in [("start",cmd_start),("help",cmd_help),("price",cmd_price),
                    ("balance",cmd_balance),("positions",cmd_positions),("orders",cmd_orders),
                    ("logs",cmd_logs),("status",cmd_status),("unwatch",cmd_unwatch)]:
        app.add_handler(CommandHandler(cmd, fn))

    for conv in convs: app.add_handler(conv)
    app.add_handler(MessageHandler(TXT, fallback_help))   # catch-all — must be last
    app.add_error_handler(error_handler)
    return app

def run(cfg: Config) -> None:
    logger.info("Starting Telegram bot…")
    app = build_app(cfg)
    async def post_init(application: Application) -> None:
        asyncio.create_task(_watcher_loop(application))
    app.post_init = post_init
    app.run_polling(drop_pending_updates=True)