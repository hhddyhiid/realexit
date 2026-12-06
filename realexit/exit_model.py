"""Pure estimate functions for pool exits and token risk explanations."""
from __future__ import annotations

import math

from .coingecko import pool_age_days
from .config import SOL_MINT, USDC_MINT, USDT_MINT

FEE_BPS = 30
MAX_POOLS = 3
# CoinGecko prices a pool from both sides, so one fake-priced counterparty token
# can inflate reserve_in_usd into the billions (we saw $8bn on a "MONERO / USDC"
# pool). No honest long-tail pool is deeper than this, so such a pool is never
# the pool a real holder could sell into.
POOL_TVL_CEILING_USD = 1_000_000_000.0
# A pool quoting more than this far from the token's market price is stale or
# manipulated, not a place to sell. 25 % is generous -- real pools quote within
# a per cent or two -- and it matters: dSOL's deepest "dSOL / SOL" pools are
# frozen at a 2025 SOL price, 2.5x today's market, and a 50 % band let a $98
# estimate through for a $116 m position.
POOL_PRICE_TOLERANCE = 0.25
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
    # Fail closed: a payout asset we cannot identify is not cash. Both pool
    # parsers fill the quote side from the API's pair relationships, so unknown
    # only happens for partial records, and guessing there invents dollars.
    return quote_asset(pool) in {"stable", "sol"}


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


def select_pools(pools: list[dict], limit: int = MAX_POOLS, reference_price: float | None = None) -> list[dict]:
    """Pools we are willing to price a dollar exit against.

    CoinGecko reports reserve_in_usd for pools that have not traded in 24h, and
    for long-tail tokens those numbers can be meaningless (a $300m "pool" with
    zero volume). A market that did not trade today is a weak place to sell
    today, so a pool with volume is always preferred; when nothing traded we
    keep the deepest pool so the UI can still explain why nothing is sellable.
    """
    clean = [p for p in pools if 0 < float(p.get("reserve_usd") or 0) <= POOL_TVL_CEILING_USD
             and float(p.get("price_usd") or 0) > 0 and counts_as_usd(p)
             # A pool quoting 2x the market price is almost always a stale or
             # fake pool (one $1k pool quoted this token at 40x the batch price);
             # letting it become "best execution" invents dollars.
             and (reference_price is None
                  or abs(float(p["price_usd"]) / float(reference_price) - 1) <= POOL_PRICE_TOLERANCE)]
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
                      "sold_tokens": 0.0, "out_usd": 0.0})
    return state


def _split_amount(state, amount, fee):
    """How much of `amount` goes into each pool so that the marginal price is
    the same everywhere — the optimal split across constant-product pools.

    For a pool with reserves (R tokens, Q dollars) the marginal price after
    paying x tokens is `Q·R·f / (R + f·x)²`. Setting every pool to the same
    marginal λ gives `x_i = (√(Q_i·R_i·f/λ) − R_i) / f`. Solving λ by bisection
    gives a closed-form answer for the whole sale, with no hop limit and no
    arbitrary "capacity": a huge sale simply keeps pushing λ down towards the
    pool's total dollars (out → Q as x → ∞).
    """
    def sizes(lam):
        return [max(0.0, (math.sqrt(fee * q * r / lam) - r) / fee) for q, r in
                [(item["usd"], item["tokens"]) for item in state]]

    hi = max(fee * item["usd"] / item["tokens"] for item in state) * 1.0001
    lo = hi
    for _ in range(200):
        if sum(sizes(lo)) >= amount:
            break
        lo /= 4
    else:  # pragma: no cover - only reachable with absurd inputs
        return sizes(lo)
    # λ is positive and the allocation is monotone in it: bisect in log space.
    a, b = math.log(lo), math.log(hi)
    for _ in range(120):
        mid = (a + b) / 2
        if sum(sizes(math.exp(mid))) > amount:
            a = mid
        else:
            b = mid
    return sizes(math.exp((a + b) / 2))


def split_across(state, amount, fee):
    """Public entry point to the exact equal-marginal-price split.

    The portfolio simulation in `simulate.py` keeps its own pool state between
    sales and needs the same allocation the single-sale estimate uses.
    """
    return _split_amount(state, amount, fee)


