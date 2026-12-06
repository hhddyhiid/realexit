"""Environment-backed settings for RealExit (no dotenv dependency)."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_dotenv(path: Path | None = None) -> None:
    """Load a local .env without overriding variables supplied by the process."""
    path = path or ROOT / ".env"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


load_dotenv()
VERSION = "0.5.3"
def _build_id():
    """Identify the exact build that produced a report, so an evidence file can
    be reconciled with the code and configuration that served it."""
    env = os.getenv("REALEXIT_BUILD", "").strip()
    if env:
        return env
    try:
        return (ROOT / "BUILD").read_text(encoding="utf-8").strip() or "dev"
    except OSError:
        return "dev"


BUILD_ID = _build_id()
COINGECKO_API_KEY = os.getenv("COINGECKO_API_KEY", "").strip()
COINGECKO_BASE = os.getenv("COINGECKO_BASE", "https://pro-api.coingecko.com/api/v3").rstrip("/")
GECKOTERMINAL_BASE = os.getenv("GECKOTERMINAL_BASE", "https://api.geckoterminal.com/api/v2").rstrip("/")
SOLANA_RPCS = tuple(x.strip() for x in os.getenv("SOLANA_RPCS", os.getenv("SOLANA_RPC", "https://api.mainnet-beta.solana.com")).split(",") if x.strip())
JUPITER_BASE = os.getenv("JUPITER_BASE", "https://lite-api.jup.ag/swap/v1").rstrip("/")
ANALYZE_MAX = max(1, int(os.getenv("ANALYZE_MAX", "12")))
JUPITER_MAX_TOKENS = max(0, int(os.getenv("JUPITER_MAX_TOKENS", "10")))
MAX_PRICE_TOKENS = max(10, int(os.getenv("MAX_PRICE_TOKENS", "400")))
POOLS_CHECK_MAX = max(0, int(os.getenv("POOLS_CHECK_MAX", "36")))
HTTP_TIMEOUT = float(os.getenv("HTTP_TIMEOUT", "12"))
CACHE_PATH = Path(os.getenv("CACHE_PATH", str(ROOT / "data" / "cache.db")))
TOKEN_PROGRAMS = (
    ("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "spl-token"),
    ("TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb", "token-2022"),
)
SOL_MINT = "So11111111111111111111111111111111111111112"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT_MINT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
CACHE_TTLS = {"price": 60, "pools": 600, "info": 3600, "holders": 3600, "router": 30, "wallet": 30}
