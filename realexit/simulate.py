"""Portfolio-level exit simulation over shared pool liquidity.

The row values answer "what would this position get if it were sold today".
They are computed one position at a time, which quietly assumes every position
gets a full pool to itself. A wallet is not sold that way: several positions can
exit through the same pool, and every sale that pays out in SOL has to clear the
same SOL/USDC market afterwards.

This module sells the whole covered book in one pass, largest position first,
against shared pool state that depletes as it goes, and reports what the
sequence actually pays and what is left in the wallet. It is deliberately
simple and deterministic: the same input always produces the same numbers, so
a saved report can be replayed offline (``ops/simulate_exit.py --verify``).

Rules, all stated in the output so a reader can disagree with them:

* order: largest screen value first (the sale that moves the market most runs
  into full pools, not leftovers);
* price floor: a position is sold only while the sale pays at least
  ``PRICE_FLOOR_PCT`` of the screen price. What is left is reported as residual
  inventory instead of being counted at a price nobody offered;
* pools: a pool is a single object shared by every position that lists it, so
  the second sale into a pool prices off the reserves the first one left;
* settlement: proceeds paid out in SOL are not dollars. They are pushed through
  one shared SOL/USDC pool (the deepest one CoinGecko lists), so the tenth
  SOL-paid sale is worth less than the first;
* evidence: a position with a live quote is sold at its published quote, not
  re-modelled (the quote is better evidence), but it still draws down its own
  pools. When those pools were already touched by an earlier step, the row is
  capped at what the remaining depth would pay.
"""
from __future__ import annotations

from .config import SOL_MINT, USDC_MINT
from .exit_model import FEE_BPS, STABLE_MINTS, quote_asset, split_across

PRICE_FLOOR_PCT = 50.0
# Below this, a "settlement market" is not a market; the hop is disclosed as
# unmodelled instead of inventing a slippage number from a dust pool.
MIN_SETTLEMENT_USD = 1_000.0


def _pool_state(pools):
    """Mutable constant-product state, one entry per pool address."""
    state = {}
    for pool in pools or []:
        key = pool.get("address") or pool.get("name")
        price = float(pool.get("price_usd") or 0)
        reserve = float(pool.get("reserve_usd") or 0)
        if not key or price <= 0 or reserve <= 0 or key in state:
            continue
        state[key] = {"key": key, "name": pool.get("name") or key, "price": price,
                      "tokens": reserve / 2 / price, "usd": reserve / 2,
                      "quote": quote_asset(pool)}
    return state


def _proceeds(items, amount, fee):
    """What ``amount`` tokens would pay into these reserves, without changing them."""
    amount = max(0.0, float(amount))
    if amount <= 0 or not items:
        return 0.0
    sizes = split_across([{"usd": item["usd"], "tokens": item["tokens"]} for item in items], amount, fee)
    total = 0.0
    for item, x in zip(items, sizes):
        paid = fee * max(0.0, x)
        if paid > 0:
            total += item["usd"] * paid / (item["tokens"] + paid)
    return total


def _sale(items, amount, fee):
    """Sell ``amount`` into these reserves and leave them depleted."""
    amount = max(0.0, float(amount))
    if amount <= 0 or not items:
        return 0.0
    sizes = split_across([{"usd": item["usd"], "tokens": item["tokens"]} for item in items], amount, fee)
    total = 0.0
    for item, x in zip(items, sizes):
        paid = fee * max(0.0, x)
        if paid <= 0:
            continue
        out = item["usd"] * paid / (item["tokens"] + paid)
        item["tokens"] += paid
        item["usd"] -= out
        total += out
    return total


def max_sellable(items, price, amount, floor_pct=PRICE_FLOOR_PCT):
    """Largest sale whose average price stays at or above the floor.

    The average price a sale pays is decreasing in its size, so the answer is a
    single bisection: tiny sells clear at spot, and past some size the pools run
    out of dollars faster than they take tokens.
    """
    amount = max(0.0, float(amount or 0))
    if amount <= 0 or not items or not price or price <= 0:
        return 0.0
    floor = max(0.0, min(100.0, float(floor_pct))) / 100
    if floor <= 0:
        return amount
    fee = 1 - FEE_BPS / 10_000
    if _proceeds(items, amount, fee) >= floor * amount * price:
        return amount
    low, high = 0.0, amount
    for _ in range(90):
        mid = (low + high) / 2
        if _proceeds(items, mid, fee) >= floor * mid * price:
            low = mid
        else:
            high = mid
    return low


