"""Central configuration and environment loading for the Telegram bot manager."""
from __future__ import annotations

import os
from pathlib import Path

try:
    # Load variables from .env file located next to this script (if present)
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).with_name(".env"))
except ImportError:
    # python-dotenv is optional; continue when not installed
    pass

# ---------------------------------------------------------------------------
# Database configuration -----------------------------------------------------

DB_NAME: str = "telegram_bots"
COLL_NAME: str = "bot_tokens"

# ---------------------------------------------------------------------------
# Telegram API request tuning -----------------------------------------------

REQUEST_KWARGS: dict[str, int] = {"connect_timeout": 5, "read_timeout": 10}

# ---------------------------------------------------------------------------
# Environment variables ------------------------------------------------------
# These must be provided by the user (either env or .env file).

MONGODB_URI: str | None = os.getenv("MONGODB_URI", "mongodb+srv://raj_db_user:raj_db_user@cluster0.rai45il.mongodb.net/?retryWrites=true&w=majority&appName=Cluster0")
MASTER_BOT_TOKEN: str | None = os.getenv("MASTER_BOT_TOKEN", "7660175805:AAF1CW0FoM2M3e2IUZM_99tqvnxerPNBLDI")

# Comma-separated Telegram user IDs allowed to run admin commands
_raw_admins = os.getenv("ADMIN_IDS", "8390398235")
ADMIN_IDS: set[int] = {int(x) for x in _raw_admins.split(",") if x.strip().isdigit()}
