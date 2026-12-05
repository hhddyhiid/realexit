#!/usr/bin/env python3
"""Compare the RealExit pool model with a live Jupiter quote.

    python3 ops/calibrate.py                      # default: BONK, JitoSOL
    python3 ops/calibrate.py --symbols BONK,STONK --usd 500
    python3 ops/calibrate.py --symbols DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263 --usd 2000

Public endpoints only (GeckoTerminal + Jupiter + CoinGecko public search for
symbol resolution), so no API key is needed. Decimals come from the chain data
GeckoTerminal returns, mirroring what the app reads from Solana RPC.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from realexit.cache import TtlCache                      # noqa: E402
from realexit.config import COINGECKO_API_KEY            # noqa: E402
from realexit.coingecko import CoinGeckoClient           # noqa: E402
from realexit.exit_model import realise, select_pools    # noqa: E402
from realexit.http import HttpError, JsonClient, url_with_query  # noqa: E402

USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
JUPITER = "https://lite-api.jup.ag/swap/v1"
GECKO = "https://api.geckoterminal.com/api/v2"


def get_json(url: str, http: JsonClient, tries: int = 4):
    """The public GeckoTerminal endpoint allows roughly 30 calls a minute; back
    off instead of failing the whole run on a single 429."""
    for attempt in range(tries):
        try:
            return http.get(url)
        except HttpError as exc:
            if exc.status != 429 or attempt == tries - 1:
                raise
            time.sleep(15 * (attempt + 1))


def resolve(symbol_or_mint: str, http: JsonClient) -> str:
    """Symbol -> Solana mint, using the pool search so no API key is needed."""
    if 32 <= len(symbol_or_mint) <= 44 and " " not in symbol_or_mint:
        return symbol_or_mint
    wanted = symbol_or_mint.upper()
    search = get_json(url_with_query(f"{GECKO}/search/pools", {"query": symbol_or_mint, "network": "solana"}), http)
    for pool in search.get("data", []):
        name = (pool.get("attributes") or {}).get("name") or ""
        symbol = name.split("/")[0].strip().upper()
        relationships = pool.get("relationships") or {}
        mint = ((relationships.get("base_token") or {}).get("data") or {}).get("id", "")
        if mint and (symbol == wanted or len(symbol_or_mint) >= 20):
            return mint.split("_", 1)[-1]
    raise SystemExit(f"could not resolve {symbol_or_mint!r} to a Solana mint (try passing the mint address)")


def token_meta(mint: str, http: JsonClient) -> dict:
    data = get_json(f"{GECKO}/networks/solana/tokens/{urllib.parse.quote(mint, safe='')}", http)
    attributes = (data.get("data") or {}).get("attributes") or {}
    return {"symbol": attributes.get("symbol") or mint[:6], "decimals": int(attributes.get("decimals") or 0),
            "price_usd": float(attributes.get("price_usd") or 0)}


def router_out(mint: str, raw_amount: int, http: JsonClient):
    try:
        quote = http.get(url_with_query(f"{JUPITER}/quote", {
            "inputMint": mint, "outputMint": USDC, "amount": raw_amount, "slippageBps": 300}))
        routes, labels = quote.get("routePlan") or [], []
        for leg in routes:
            label = (leg.get("swapInfo") or {}).get("label")
            if label and label not in labels:
                labels.append(label)
        return int(quote["outAmount"]) / 1_000_000, " → ".join(labels) or None
    except (urllib.error.HTTPError, urllib.error.URLError, KeyError, ValueError, TypeError):
        return None, None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbols", default="BONK,JitoSOL")
    parser.add_argument("--usd", type=float, default=500.0, help="size of the sell to compare")
    parser.add_argument("--json", default=None, help="write the rows as JSON")
    args = parser.parse_args()

    http = JsonClient(timeout=20)
    gecko = CoinGeckoClient(http, TtlCache(":memory:"), api_key=COINGECKO_API_KEY)
    rows, failures = [], 0
    print(f"${args.usd:,.0f} sell, pool model vs Jupiter live quote "
          f"(slippage tolerance 300 bps)\n")
    print(f"{'token':<12} {'price $':>14} {'pool model $':>14} {'router $':>12} {'model vs router':>16}  route")
    for item in [x.strip() for x in args.symbols.split(",") if x.strip()]:
        try:
            mint = resolve(item, http)
            meta = token_meta(mint, http)
        except (SystemExit, urllib.error.HTTPError, urllib.error.URLError, ValueError) as exc:
            print(f"{item:<12} {str(exc)[:60]}")
            failures += 1
            continue
        if meta["price_usd"] <= 0:
            print(f"{meta['symbol']:<12} no usable price")
            failures += 1
            continue
        tokens = args.usd / meta["price_usd"]
        pools = select_pools(gecko.pools(mint))
        model = realise(tokens, pools)["out_usd"] if pools else None
        raw_amount = max(1, int(round(tokens * 10 ** meta["decimals"])))
        router, route = router_out(mint, raw_amount, http)
        diff = None if (model is None or router is None) else (model / router - 1) * 100
        print(f"{meta['symbol']:<12} {meta['price_usd']:>14.8g} "
              f"{(f'${model:,.2f}' if model is not None else 'n/a'):>14} "
              f"{(f'${router:,.2f}' if router is not None else 'n/a'):>12} "
              f"{(f'{diff:+.1f}%' if diff is not None else 'n/a'):>16}  {route or ''}")
        rows.append({"mint": mint, "symbol": meta["symbol"], "price_usd": meta["price_usd"],
                     "usd_in": args.usd, "decimals": meta["decimals"], "pools": len(pools),
                     "pool_model_usd": round(model, 2) if model is not None else None,
                     "router_usd": round(router, 2) if router is not None else None,
                     "model_vs_router_pct": round(diff, 2) if diff is not None else None,
                     "route": route})

    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=2), encoding="utf-8")
        print(f"\nrows written to {args.json}")
    print("\nA quote covers the whole amount or nothing; the pool model reports what the "
          "three deepest pools can absorb. Divergence on thin pools is the reason the app "
          "uses the router as its headline number.")
    return 1 if failures == len(rows) else 0


if __name__ == "__main__":
    sys.exit(main())