def _settle(state, usd_amount, fee):
    """Push a SOL-denominated payout through the shared SOL/USDC pool.

    Every sale paid in SOL has to clear this market, so the hop is charged in
    full — to the sequence and to the standalone benchmark alike. That is what
    makes the difference between them the cost of sharing rather than the cost
    of settling, which both pay.
    """
    usd_amount = max(0.0, float(usd_amount or 0))
    price = float(state.get("price") or 0) if state else 0.0
    if not state or usd_amount <= 0 or price <= 0:
        return usd_amount, 0.0
    paid = fee * (usd_amount / price)          # SOL units sold into the pool
    out = state["usd"] * paid / (state["tokens"] + paid)
    state["tokens"] += paid
    state["usd"] -= out
    return out, max(0.0, usd_amount - out)


def build_simulation(rows, *, sol_pools=None, floor_pct=PRICE_FLOOR_PCT, fee_bps=FEE_BPS,
                     order="largest screen value first"):
    """Sell the covered book in one pass and report what comes out.

    ``rows`` carries one entry per covered position:
    ``symbol, mint, amount, price_usd, nominal_usd, realizable_usd,
    sellable_pct, method, route_limited, pools``.
    """
    fee = 1 - fee_bps / 10_000
    settlement_state = None
    settlement_pristine = None
    settlement_note = None
    pool_state = {}
    pristine = {}
    if sol_pools:
        usable = [pool for pool in sol_pools
                  if quote_asset(pool) == "stable" and float(pool.get("reserve_usd") or 0) >= MIN_SETTLEMENT_USD]
        if usable:
            deepest = max(usable, key=lambda pool: float(pool.get("reserve_usd") or 0))
            states = _pool_state([deepest])
            if states:
                settlement_state = next(iter(states.values()))
                settlement_state["name"] = deepest.get("name") or "SOL/USDC"
                settlement_pristine = dict(settlement_state)
                pool_state[settlement_state["key"]] = settlement_state
                settlement_note = {"name": settlement_state["name"],
                                   "reserve_usd": settlement_state["usd"] * 2,
                                   "depth_usd": settlement_state["usd"] * 2,
                                   "price_usd": settlement_state["price"]}
        else:
            settlement_note = {"name": None, "depth_usd": 0.0, "price_usd": None,
                               "note": "no SOL/USDC pool deep enough to model the settlement hop"}
    else:
        settlement_note = {"name": None, "depth_usd": 0.0, "price_usd": None,
                           "note": "SOL/USDC pool data was not available for this report"}

    ordered = sorted(rows, key=lambda row: (row.get("nominal_usd") or 0), reverse=True)
    steps = []
    totals = {"published_quotes_usd": 0.0, "independent_usd": 0.0, "proceeds_usd": 0.0,
              "sold_nominal_usd": 0.0, "residual_nominal_usd": 0.0,
              "settled_usd": 0.0, "settlement_received_usd": 0.0,
              "settlement_cost_usd": 0.0}
    for index, row in enumerate(ordered, start=1):
        price = float(row.get("price_usd") or 0)
        nominal = float(row.get("nominal_usd") or 0)
        amount = float(row.get("amount") or 0)
        quote_value = row.get("realizable_usd")
        sellable_pct = float(row.get("sellable_pct") or 0) if quote_value is not None else None
        # Pools are shared objects: a pool listed by two rows is one pool.
        # A stablecoin is already dollars: its route is not a swap into a pool,
        # so it neither consumes pool depth nor needs settlement.
        stable = row.get("mint") in STABLE_MINTS
        own = {} if stable else _pool_state(row.get("pools"))
        items = []
        for key in own:
            if key in pool_state:
                items.append(pool_state[key])
            else:
                pool_state[key] = own[key]
                items.append(own[key])
            pristine.setdefault(key, dict(own[key]))
        touched = any(item.get("drawn") for item in items)
        # The same sale with its pools untouched is the benchmark the sequence is
        # measured against; it has to be taken before this step draws anything.
        if quote_value is not None and row.get("method") == "router":
            standalone = float(quote_value)
        elif own:
            snapshot = [dict(pristine[key]) for key in own]
            sold = max_sellable(snapshot, price, amount, floor_pct)
            standalone = _proceeds(snapshot, sold, fee)
            # The same sale alone still has to clear the settlement market, so
            # the benchmark pays that hop too. Otherwise the sequence would be
            # charged for a cost a standalone sale would have paid anyway.
            if settlement_pristine and _dominant_quote(list(own.values())) == "sol":
                standalone = _settle(dict(settlement_pristine), standalone, fee)[0]
        else:
            standalone = 0.0
        step = {"order": index, "symbol": row.get("symbol") or "?", "mint": row.get("mint"),
                "nominal_usd": nominal, "amount": amount, "price_usd": price,
                "sold_tokens": 0.0, "sold_nominal_usd": 0.0, "proceeds_usd": 0.0,
                "residual_nominal_usd": max(0.0, nominal), "payout": None,
                "basis": None, "stopped": None,
                "shared_pool": False, "settlement_cost_usd": 0.0}

        if price <= 0 or amount <= 0:
            step["basis"] = "no price"
            step["stopped"] = "not priced"
        elif quote_value is not None and row.get("method") == "router":
            # The published quote is the best evidence for this sale. It still
            # consumes its pools, and if those pools were already drawn down by
            # an earlier step, the row cannot claim the pre-sale price again.
            sold_tokens = amount * (sellable_pct or 0) / 100
            proceeds = float(quote_value)
            basis = "live quote"
            if items:
                model = _proceeds(items, sold_tokens, fee)
                if touched and model < proceeds:
                    proceeds = model
                    basis = "live quote, capped by shared pool depth"
                _sale(items, sold_tokens, fee)
            step.update(sold_tokens=sold_tokens, proceeds_usd=proceeds, basis=basis, payout="usdc")
            step["stopped"] = ("route stops at %.2f%% of the position" % (sellable_pct or 0)
                               if (sellable_pct or 0) < 99.5 else None)
        elif items:
            sold_tokens = max_sellable(items, price, amount, floor_pct)
            proceeds = _sale(items, sold_tokens, fee)
            step.update(sold_tokens=sold_tokens, proceeds_usd=proceeds, basis="pool model",
                        payout=_dominant_quote(items))
            step["stopped"] = ("paid under %.0f%% of screen price" % floor_pct if sold_tokens < amount * 0.999 else None)
        else:
            step["basis"] = "no usable pool"
            step["stopped"] = "no pool paying dollars"

        # A venue cannot pay more than the token's screen value; where the pool
        # price says otherwise, the screen price is the lower number and the
        # sale is capped at it (the same rule the row report uses).
        if step["proceeds_usd"] > step["sold_tokens"] * price:
            step["proceeds_usd"] = step["sold_tokens"] * price

        # A SOL payout is not cash yet: every such sale clears the same market.
        if step["proceeds_usd"] > 0 and step.get("payout") == "sol":
            if settlement_state is not None:
                received, cost = _settle(settlement_state, step["proceeds_usd"], fee)
                step["settlement_cost_usd"] = cost
                step["proceeds_usd"] = received
                totals["settled_usd"] += received + cost
                totals["settlement_received_usd"] += received
                totals["settlement_cost_usd"] += cost
            else:
                step["settlement_cost_usd"] = None  # disclosed, not invented

        step["sold_nominal_usd"] = step["sold_tokens"] * price
        step["residual_nominal_usd"] = max(0.0, nominal - step["sold_nominal_usd"])
        if step["residual_nominal_usd"] < 0.01:  # float noise, not inventory
            step["residual_nominal_usd"] = 0.0
        for item in items:
            item["drawn"] = True
        step["shared_pool"] = touched

        # The same sale, alone, with the pools untouched: the difference between
        # this and the sequential number is what sharing liquidity costs.
        step["standalone_usd"] = standalone
        # Everything the step was computed from, so the file can be replayed
        # offline without the app, the pool API or a key.
        step["input"] = {"symbol": row.get("symbol"), "mint": row.get("mint"), "amount": amount,
                         "price_usd": price, "nominal_usd": nominal,
                         "realizable_usd": quote_value, "sellable_pct": sellable_pct,
                         "method": row.get("method"),
                         "pools": [{k: pool.get(k) for k in ("address", "name", "reserve_usd",
                                                             "price_usd", "quote_mint")}
                                   for pool in row.get("pools") or []]}
        totals["published_quotes_usd"] += float(quote_value or 0)
        totals["independent_usd"] += standalone
        totals["proceeds_usd"] += step["proceeds_usd"]
        totals["sold_nominal_usd"] += step["sold_nominal_usd"]
        totals["residual_nominal_usd"] += step["residual_nominal_usd"]
        steps.append(step)

    settlement = dict(settlement_note or {})
    if settlement_state is not None:
        settlement["sold_usd"] = totals["settled_usd"]
        settlement["received_usd"] = totals["settlement_received_usd"]
        settlement["cost_usd"] = totals["settlement_cost_usd"]
        settlement["depth_after_usd"] = settlement_state["usd"] * 2
    return {
        "kind": "realexit-exit-simulation",
        "order": order,
        "price_floor_pct": floor_pct,
        "fee_bps": fee_bps,
        "covered_rows": len(ordered),
        "published_quotes_usd": round(totals["published_quotes_usd"], 2),
        "independent_usd": round(totals["independent_usd"], 2),
        "proceeds_usd": round(totals["proceeds_usd"], 2),
        "sequencing_cost_usd": round(totals["independent_usd"] - totals["proceeds_usd"], 2),
        "sold_nominal_usd": round(totals["sold_nominal_usd"], 2),
        "residual_nominal_usd": round(totals["residual_nominal_usd"], 2),
        "impact_usd": round(max(0.0, totals["sold_nominal_usd"] - totals["proceeds_usd"]), 2),
        "settlement_cost_usd": round(totals["settlement_cost_usd"], 2),
        "residual_total_usd": round(totals["residual_nominal_usd"], 2),
        "settlement": settlement,
        "steps": steps,
        "method": ("Positions are sold in one pass, largest screen value first, at the published live "
                   "quote where one exists and on the pool curve otherwise. Pools are shared: a sale "
                   "leaves less depth for the next one. A pool-priced position stops selling when the "
                   f"average price of the sale it would take falls below {floor_pct:.0f}% of the screen "
                   "price; a quoted position sells the size its quote absorbed and the rest is "
                   "inventory. Proceeds paid in SOL are pushed through one shared SOL/USDC pool, because "
                   "that is the market they all have to clear — and the same hop is charged to the "
                   "standalone benchmark, so the sequencing cost is what sharing adds, not the hop "
                   "itself."),
        "caveat": ("What this establishes: the model's own shared state is honoured, so two positions "
                   "that name the same pool cannot both sell into it, and every SOL payout is charged "
                   "against one settlement market. What it does not establish: a live quote is a market "
                   "observation, not a route we can re-run, and liquidity the router reaches outside "
                   "CoinGecko's pool list (staking and perp venues) is not visible here — so a quoted "
                   "sale is neither fully re-priced nor proven to coexist with the next one. The "
                   "sequence is an accounting of the liquidity we can see, not a signed transaction."),
    }


