"""
bot/logging_config.py
Configures the root logger:
  • File handler  → logs/trading_bot.log  (DEBUG level, structured lines)
  • Stream handler → stdout               (INFO level, human-readable)
"""

import logging
import logging.handlers
from pathlib import Path

LOG_DIR = Path("logs")
LOG_FILE = LOG_DIR / "trading_bot.log"

_FMT_FILE = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_FMT_CONSOLE = "%(levelname)-8s  %(message)s"
_DATE_FMT = "%Y-%m-%dT%H:%M:%S"


def setup_logging(verbose: bool = False) -> None:
    """
    Call once at startup (in cli.py) before any loggers are used.

    Args:
        verbose: If True, console output is also set to DEBUG level.
    """
    LOG_DIR.mkdir(exist_ok=True)

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)  # capture everything; handlers filter

    # --- File handler (always DEBUG) ---
    fh = logging.handlers.RotatingFileHandler(
        LOG_FILE,
        maxBytes=5 * 1024 * 1024,  # 5 MB
        backupCount=3,
        encoding="utf-8",
    )
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter(_FMT_FILE, datefmt=_DATE_FMT))
    root.addHandler(fh)

    # --- Console handler ---
    ch = logging.StreamHandler()
    ch.setLevel(logging.DEBUG if verbose else logging.WARNING)
    ch.setFormatter(logging.Formatter(_FMT_CONSOLE))
    root.addHandler(ch)

    # Suppress noisy third-party libraries
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)