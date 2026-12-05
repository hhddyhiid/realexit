"""Pure estimate functions for pool exits and token risk explanations."""
from __future__ import annotations

from .coingecko import pool_age_days
from .config import SOL_MINT, USDC_MINT, USDT_MINT

FEE_BPS = 30
# One hop may take at most this share of a pool's *current* token-side reserve.
# It is a step size for the integration below, not a hard ceiling on the sale:
# the sale keeps going in further hops at progressively worse prices.
STEP_SHARE = 0.30
MAX_ROUNDS = 40
MAX_POOLS = 3
# CoinGecko prices a pool from both sides, so one fake-priced counterparty token
# can inflate reserve_in_usd into the billions (we saw $8bn on a "MONERO / USDC"
# pool). No honest long-tail pool is deeper than this, so such a pool is never
# the pool a real holder could sell into.
POOL_TVL_CEILING_USD = 1_000_000_000.0
STABLE_MINTS = {USDC_MINT, USDT_MINT}
STABLE_SYMBOLS = {"USDC", "USDT", "USD", "USDC.E", "USDS", "PYUSD", "USDE"}


def quote_asset(pool: dict) -> str:
    """What the other side of the pool pays out in.

    Only a stablecoin or SOL is treated as a dollar exit: a swap that hands you
    another speculative token is not cash, and the price of that token is
    exactly the number that cannot be trusted in a long-tail pool.
    """
    quote_mint = pool.get("quote_mint")
    if quote_mint in STABLE_MINTS:
        return "stable"
    if quote_mint == SOL_MINT:
        return "sol"
    if quote_mint:
        return "other"
    if pool.get("aggregate"):
        return "aggregate"  # token-level total reserve, pair composition unknown
    name = (pool.get("name") or "").upper()
    if "/" in name:
        symbol = name.rsplit("/", 1)[-1].strip()
        if symbol in STABLE_SYMBOLS:
            return "stable"
        if symbol in {"SOL", "WSOL"}:
            return "sol"
        if symbol:
            return "other"
    return "unknown"


def counts_as_usd(pool: dict) -> bool:
    # "unknown" (no pair information at all) is counted at face value rather than
    # hiding a real market; both pool parsers fill the quote side when the API
    # provides it, so this only affects hand-built or partial records.
    return quote_asset(pool) in {"stable", "sol", "aggregate", "unknown"}


def exit_into_pool(amount: float, pool: dict, fee_bps: int = FEE_BPS) -> dict:
    price = float(pool.get("price_usd") or 0)
    reserve_usd = float(pool.get("reserve_usd") or 0)
    if amount <= 0 or price <= 0 or reserve_usd <= 0:
        return {"out_usd": 0.0, "usd": 0.0, "impact_pct": 100.0}
    token_reserve = reserve_usd / 2 / price
    quote_reserve = reserve_usd / 2
    after_fee = amount * (1 - fee_bps / 10_000)
    out = quote_reserve * after_fee / (token_reserve + after_fee)
    spot = amount * price
    return {"out_usd": out, "usd": out, "impact_pct": max(0.0, (1 - out / spot) * 100)}


def select_pools(pools: list[dict], limit: int = MAX_POOLS) -> list[dict]:
    """Pools we are willing to price a dollar exit against.

    CoinGecko reports reserve_in_usd for pools that have not traded in 24h, and
    for long-tail tokens those numbers can be meaningless (a $300m "pool" with
    zero volume). A market that did not trade today is a weak place to sell
    today, so a pool with volume is always preferred; when nothing traded we
    keep the deepest pool so the UI can still explain why nothing is sellable.
    """
    clean = [p for p in pools if 0 < float(p.get("reserve_usd") or 0) <= POOL_TVL_CEILING_USD
             and float(p.get("price_usd") or 0) > 0 and (counts_as_usd(p) or p.get("aggregate"))]
    if not clean:
        return []
    deepest = max(clean, key=lambda p: float(p.get("reserve_usd") or 0))
    live = [p for p in clean if float(p.get("volume_h24_usd") or 0) > 0]
    # Some listings (dSOL, for one) show the deep pool with no 24h volume while a
    # tiny side pool has all the trades. Only drop the quiet pools when a
    # trade-capable pool is a serious fraction of the deepest one; otherwise keep
    # them, because an AMM with quiet volume still quotes.
    usable = clean
    if live and max(float(p.get("reserve_usd") or 0) for p in live) >= 0.05 * float(deepest.get("reserve_usd") or 1):
        usable = live
    return sorted(usable, key=lambda p: float(p.get("reserve_usd") or 0), reverse=True)[:limit]


def _curve(pools: list[dict]) -> list[dict]:
    """Mutable AMM state per pool: token reserve and quote reserve in USD."""
    state = []
    for pool in pools:
        price, reserve = float(pool.get("price_usd") or 0), float(pool.get("reserve_usd") or 0)
        if price <= 0 or reserve <= 0:
            continue
        state.append({"pool": pool, "price": price,
                      "tokens": reserve / 2 / price, "usd": reserve / 2,
                      "start_tokens": reserve / 2 / price, "sold_tokens": 0.0, "out_usd": 0.0})
    return state