def _dominant_quote(items):
    """What the sale actually pays out in, weighted by the depth it draws on.

    Counting pools would call a $10 m SOL pool and a $1 k USDC pool a tie; the
    money comes from the deep one, so the depth decides the payout asset.
    """
    if not items:
        return None
    total = sum(float(item.get("usd") or 0) for item in items)
    if total <= 0:
        return None
    sol = sum(float(item.get("usd") or 0) for item in items if item.get("quote") == "sol")
    return "sol" if sol * 2 > total else "usdc"


def sol_quote_pools(report_rows, sol_pools):
    """Kept for callers that want the settlement pool without a full simulation."""
    usable = [pool for pool in (sol_pools or [])
              if quote_asset(pool) == "stable" and float(pool.get("reserve_usd") or 0) >= MIN_SETTLEMENT_USD]
    return max(usable, key=lambda pool: float(pool.get("reserve_usd") or 0)) if usable else None


def settlement_needed(rows) -> bool:
    """True when any covered row would pay out in SOL through its pools."""
    for row in rows:
        if row.get("method") == "router":
            continue
        if any(quote_asset(pool) == "sol" for pool in row.get("pools") or []):
            return True
    return any(row.get("mint") == SOL_MINT for row in rows)


def replay(simulation):
    """Rebuild a saved simulation from the inputs it published.

    The published file carries, for every step, the sale it priced and the pool
    snapshot it priced it against. Rebuilding from those is what makes the
    result falsifiable: nothing is read from the live market, and any number
    that does not come back identically was not produced by this code.
    """
    rows = [dict(step["input"]) for step in simulation.get("steps") or []]
    settlement = simulation.get("settlement") or {}
    sol_pools = []
    if settlement.get("reserve_usd") and settlement.get("price_usd"):
        sol_pools = [{"address": "settlement", "name": settlement.get("name") or "SOL / USDC",
                      "reserve_usd": settlement["reserve_usd"], "price_usd": settlement["price_usd"],
                      "quote_mint": USDC_MINT}]
    return build_simulation(rows, sol_pools=sol_pools,
                            floor_pct=float(simulation.get("price_floor_pct") or PRICE_FLOOR_PCT),
                            fee_bps=int(simulation.get("fee_bps") or FEE_BPS))
