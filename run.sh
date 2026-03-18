#!/usr/bin/env bash
# =============================================================================
# run.sh — Binance Futures Testnet Trading Bot Launcher
# Supports: Linux, macOS
# Usage:
#   chmod +x run.sh
#   ./run.sh              → interactive menu
#   ./run.sh cli          → jump straight to CLI order placer
#   ./run.sh telegram     → jump straight to Telegram bot
# =============================================================================

set -euo pipefail

# ── Colours ──────────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
CYAN='\033[0;36m'; BOLD='\033[1m'; RESET='\033[0m'

info()    { echo -e "${CYAN}[INFO]${RESET}  $*"; }
success() { echo -e "${GREEN}[OK]${RESET}    $*"; }
warn()    { echo -e "${YELLOW}[WARN]${RESET}  $*"; }
error()   { echo -e "${RED}[ERROR]${RESET} $*" >&2; }
die()     { error "$*"; exit 1; }

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$SCRIPT_DIR/.venv"
ENV_FILE="$SCRIPT_DIR/.env"
REQUIREMENTS="$SCRIPT_DIR/requirements.txt"
LOG_DIR="$SCRIPT_DIR/logs"

# ── Banner ────────────────────────────────────────────────────────────────────
print_banner() {
  echo -e "${BOLD}${CYAN}"
  echo "  ╔══════════════════════════════════════════════╗"
  echo "  ║   Binance Futures Testnet  —  Trading Bot    ║"
  echo "  ╚══════════════════════════════════════════════╝"
  echo -e "${RESET}"
}

# ── Step 1: Python check ──────────────────────────────────────────────────────
check_python() {
  info "Checking Python 3 installation…"
  if command -v python3 &>/dev/null; then
    PY=$(python3 --version)
    success "Found $PY"
    PYTHON=python3
  elif command -v python &>/dev/null && python --version 2>&1 | grep -q "Python 3"; then
    PY=$(python --version)
    success "Found $PY"
    PYTHON=python
  else
    die "Python 3 is not installed. Install it from https://python.org and re-run."
  fi
}

# ── Step 2: Virtual environment ───────────────────────────────────────────────
setup_venv() {
  if [ -d "$VENV_DIR" ]; then
    info "Virtual environment already exists — skipping creation."
  else
    info "Creating virtual environment at .venv …"
    $PYTHON -m venv "$VENV_DIR"
    success "Virtual environment created."
  fi

  # Activate
  # shellcheck source=/dev/null
  source "$VENV_DIR/bin/activate"
  success "Virtual environment activated."
}

# ── Step 3: Dependencies ──────────────────────────────────────────────────────
install_deps() {
  info "Installing / verifying dependencies from requirements.txt …"
  pip install --quiet --upgrade pip
  pip install --quiet -r "$REQUIREMENTS"
  success "Dependencies up to date."
}

