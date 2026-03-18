"""
bot/config.py
Single source of truth for all configuration.
Loads .env automatically so callers never call load_dotenv() themselves.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Load .env from the project root (one level above this file)
load_dotenv(Path(__file__).parent.parent / ".env")


def _require(key: str) -> str:
    val = os.getenv(key, "").strip()
    if not val:
        print(
            f"\n  ❌  Missing required config: '{key}'\n"
            f"  Add it to your .env file or export it as an environment variable.\n",
            file=sys.stderr,
        )
        sys.exit(1)
    return val


def _optional(key: str, default: str = "") -> str:
    return os.getenv(key, default).strip()


@dataclass(frozen=True)
class Config:
    binance_api_key: str
    binance_api_secret: str
    telegram_bot_token: str
    telegram_allowed_users: set[int] = field(default_factory=set)

    @classmethod
    def load(cls) -> "Config":
        raw_users = _optional("TELEGRAM_ALLOWED_USERS", "")
        allowed: set[int] = set()
        if raw_users:
            for uid in raw_users.split(","):
                uid = uid.strip()
                if uid.isdigit():
                    allowed.add(int(uid))

        return cls(
            binance_api_key=_require("BINANCE_TESTNET_API_KEY"),
            binance_api_secret=_require("BINANCE_TESTNET_API_SECRET"),
            telegram_bot_token=_require("TELEGRAM_BOT_TOKEN"),
            telegram_allowed_users=allowed,
        )

    @classmethod
    def load_binance_only(cls) -> "Config":
        """For CLI-only usage (no Telegram required)."""
        return cls(
            binance_api_key=_require("BINANCE_TESTNET_API_KEY"),
            binance_api_secret=_require("BINANCE_TESTNET_API_SECRET"),
            telegram_bot_token="",
        )