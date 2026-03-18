"""
telegram_bot.py
Run this to start the Telegram bot interface.

    python telegram_bot.py
"""

from bot.config import Config
from bot.logging_config import setup_logging
from bot.telegram_bot import run

if __name__ == "__main__":
    setup_logging(verbose=False)
    cfg = Config.load()
    run(cfg)