# ── Step 4: .env validation ───────────────────────────────────────────────────
check_env() {
  if [ ! -f "$ENV_FILE" ]; then
    warn ".env file not found. Creating one from .env.example …"
    if [ -f "$SCRIPT_DIR/.env.example" ]; then
      cp "$SCRIPT_DIR/.env.example" "$ENV_FILE"
      warn "Please edit .env and fill in your credentials, then re-run this script."
      echo ""
      echo -e "  ${BOLD}Required variables:${RESET}"
      echo "    BINANCE_TESTNET_API_KEY"
      echo "    BINANCE_TESTNET_API_SECRET"
      echo "    TELEGRAM_BOT_TOKEN       (only for Telegram mode)"
      echo "    TELEGRAM_ALLOWED_USERS   (only for Telegram mode)"
      echo ""
      read -rp "  Open .env in your default editor now? [y/N] " ans
      if [[ "$ans" =~ ^[Yy]$ ]]; then
        ${EDITOR:-nano} "$ENV_FILE"
      fi
    else
      die ".env.example also missing. Please create a .env file manually."
    fi
  fi

  # Source and verify keys
  set -a; source "$ENV_FILE"; set +a

  local missing=()
  [[ -z "${BINANCE_TESTNET_API_KEY:-}" ]]    && missing+=("BINANCE_TESTNET_API_KEY")
  [[ -z "${BINANCE_TESTNET_API_SECRET:-}" ]] && missing+=("BINANCE_TESTNET_API_SECRET")

  if [ ${#missing[@]} -gt 0 ]; then
    error "Missing required .env values:"
    for v in "${missing[@]}"; do echo "    • $v"; done
    die "Fill them in and re-run."
  fi

  success ".env loaded and validated."
}

# ── Step 5: Log directory ─────────────────────────────────────────────────────
ensure_logs() {
  mkdir -p "$LOG_DIR"
  success "Log directory ready → $LOG_DIR"
}

# ── Mode: CLI ─────────────────────────────────────────────────────────────────
run_cli() {
  echo ""
  echo -e "${BOLD}── CLI Order Placer ──────────────────────────────${RESET}"
  echo ""
  echo "  Examples:"
  echo "    MARKET : python cli.py place --symbol BTCUSDT --side BUY  --type MARKET --quantity 0.01"
  echo "    LIMIT  : python cli.py place --symbol ETHUSDT --side SELL --type LIMIT  --quantity 0.1 --price 3200"
  echo "    STOP   : python cli.py place --symbol BTCUSDT --side SELL --type STOP_MARKET --quantity 0.01 --stop-price 55000"
  echo ""

  # Interactive prompt
  echo -e "${BOLD}Build your order interactively:${RESET}"

  read -rp "  Symbol   (e.g. BTCUSDT)        : " symbol
  read -rp "  Side     [BUY/SELL]            : " side
  read -rp "  Type     [MARKET/LIMIT/STOP_MARKET] : " type
  read -rp "  Quantity (e.g. 0.01)           : " qty

  price_arg=""
  stop_arg=""
  type_upper="${type^^}"

  if [[ "$type_upper" == "LIMIT" ]]; then
    read -rp "  Limit Price                    : " price
    price_arg="--price $price"
  elif [[ "$type_upper" == "STOP_MARKET" ]]; then
    read -rp "  Stop Price                     : " stop_price
    stop_arg="--stop-price $stop_price"
  fi

  echo ""
  info "Running order…"
  # shellcheck disable=SC2086
  python "$SCRIPT_DIR/cli.py" place \
    --symbol "$symbol" \
    --side   "$side" \
    --type   "$type" \
    --quantity "$qty" \
    $price_arg $stop_arg
}

# ── Mode: Telegram ────────────────────────────────────────────────────────────
run_telegram() {
  # Check Telegram-specific vars
  if [[ -z "${TELEGRAM_BOT_TOKEN:-}" ]]; then
    die "TELEGRAM_BOT_TOKEN is not set in .env. Add it and re-run."
  fi
  if [[ -z "${TELEGRAM_ALLOWED_USERS:-}" ]]; then
    warn "TELEGRAM_ALLOWED_USERS is not set — the bot will be open to everyone!"
  fi

  info "Starting Telegram bot (press Ctrl+C to stop) …"
  echo ""
  python "$SCRIPT_DIR/telegram_bot.py"
}

# ── Main menu ─────────────────────────────────────────────────────────────────
main_menu() {
  echo -e "${BOLD}  Select mode:${RESET}"
  echo "    1)  CLI  — place a single order now"
  echo "    2)  Telegram bot — run the persistent bot"
  echo "    q)  Quit"
  echo ""
  read -rp "  Choice [1/2/q]: " choice

  case "$choice" in
    1|cli)      run_cli ;;
    2|telegram) run_telegram ;;
    q|Q)        echo "Goodbye."; exit 0 ;;
    *)          warn "Invalid choice '$choice'"; main_menu ;;
  esac
}

# ── Entry ─────────────────────────────────────────────────────────────────────
print_banner
check_python
setup_venv
install_deps
check_env
ensure_logs
echo ""

case "${1:-menu}" in
  cli)      run_cli ;;
  telegram) run_telegram ;;
  menu|*)   main_menu ;;
esac