def realise(amount: float, pools: list[dict], max_pools: int = MAX_POOLS) -> dict:
    """Sell `amount` of tokens through the deepest pools.

    The split is solved exactly on the constant-product curves (see
    `_split_amount`), so there is no hop limit that stops a large sale early:
    the pools pay out until they approach their total quote reserve, and the
    average price falls accordingly. Nothing is left "unsold" because a pool
    always accepts more tokens — it just pays less for them.
    """
    amount = max(0.0, amount)
    state = _curve(select_pools(pools, max_pools))
    if not state or amount <= 0:
        return {"out_usd": 0.0, "usd": 0.0, "unsold_tokens": 0.0 if amount <= 0 else amount,
                "routes": [], "impact_pct": None, "spot_usd": 0.0, "pools_used": 0}
    fee = 1 - FEE_BPS / 10_000
    sizes = _split_amount(state, amount, fee)
    proceeds = spot = 0.0
    routes = []
    for item, x in zip(state, sizes):
        if x <= 0:
            continue
        paid = fee * x
        out = item["usd"] * paid / (item["tokens"] + paid)
        item["sold_tokens"], item["out_usd"] = x, out
        proceeds += out
        spot += x * item["price"]
        routes.append({"pool": item["pool"].get("name") or item["pool"].get("address") or "Pool",
                       "tokens": x, "usd": out})
    return {"out_usd": proceeds, "usd": proceeds, "unsold_tokens": 0.0, "routes": routes,
            "impact_pct": max(0.0, (1 - proceeds / spot) * 100) if spot > 0 else None,
            "spot_usd": spot, "pools_used": len(routes)}


def haircut(nominal_usd, out_usd):
    if nominal_usd is None or nominal_usd <= 0 or out_usd is None:
        return None
    return max(0.0, (1 - out_usd / nominal_usd) * 100)


def ladder(amount, price, pools, quote_sizes=None):
    """Sell 25 / 50 / 100 percent of a position.

    Each rung uses the best evidence available for that size — a live router
    quote where it exists, the pool curve otherwise — and the rung records which
    method it used.

    Quote curves are not always monotonic at whale sizes: Jupiter itself can
    quote a 100 % sale well below a 25 % sale, because past some size the only
    route left is a thin one. The honest reading is "you could get at least
    this much by selling the smaller piece", so the best value seen so far is
    carried forward and each floored rung records which size produced it. The
    alternative — shrinking the small rungs to match a collapsed large one —
    throws away a real quote and understates the position by 50x on dSOL.
    """
    quote_sizes = quote_sizes or {}
    legs = []
    for pct in (25, 50, 100):
        tokens = amount * pct / 100
        nominal = tokens * price if price is not None else None
        if pct in quote_sizes:
            out, method = quote_sizes[pct].get("out_usd"), "router"
        else:
            out = realise(tokens, pools)["out_usd"] if pools else None
            method = "pool-model" if pools else None
        legs.append({"sell_pct": pct, "tokens": tokens, "nominal_usd": nominal, "out_usd": out,
                     "haircut_pct": haircut(nominal, out), "method": method, "floored_by_pct": None})
    best = None
    for leg in legs:
        if leg["out_usd"] is None:
            continue
        if best is not None and leg["out_usd"] < best["out_usd"]:
            leg["out_usd"] = best["out_usd"]
            leg["haircut_pct"] = haircut(leg["nominal_usd"], leg["out_usd"])
            leg["floored_by_pct"] = best["sell_pct"]
            # The value came from the smaller sale, so the rung reports that
            # rung's evidence type -- a router quote is not a pool estimate.
            leg["method"] = best["method"]
        else:
            best = leg
    return legs


def ladder_method(legs) -> str | None:
    """The method that priced the 100 % rung, i.e. the row's exit value."""
    return legs[-1]["method"] if legs else None


def verdict(pools, real, nominal, has_route=False, unsold_tokens=0):
    if not pools and not has_route:
        return "no-market"
    if nominal is None or nominal <= 0 or real is None:
        return "unknown"
    if has_route:
        return "liquid" if real / nominal >= .75 else "trapped"
    if pools:
        deepest = pools[0]
        volume = deepest.get("volume_h24_usd", deepest.get("volume_h24"))
        if (deepest.get("reserve_usd") or 0) < 5000 or (volume or 0) < 500:
            return "thin"
    if real is not None and real / nominal < .75:
        return "trapped"
    return "liquid"


def reasons(pools, risk, unsold_tokens=0, router_available=False, price_stale=False,
            ignored_pools=0):
    risk = risk or {}
    result = []
    def add(code, text):
        result.append({"code": code, "text": text})
    if not pools and not router_available:
        add("no_pool", "No pool paying out in a stablecoin or SOL was found for this token.")
    elif pools:
        deepest = pools[0]
        volume = deepest.get("volume_h24_usd")
        depth = deepest.get("reserve_usd")
        if not router_available and all(float(p.get("volume_h24_usd") or 0) <= 0 for p in pools):
            add("dead_market", "No trades at all in the last 24 hours in the pools we can see.")
        if depth is not None and depth < 5000:
            add("thin_pool", f"The deepest pool is only ${depth:,.0f} deep.")
        if len(pools) == 1:
            add("single_pool", "There is only one pool to sell into.")
        age = pool_age_days(deepest.get("created_at"))
        if age is not None and age < 30:
            add("young_pool", "The deepest pool is less than a month old.")
        if not router_available and volume is not None and volume < 500:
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
    if pools and not router_available:
        add("router_missing", "A live sell quote was unavailable; this uses a pool estimate.")
    if price_stale:
        add("price_stale", "The available token price may be out of date.")
    return result