def realise(amount: float, pools: list[dict], max_pools: int = MAX_POOLS) -> dict:
    """Sell `amount` of tokens through the deepest pools, one hop at a time.

    Each hop sells into the constant-product curve, then updates that pool's
    reserves, so a position larger than a pool keeps trading at progressively
    worse prices until the pool has no quote currency left. That is why a large
    position can come back as mostly unsold: the market, not a hard cutoff,
    runs out.
    """
    remaining = max(0.0, amount)
    state = _curve(select_pools(pools, max_pools))
    proceeds = spot = 0.0
    rounds = 0
    while remaining > 1e-15 and rounds < MAX_ROUNDS and state:
        rounds += 1
        active = [item for item in state if item["tokens"] > 0 and item["usd"] > 1e-9]
        if not active:
            break
        share = remaining / len(active)
        moved = False
        for item in active:
            chunk = min(share, item["tokens"] * STEP_SHARE)
            if chunk <= 0:
                continue
            after_fee = chunk * (1 - FEE_BPS / 10_000)
            out = item["usd"] * after_fee / (item["tokens"] + after_fee)
            if out <= 0:
                continue
            item["tokens"] += after_fee
            item["usd"] -= out
            item["sold_tokens"] += chunk
            item["out_usd"] += out
            proceeds += out
            spot += chunk * item["price"]
            remaining -= chunk
            moved = True
        if not moved:
            break
    routes = [{"pool": item["pool"].get("name") or item["pool"].get("address") or "Pool",
               "tokens": item["sold_tokens"], "usd": item["out_usd"]}
              for item in state if item["sold_tokens"] > 0]
    return {"out_usd": proceeds, "usd": proceeds, "unsold_tokens": remaining, "routes": routes,
            "impact_pct": max(0.0, (1 - proceeds / spot) * 100) if spot > 0 else None,
            "spot_usd": spot, "rounds": rounds, "pools_used": len(routes)}


def haircut(nominal_usd, out_usd):
    if nominal_usd is None or nominal_usd <= 0 or out_usd is None:
        return None
    return max(0.0, (1 - out_usd / nominal_usd) * 100)


def ladder(amount, price, pools, quote_sizes=None):
    """Sell 25 / 50 / 100 percent of a position.

    Every leg is measured the same way, so the ladder can never show a bigger
    return for a larger sale. Live quotes win when they exist for all three
    sizes, because a router prices impact per order; otherwise the pool model
    prices all three legs on the same curve.
    """
    quote_sizes = quote_sizes or {}
    use_router = all(size in quote_sizes for size in (25, 50, 100))
    method = "router" if use_router else ("pool-model" if pools else None)
    legs = []
    for pct in (25, 50, 100):
        tokens = amount * pct / 100
        nominal = tokens * price if price is not None else None
        if use_router:
            out = quote_sizes[pct].get("out_usd")
        else:
            out = realise(tokens, pools)["out_usd"] if pools else None
        legs.append({"sell_pct": pct, "tokens": tokens, "nominal_usd": nominal, "out_usd": out,
                     "haircut_pct": haircut(nominal, out), "method": method})
    # A partial sale can never return more than a larger one; if a price curve
    # says otherwise the smaller rung is clipped to the larger, never the reverse.
    for index in range(len(legs) - 2, -1, -1):
        small, big = legs[index], legs[index + 1]
        if small["out_usd"] is not None and big["out_usd"] is not None and small["out_usd"] > big["out_usd"]:
            small["out_usd"] = big["out_usd"]
            small["haircut_pct"] = haircut(small["nominal_usd"], small["out_usd"])
    return legs


def verdict(pools, real, nominal, has_route=False, unsold_tokens=0):
    if not pools and not has_route:
        return "no-market"
    if nominal is None or nominal <= 0 or real is None:
        return "unknown"
    if pools:
        deepest = pools[0]
        volume = deepest.get("volume_h24_usd", deepest.get("volume_h24"))
        if (deepest.get("reserve_usd") or 0) < 5000 or (volume or 0) < 500:
            return "thin"
    elif not has_route:
        return "unknown"
    if real is not None and (real / nominal < .75 or unsold_tokens > 0):
        return "trapped"
    return "liquid"


def reasons(pools, risk, unsold_tokens=0, router_available=False, price_stale=False,
            ignored_pools=0):
    risk = risk or {}
    result = []
    def add(code, text):
        result.append({"code": code, "text": text})
    if not pools:
        add("no_pool", "No pool paying out in a stablecoin or SOL was found for this token.")
    else:
        deepest = pools[0]
        if all(float(p.get("volume_h24_usd") or 0) <= 0 for p in pools):
            add("dead_market", "No trades at all in the last 24 hours — nothing to sell into today.")
        depth, volume = deepest.get("reserve_usd"), deepest.get("volume_h24_usd")
        if depth is not None and depth < 5000:
            add("thin_pool", f"The deepest pool is only ${depth:,.0f} deep.")
        if len(pools) == 1:
            add("single_pool", "There is only one pool to sell into.")
        age = pool_age_days(deepest.get("created_at"))
        if age is not None and age < 30:
            add("young_pool", "The deepest pool is less than a month old.")
        if volume is not None and volume < 500:
            add("low_volume", f"Recent trading was only ${volume:,.0f} in 24 hours.")
    if ignored_pools > len(pools):
        add("non_usd_pool", f"{ignored_pools} pool(s) pay out in another token, so their liquidity is not counted as cash.")
    if risk.get("mint_authority") is True:
        add("mint_authority", "The token creator can still issue more tokens.")
    if risk.get("freeze_authority") is True:
        add("freeze_authority", "An authority can still freeze token accounts.")
    top10 = risk.get("top10_pct")
    if top10 is not None and top10 >= 50:
        add("top10_concentration", f"The top 10 holders own {top10:.1f}% of supply.")
    if unsold_tokens and unsold_tokens > 0:
        add("unsold_leftover", f"About {unsold_tokens:,.4g} tokens exceed what these pools can pay out.")
    if pools and not router_available:
        add("router_missing", "A live sell quote was unavailable; this uses a pool estimate.")
    if price_stale:
        add("price_stale", "The available token price may be out of date.")
    return result
