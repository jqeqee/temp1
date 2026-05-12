"""Configuration for the Upbit listing → Gate.io borrow bot."""

import os
from dotenv import load_dotenv

load_dotenv()

# --- Upbit announcement sources (race-polled) ---
UPBIT_ANNOUNCE_URLS = [
    "https://api-manager.upbit.com/api/v1/announcements?os=web&page=1&per_page=20&category=trade",
    "https://api-manager.upbit.com/api/v1/announcements?os=web&page=1&per_page=20",
]
UPBIT_WALLET_STATUS_URL = "https://api.upbit.com/v1/status/wallet"

# --- Gate.io ---
GATE_API_BASE = os.getenv("GATE_API_BASE", "https://api.gateio.ws")
GATE_PREFIX = "/api/v4"
GATE_API_KEY = os.getenv("GATE_API_KEY", "")
GATE_API_SECRET = os.getenv("GATE_API_SECRET", "")

# --- Discord ---
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL", "")

# --- Borrow parameters ---
BORROW_USDT_AMOUNT = float(os.getenv("BORROW_USDT_AMOUNT", "500"))
BORROW_RATE_CEILING = float(os.getenv("BORROW_RATE_CEILING", "2.0"))
REQUIRE_NETWORK_MATCH = os.getenv("REQUIRE_NETWORK_MATCH", "false").lower() == "true"

# --- Polling / HTTP ---
POLL_INTERVAL = float(os.getenv("POLL_INTERVAL", "0.25"))
HTTP_TIMEOUT = float(os.getenv("HTTP_TIMEOUT", "2.0"))

# --- Operational ---
DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"
STATE_FILE = os.getenv("STATE_FILE", "state.json")
COLD_START_MAX_AGE = float(os.getenv("COLD_START_MAX_AGE", "600"))

# --- Listing detection keywords (Korean) ---
POSITIVE_KEYWORDS = (
    "디지털 자산 추가",
    "마켓 디지털 자산 추가",
    "신규 거래지원",
    "거래 지원 안내",
    "[거래]",
    "신규 상장",
)
# A title is treated as a listing only if it contains at least one positive
# keyword AND none of these negative ones (deposit/maintenance/warning notices).
NEGATIVE_KEYWORDS = (
    "입금",
    "출금 일시",
    "점검",
    "유의",
    "거래 유의",
)

# --- Market filter ---
# Only KRW market listings produce a real Kimchi premium. BTC/USDT-only
# listings are skipped (still recorded as seen).
TARGET_MARKETS = frozenset({"KRW"})
ALL_KNOWN_MARKETS = frozenset({"KRW", "BTC", "USDT"})
