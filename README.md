# Binance Futures Testnet Trading Bot

A Python CLI + Telegram bot for placing orders on the Binance USDT-M Futures Testnet.

---

## Project Structure

```
trading_bot/
├── bot/
│   ├── client.py            # HTTP client + auth
│   ├── config.py            # .env loader
│   ├── orders.py            # order logic
│   ├── validators.py        # input validation
│   ├── logging_config.py    # logging setup
│   └── telegram_bot.py      # Telegram bot
├── cli.py                   # CLI entry point
├── telegram_bot.py          # Telegram entry point
├── run.sh                   # Linux/macOS launcher
├── run.ps1                  # Windows launcher
├── .env                     # your secrets — never commit
├── .env.example             # safe template to commit
└── requirements.txt
```

---

## Setup

### 1 — Get Binance Testnet credentials

1. Go to [testnet.binancefuture.com](https://testnet.binancefuture.com) and log in with GitHub
2. Go to **API Management** → **Generate Key**
3. Copy the **API Key** and **Secret Key** (secret is shown only once)

### 2 — Configure `.env`

```bash
cp .env.example .env
```

Fill in your values:

```bash
BINANCE_TESTNET_API_KEY=your_key
BINANCE_TESTNET_API_SECRET=your_secret

TELEGRAM_BOT_TOKEN=your_bot_token        # Telegram only
TELEGRAM_ALLOWED_USERS=123456789         # comma-separated user IDs
```

> Get your Telegram bot token from [@BotFather](https://t.me/BotFather) → `/newbot`
> Get your user ID from [@userinfobot](https://t.me/userinfobot)

### 3 — Run

The launcher scripts handle venv creation, dependency installation, and `.env` validation automatically.

**Linux / macOS:**
```bash
chmod +x run.sh
./run.sh              # interactive menu
./run.sh cli          # CLI mode directly
./run.sh telegram     # Telegram mode directly
```

**Windows:**
```powershell
# First time only:
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned

.\run.ps1             # interactive menu
.\run.ps1 cli
.\run.ps1 telegram
```

---

## CLI

```bash
python cli.py place --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01
```

| Option | Required | Notes |
|---|---|---|
| `--symbol` | ✅ | e.g. `BTCUSDT` |
| `--side` | ✅ | `BUY` or `SELL` |
| `--type` | ✅ | `MARKET`, `LIMIT`, or `STOP_MARKET` |
| `--quantity` | ✅ | base asset amount |
| `--price` | LIMIT only | limit price |
| `--stop-price` | STOP_MARKET only | trigger price |
| `--verbose` | ❌ | print DEBUG logs to console |

**Examples:**
```bash
# Market order
python cli.py place --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01

# Limit order
python cli.py place --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.1 --price 3200

# Stop market order
python cli.py place --symbol BTCUSDT --side SELL --type STOP_MARKET --quantity 0.01 --stop-price 55000
```

---

## Telegram Bot

```bash
python telegram_bot.py
```

### Commands

| Command | Description |
|---|---|
| `/start` | Welcome message |
| `/help` | Full command list |
| `/order` | Place an order (guided, step-by-step) |
| `/orders` | List open orders — optionally `/orders BTCUSDT` |
| `/cancelorder` | Cancel an order — or inline: `/cancelorder BTCUSDT 123456` |
| `/price BTCUSDT` | Live price of any symbol |
| `/watch` | Set a price alert (guided) |
| `/unwatch BTCUSDT` | Remove a price alert |
| `/balance` | USDT wallet balance |
| `/positions` | Open positions with PnL |
| `/logs` | Last 20 log lines — or `/logs 50` for more |
| `/status` | Bot uptime + active watchers |
| `/cancel` | Abort current operation |

> Any unrecognised message shows `/help` automatically.

### Order flow
```
/order → symbol → [BUY/SELL] → [MARKET/LIMIT/STOP_MARKET]
       → quantity → price (if LIMIT) → stop price (if STOP_MARKET)
       → [✅ Confirm / ❌ Cancel] → result
```

### Price watcher
```
/watch → symbol → target price → [📈 ABOVE / 📉 BELOW]
       → bot polls every 10s → alerts you when price crosses target
```

---

## Logging

Logs are written to `logs/trading_bot.log` (rotating, 5 MB × 3 files).

```
2025-07-10T11:02:01 | INFO  | Placing order → {symbol: BTCUSDT, side: BUY ...}
2025-07-10T11:02:02 | INFO  | Order response ← {orderId: 4201839271, status: FILLED ...}
```

Use `--verbose` (CLI) or `/logs` (Telegram) to view logs without opening the file.

---

## Assumptions

- Testnet only — base URL is `https://testnet.binancefuture.com`
- Supported order types: `MARKET`, `LIMIT`, `STOP_MARKET`
- LIMIT orders use `timeInForce: GTC` by default
- Credentials are loaded from `.env` only — never hard-coded