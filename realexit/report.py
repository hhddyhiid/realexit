"""Wallet report assembly. All external clients are injected for offline tests."""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

from .config import (ANALYZE_MAX, BUILD_ID, JUPITER_MAX_TOKENS, MAX_PRICE_TOKENS, POOLS_CHECK_MAX,
                     SOL_MINT, USDC_MINT, VERSION)
from .exit_model import (POOL_PRICE_TOLERANCE, STABLE_MINTS, counts_as_usd, ladder, realise, reasons,
                         select_pools, verdict)
from .coingecko import pool_age_days
from .http import HttpError, url_with_query
from .simulate import build_simulation, settlement_needed

log = logging.getLogger(__name__)

# Every holding that contributes to the headline is checked at pool level. The
# tiers only decide how much work is spent per holding: the largest get live
# quotes and safety data, the next get a pair-aware pool estimate, and anything
# beyond that is disclosed instead of being guessed.
# Sizes we ask Jupiter about. The ladder shows 25 / 50 / 100 %, but the grid goes
# finer because "the best executable value" is not always the biggest rung: on a
# whale position a 10 % sale can quote 3x what a 100 % sale does, and quoting only
# the ladder sizes would have valued dSOL at $4.1 M when a 10 % sale quoted $11 M.
QUOTE_SIZES = (5, 10, 25, 50, 100)
LADDER_SIZES = (25, 50, 100)
# A whale position is not sold in round fractions of itself: a $10 M sale can
# quote 1.7x what a 5 % slice does. So the grid also asks for round dollar sizes,
# and the best quote across both grids is the position's value.
QUOTE_ANCHORS = (1_000_000, 10_000_000)
# A small live sale is the cheapest way to check the token's screen price: it
# turns "the price is wrong" from a suspicion into a number.
PROBE_USD = 1_000


class Dependencies:
    def __init__(self, solana, coingecko, http, cache, *, jupiter_base, analyze_max=ANALYZE_MAX,
                 jupiter_max=JUPITER_MAX_TOKENS, pools_max=POOLS_CHECK_MAX):
        self.solana, self.coingecko, self.http, self.cache = solana, coingecko, http, cache
        self.jupiter_base, self.analyze_max, self.jupiter_max = jupiter_base, analyze_max, jupiter_max
        self.pools_max = pools_max


def _round(value, digits=2):
    return None if value is None else round(float(value), digits)


def _display_haircut(nominal, real):
    """Haircut computed from the values the page actually prints, so a row can
    never display two numbers that disagree with its own percentage."""
    if nominal is None or real is None:
        return None
    shown_nominal, shown_real = _round(nominal), _round(real)
    if not shown_nominal:
        return None
    return round(max(0.0, (1 - shown_real / shown_nominal) * 100), 1)


def _blank_legs(amount):
    return [{"sell_pct": pct, "tokens": _round(amount * pct / 100, 8), "nominal_usd": None,
             "out_usd": None, "haircut_pct": None, "method": None, "floored_by_pct": None}
            for pct in LADDER_SIZES]


def _rpc_error(exc):
    if isinstance(exc, HttpError) and exc.status == 429:
        return "rate_limited", "Solana is receiving too many requests. Please try again shortly."
    return "upstream_busy", "Solana is temporarily busy. Please try again shortly."


def _quote(deps, mint, amount, decimals, fresh=False):
    if mint in STABLE_MINTS:  # already dollars; the router has no USD -> USD market
        return {"out_usd": float(amount), "impact_pct": 0.0, "route": "stablecoin, 1:1"}
    try:
        raw_amount = int(round(amount * (10 ** decimals)))
        if raw_amount <= 0:
            return None
        key = ("jupiter", mint, raw_amount)
        if not fresh:
            cached = deps.cache.get(key)
            if cached is not None:
                return cached
        url = url_with_query(f"{deps.jupiter_base}/quote", {
            "inputMint": mint, "outputMint": USDC_MINT, "amount": raw_amount, "slippageBps": 300,
        })
        data = deps.http.get(url)
        out_raw = data.get("outAmount")
        if out_raw is None:
            return None
        route_labels = []
        for leg in data.get("routePlan", []):
            label = (leg.get("swapInfo") or {}).get("label")
            if label and label not in route_labels:
                route_labels.append(label)
        try:
            impact = float(data.get("priceImpactPct")) * 100
        except (TypeError, ValueError):
            impact = None
        result = {"out_usd": int(out_raw) / 1_000_000, "impact_pct": impact,
                  "route": " → ".join(route_labels) or None}
        deps.cache.set(key, result, 30)
        return result
    except Exception:
        return None


def _metadata(deps, mints):
    """Price the bag. Pathological wallets (one address can own thousands of
    token accounts) would otherwise turn into hundreds of sequential calls, so
    the batch lookups run a few at a time."""
    if len(mints) <= 25:
        try:
            return deps.coingecko.tokens_multi(mints)
        except Exception:
            return {}
    result = {}
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(deps.coingecko.tokens_multi, mints[i:i + 250])
                   for i in range(0, len(mints), 250)]
        for future in as_completed(futures):
            try:
                result.update(future.result())
            except Exception:
                continue
    return result


def build_report(wallet: str, deps: Dependencies) -> dict:
    started = time.monotonic()
    calls_before = getattr(deps.http, "calls", 0)
    cache_before = deps.cache.stats()
    try:
        balances = deps.solana.token_balances(wallet)
        sol = deps.solana.sol_balance(wallet)
    except Exception as exc:
        code, message = _rpc_error(exc)
        raise ReportError(code, message) from exc
    balances = [item for item in balances if item.get("mint") != SOL_MINT]
    if sol is not None and ((sol.get("amount") or 0) > 0 or balances):
        balances.append(sol)
    total_accounts = len(balances)
    truncated = total_accounts > MAX_PRICE_TOKENS
    if truncated:
        # Dust wallets can hold thousands of positions. Price the largest
        # balances first so the headline still describes the wallet, and say
        # out loud that the rest was skipped.
        balances = sorted(balances, key=lambda b: b.get("amount") or 0, reverse=True)[:MAX_PRICE_TOKENS]
    mints = [item["mint"] for item in balances]
    market = _metadata(deps, mints)

    # A separate REST lookup is a fallback for known CoinGecko IDs only.
    missing_ids = [row.get("coingecko_coin_id") for row in market.values()
                   if row.get("price_usd") is None and row.get("coingecko_coin_id")]
    simple = {}
    if missing_ids:
        try:
            simple = deps.coingecko.simple_price(missing_ids, ("usd",))
        except Exception:
            pass

    for item in balances:
        info = market.get(item["mint"], {})
        price = info.get("price_usd")
        if price is None and info.get("coingecko_coin_id"):
            price = (simple.get(info["coingecko_coin_id"]) or {}).get("usd")
        item["price_usd"] = price
        item["price_source"] = "market" if price is not None else None
        item["nominal_usd"] = item["amount"] * price if price is not None else None
        if item["mint"] in STABLE_MINTS and item["amount"] and price is not None:
            # A stablecoin is dollars already. One USDC is one dollar whatever the
            # market feed's 0.9988 says: the peg wobble is not a haircut, and the row
            # would otherwise print a loss on money that never left dollars.
            item["price_usd"] = 1.0
            item["nominal_usd"] = float(item["amount"])

    ranked = sorted(balances, key=lambda b: (b["nominal_usd"] is not None, b["nominal_usd"] or 0), reverse=True)
    deep = ranked[:deps.analyze_max]
    pooled = ranked[deps.analyze_max:deps.analyze_max + max(0, deps.pools_max)]
    rest = ranked[deps.analyze_max + max(0, deps.pools_max):]

    def analyse(item, deep_check):
        mint = item["mint"]
        try:
            pools = deps.coingecko.pools(mint) or []
        except Exception:
            pools = []
        risk = {}
        if deep_check:
            try:
                risk = deps.coingecko.token_info(mint) or {}
            except Exception:
                risk = {}
            try:
                holders = deps.coingecko.top_holders(mint)
                if holders is not None:
                    risk = dict(risk)
                    risk["top_holders"] = holders
            except Exception:
                pass
            if item.get("price_usd") is None and not market.get(mint, {}).get("symbol"):
                public = None
                try:
                    public = deps.coingecko.token_meta_public(mint)
                except Exception:
                    public = None
                if public:
                    market[mint] = {**market.get(mint, {}), **{k: v for k, v in public.items() if v is not None}}
        # A pool quote is the only evidence-based price fallback when the batch
        # endpoint omitted a price.
        price = item["price_usd"]
        if price is None and pools:
            price = pools[0].get("price_usd")
            item["price_usd"] = price
            item["price_source"] = "pool"
            item["nominal_usd"] = item["amount"] * price if price is not None else None
        return item, pools, risk

    analysed = {}
    jobs = [(item, True) for item in deep] + [(item, False) for item in pooled]
    with ThreadPoolExecutor(max_workers=min(12, max(1, len(jobs)))) as executor:
        futures = {executor.submit(analyse, item, deep_check): (item, deep_check) for item, deep_check in jobs}
        for future in as_completed(futures):
            item, deep_check = futures[future]
            try:
                got, pools, risk = future.result()
            except Exception:
                got, pools, risk = item, [], {}
            analysed[got["mint"]] = (pools, risk, deep_check)

    # Re-sort if a missing batch price was recovered from pools.
    deep.sort(key=lambda b: (b["nominal_usd"] is not None, b["nominal_usd"] or 0), reverse=True)
    quote_candidates = [b for b in deep if b.get("amount", 0) > 0 and b.get("price_usd") is not None]
    # A stablecoin is dollars already: its "quote" is 1:1 with the balance, not a swap
    # through a pool. Asking about it first keeps that 1:1 out of the pool model, where
    # a SOL/USDC pool's depth would otherwise charge a stable a haircut it cannot have
    # (and our own verifier rejects: "USDC exit should be 1:1 with its balance").
    stable_first = [b for b in quote_candidates if b.get("mint") in STABLE_MINTS]
    _rest = [b for b in quote_candidates if b.get("mint") not in STABLE_MINTS]
    quote_candidates = (stable_first + _rest)[:deps.jupiter_max]

    def quote_all(item):
        sizes = {pct: _quote(deps, item["mint"], item["amount"] * pct / 100,
                             item.get("decimals", 0)) for pct in QUOTE_SIZES}
        price = item.get("price_usd") or 0
        if price > 0:
            probe_tokens = min(item["amount"], PROBE_USD / price)
            sizes["probe"] = _quote(deps, item["mint"], probe_tokens, item.get("decimals", 0))
            nominal = item["amount"] * price
            for usd in QUOTE_ANCHORS:
                if nominal >= usd * 1.05:
                    sizes[("abs", usd)] = _quote(deps, item["mint"], usd / price,
                                                 item.get("decimals", 0))
        return item["mint"], sizes

    quotes = {}
    with ThreadPoolExecutor(max_workers=min(8, max(1, len(quote_candidates)))) as executor:
        futures = [executor.submit(quote_all, item) for item in quote_candidates]
        for future in as_completed(futures):
            try:
                mint, by_size = future.result()
            except Exception:
                continue
            quotes[mint] = {pct: value for pct, value in by_size.items() if value}

    def best_executable(quote_sizes, amount, price):
        """The most any live quote returned, and the size that produced it.

        Percentage rungs and round dollar sizes both count: the point is to find
        the sale the market actually absorbs, not to be tied to the ladder.
        """
        best = None
        total = (amount or 0) * (price or 0)
        if not total:
            return None
        for key, quote in quote_sizes.items():
            if not quote or not total:
                continue
            if isinstance(key, int):
                size_usd, size_pct = total * key / 100, float(key)
            elif isinstance(key, tuple) and key and key[0] == "abs":
                size_usd, size_pct = float(key[1]), key[1] / total * 100
            else:
                continue
            value = min(quote["out_usd"], size_usd)
            if best is None or value > best["out_usd"]:
                best = {"out_usd": _round(value), "size_pct": round(size_pct, 2),
                        "size_usd": _round(size_usd), "nominal_usd": _round(size_usd)}
        return best

    rows = []
    row_pools = {}
    for item in deep + pooled:
        mint = item["mint"]
        pools, risk, deep_check = analysed.get(mint, ([], {}, True))
        all_pools = pools
        price = item.get("price_usd")
        nominal = item.get("nominal_usd")
        # Filter against this row's own price, never a leftover from another row.
        pools = select_pools(pools, 3, reference_price=price)
        if not pools and all_pools:
            pools = sorted(all_pools, key=lambda p: p.get("reserve_usd") or 0, reverse=True)[:1]
        quote_sizes = quotes.get(mint) or {}
        # The batch price and the pool's own price are two independent CoinGecko
        # reads. When they disagree by more than half, the token's price is not
        # trustworthy and a pool-model number would be fiction (a market price
        # 7x below the pool price would print a "gain" on a forced sale). A live
        # router quote is executable evidence, so it is kept.
        price_disagreement = bool(
            not quote_sizes.get(100) and price and pools and pools[0].get("price_usd")
            and abs(float(pools[0]["price_usd"]) / float(price) - 1) > POOL_PRICE_TOLERANCE)
        # A model built on a dust pool is arithmetically right and practically
        # meaningless, so it is refused here exactly as the calibration refuses
        # it: below $1,000 of usable depth, or below 1 % of the sale, the pool
        # side of the estimate is not published.
        pool_depth = sum(float(p.get("reserve_usd") or 0) / 2 for p in pools)
        too_shallow = bool(pools and nominal and pool_depth < max(1000.0, 0.01 * nominal))
        if price_disagreement:
            legs = _blank_legs(item["amount"])
            pool_result = {"out_usd": 0.0, "routes": [], "impact_pct": None, "unsold_tokens": 0.0}
            model_pools = []
            best_any = None
        else:
            model_pools = [] if too_shallow else pools
            legs = ladder(item["amount"], price, model_pools,
                          {pct: quote for pct, quote in quote_sizes.items()
                           if isinstance(pct, int) and pct in LADDER_SIZES})
            # The finer grid can beat every ladder rung; when it does, the whole
            # position is worth at least that quote, and the ladder says which
            # sale produced it.
            best_any = best_executable(quote_sizes, item["amount"], price)
            # Whale-size routes are unstable: the same sale can quote 3x apart a
            # minute later. So the winning size is quoted once more, and the
            # lower of the two is what we publish — a number that survives being
            # checked again, rather than a lucky sample.
            if best_any and best_any.get("size_usd"):
                repeat = _quote(deps, mint, best_any["size_usd"] / price, item.get("decimals", 0), fresh=True)
                if repeat and repeat.get("out_usd"):
                    best_any = dict(best_any, out_usd=min(best_any["out_usd"], _round(repeat["out_usd"])),
                                    confirmed=True)
                else:
                    # The second quote did not come back. The value stays (it is
                    # a real quote, from a minute ago) but it is labelled as a
                    # single sample instead of passing for a confirmed one.
                    best_any = dict(best_any, confirmed=False)
            if best_any:
                # Every published value comes from the confirmed sale. A rung whose
                # own single-sample quote came back above it is capped (that sample
                # was not reproducible), and the 100 % rung carries the confirmed
                # value, floored by the sale that produced it.
                def _set(leg, value, capped=False):
                    leg["out_usd"] = value
                    leg["haircut_pct"] = _display_haircut(leg["nominal_usd"], value)
                    leg["floored_by_pct"] = best_any["size_pct"]
                    leg["floored_by_usd"] = best_any.get("size_usd")
                    leg["method"] = "router"
                    if capped:
                        leg["capped"] = True
                for leg in legs:
                    if leg["out_usd"] is not None and leg["out_usd"] > best_any["out_usd"]:
                        _set(leg, best_any["out_usd"], capped=leg["sell_pct"] < best_any["size_pct"])
                if legs[-1]["out_usd"] is None or legs[-1]["out_usd"] < best_any["out_usd"]:
                    _set(legs[-1], best_any["out_usd"])
                    for leg in legs[:-1]:
                        if leg["out_usd"] is not None and leg["out_usd"] > legs[-1]["out_usd"]:
                            _set(leg, legs[-1]["out_usd"], capped=True)
            for leg in legs:
                leg["tokens"] = _round(leg["tokens"], 8)
                leg["nominal_usd"] = _round(leg["nominal_usd"])
                leg["out_usd"] = _round(leg["out_usd"])
                leg["haircut_pct"] = _round(leg["haircut_pct"], 1)
            pool_result = realise(item["amount"], model_pools)
        row_pools[mint] = model_pools
        top_quote = quote_sizes.get(100)
        if mint in STABLE_MINTS and nominal is not None:
            # A stablecoin is dollars: one USDT is one dollar, whether or not this row
            # received a quote (only the deepest rows do) and whatever the pools pay.
            for leg in legs:
                leg["out_usd"] = leg["nominal_usd"]
                leg["haircut_pct"] = 0.0
                leg["method"] = "router"
        real = legs[-1]["out_usd"]
        method = legs[-1]["method"]
        if real is not None and nominal is not None and real > nominal:
            # A venue cannot pay more than the token's market value; where the
            # data says otherwise, one of the two prices is stale. Never print a
            # "forced sale gain": value the exit at the lower of the two.
            real = nominal
            legs[-1]["out_usd"] = _round(nominal)
            legs[-1]["haircut_pct"] = 0.0
            legs[-1]["clipped"] = True
            for leg in legs[:-1]:
                if leg["out_usd"] is not None and leg["out_usd"] > legs[-1]["out_usd"]:
                    leg["out_usd"] = legs[-1]["out_usd"]
                    leg["haircut_pct"] = _display_haircut(leg["nominal_usd"], leg["out_usd"])
                    leg["clipped"] = True
        if real is not None and real <= 0 and not top_quote:
            # A pool that can pay nothing is indistinguishable from no market;
            # printing "$0" would be a claim the data does not support.
            legs, real, method = _blank_legs(item["amount"]), None, None
        impact = (top_quote.get("impact_pct") if method == "router" and top_quote
                  else pool_result.get("impact_pct")) if (top_quote or pools) else None
        deepest = pools[0] if pools else None
        ignored_pools = len([p for p in all_pools if not counts_as_usd(p)]) if all_pools else 0
        reasons_list = reasons(pools, risk, 0, bool(top_quote), price_stale=price_disagreement,
                               ignored_pools=ignored_pools)
        if price_disagreement:
            reasons_list.append({"code": "price_disagreement",
                                 "text": "The two CoinGecko price sources for this token disagree by more than half, so no exit estimate is published."})
        # A live sale at a small size says what one token is actually worth. When
        # that contradicts the screen price, the screen value itself is suspect,
        # not only the exit -- and the user should hear that before the haircut.
        probe = quote_sizes.get("probe")
        probe_price = None
        price_suspect = False
        if probe and price and item["amount"]:
            probe_tokens = min(item["amount"], PROBE_USD / price)
            if probe_tokens > 0:
                probe_price = probe["out_usd"] / probe_tokens
                price_suspect = abs(probe_price / price - 1) > 0.2
        # The pools a token actually has can be much deeper than the pool it can
        # be priced against -- dSOL's deepest pools are frozen at a 2025 SOL
        # price, so they are rejected, and the only live-quoted pool is dust.
        # Say which pool the number came from and why the big ones were skipped.
        deepest_any = max(all_pools, key=lambda row: row.get("reserve_usd") or 0, default=None)
        if (deepest and deepest_any and deepest_any is not deepest
                and (deepest_any.get("reserve_usd") or 0) > 20 * (deepest.get("reserve_usd") or 1)):
            for reason in reasons_list:
                if reason.get("code") == "thin_pool":
                    reason["text"] = (f"The only pool it can use is ${deepest.get('reserve_usd', 0):,.0f} deep; "
                                      "the deeper ones have no live price.")
                    break
            reasons_list.append({"code": "stale_pools",
                                 "text": f"The deepest pool is ${deepest_any.get('reserve_usd', 0):,.0f} deep but quotes "
                                         f"${deepest_any.get('price_usd') or 0:,.2f} per token against a market price of "
                                         f"${price:,.2f}; it is stale, so the estimate uses the "
                                         f"${deepest.get('reserve_usd', 0):,.0f} pool that does quote a live price."})
        if price_suspect:
            reasons_list.append({"code": "price_suspect",
                                 "text": f"A live ${PROBE_USD:,.0f} sale works out to ${probe_price:,.2f} per token "
                                         f"against a screen price of ${price:,.2f} — the screen value looks overstated."})
        # The ladder carries the best quote forward, so a 100 % rung can be worth
        # what a much smaller sale quoted. Say so out loud: the position is not
        # worthless, the route just stops.
        best_leg = max((leg for leg in legs if leg["out_usd"] is not None),
                       key=lambda leg: leg["out_usd"], default=None)
        best_quote_out = (quote_sizes.get(100) or {}).get("out_usd") or 0
        # The whole position is worth what the best live sale quoted once the
        # earlier rungs are applied; that only happens when the router collapsed.
        floored_by = legs[-1].get("floored_by_pct") if legs else None
        route_limited = bool(floored_by and floored_by != 100 and legs[-1]["method"] == "router"
                             and not price_disagreement)
        if route_limited:
            reasons_list.append({"code": "route_limited",
                                 "text": f"The router quotes ${legs[-1]['out_usd']:,.0f} for a "
                                         f"{legs[-1]['floored_by_pct']}% sale but only ${best_quote_out:,.0f} for the whole "
                                         f"position: past that size there is no executable route, so the position is "
                                         f"valued at the best quote seen."})
        if too_shallow:
            reasons_list.append({"code": "pools_too_shallow",
                                 "text": f"The pools it can use hold only ${pool_depth:,.0f} against a "
                                         f"${nominal or 0:,.0f} position, so no pool-depth estimate is published."})
        if best_any and best_any.get("confirmed") is False:
            reasons_list.append({"code": "single_sample",
                                 "text": "The winning sale was quoted again and the route did not answer, so "
                                         "this value is one sample, not a confirmed one."})
        rows.append({
            "mint": mint, "symbol": (market.get(mint) or {}).get("symbol") or ("SOL" if mint == SOL_MINT else "UNKNOWN"),
            "name": (market.get(mint) or {}).get("name") or ("Solana" if mint == SOL_MINT else "Unknown token"),
            "logo": (risk.get("logo") or (market.get(mint) or {}).get("logo")),
            "amount": item["amount"], "decimals": item.get("decimals"), "program": item.get("program"),
            "price_usd": price, "nominal_usd": _round(nominal), "realizable_usd": _round(real),
            "haircut_pct": _display_haircut(nominal, real), "method": method,
            "detail": "full" if deep_check else "pools",
            "price_source": item.get("price_source") or "market",
            "probe": ({"usd": PROBE_USD, "out_usd": _round(probe["out_usd"]),
                       "price_usd": _round(probe_price, 8)} if probe and probe_price else None),
            "price_suspect": price_suspect,
            "route_limited": route_limited,
            "sellable_pct": (floored_by if route_limited else (100 if real is not None else None)),
            "sellable_size_usd": (legs[-1].get("floored_by_usd") if route_limited
                                  else (_round(nominal) if real is not None else None)),
            "unsold_nominal_usd": (_round((nominal or 0) * (1 - (floored_by if route_limited else 100) / 100))
                                   if nominal is not None and real is not None else None),
            "impact_usd": (_round((nominal or 0) * ((floored_by if route_limited else 100) / 100) - real)
                           if nominal is not None and real is not None else None),
            "pool_depth_usd": _round(pool_depth) if pools else None,
            "best_size_pct": floored_by if route_limited else None,
            "quote_available": bool(top_quote),
            "confirmed": (best_any.get("confirmed") if best_any else None),
            "router": ({"out_usd": _round(top_quote["out_usd"]), "impact_pct": _round(top_quote.get("impact_pct"), 3),
                        "route": top_quote.get("route")} if top_quote else None),
            "pool_model": {"out_usd": _round(pool_result["out_usd"]) if pools and not too_shallow else None,
                           "impact_pct": _round(pool_result.get("impact_pct"), 3) if pools else None,
                           "routes": pool_result["routes"]},
            "deepest_pool": ({"name": deepest.get("name") or "Pool", "reserve_usd": _round(deepest.get("reserve_usd")),
                              "volume_h24_usd": _round(deepest.get("volume_h24_usd")),
                              "age_days": _round(pool_age_days(deepest.get("created_at")), 1)} if deepest else None),
            "verdict": "unknown" if price_disagreement else verdict(pools, real, nominal, has_route=method == "router"),
            "reasons": reasons_list,
            "risk": {key: risk.get(key) for key in ("mint_authority", "freeze_authority", "top10_pct", "holders", "honeypot")},
            "ladder": legs,
        })

    # The row values answer "what would this position get on its own". A wallet
    # is not sold that way, so the covered book is sold once, in order, against
    # shared pool state: the sequence is what the portfolio actually pays, and
    # the difference is the liquidity the independent quotes would have claimed
    # twice. It is a pure function of the rows below, so it can be replayed.
    simulation_inputs = [{"symbol": row["symbol"], "mint": row["mint"], "amount": row["amount"],
                          "price_usd": row["price_usd"], "nominal_usd": row["nominal_usd"],
                          "realizable_usd": row["realizable_usd"], "sellable_pct": row["sellable_pct"],
                          "method": row["method"], "pools": row_pools.get(row["mint"], [])}
                         for row in rows if row["realizable_usd"] is not None]
    sol_pools = []
    if settlement_needed(simulation_inputs):
        try:
            sol_pools = deps.coingecko.pools(SOL_MINT) or []
        except Exception:
            sol_pools = []
    simulation = build_simulation(simulation_inputs, sol_pools=sol_pools)
    simulation["as_of"] = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    simulation["wallet"] = wallet
    simulation["build"] = {"version": VERSION, "id": BUILD_ID}
    by_mint = {step["mint"]: step for step in simulation["steps"]}
    for row in rows:
        step = by_mint.get(row["mint"])
        if step is None:
            continue
        row["simulation"] = {"order": step["order"], "proceeds_usd": _round(step["proceeds_usd"]),
                             "sold_nominal_usd": _round(step["sold_nominal_usd"]),
                             "residual_nominal_usd": _round(step["residual_nominal_usd"]),
                             "basis": step["basis"], "stopped": step["stopped"],
                             "settlement_cost_usd": (None if step["settlement_cost_usd"] is None
                                                     else _round(step["settlement_cost_usd"]))}

    # Matched coverage: a position contributes to both sides of the headline or
    # to neither. Everything else is counted and disclosed as unknown.
    estimated = [row for row in rows if row["realizable_usd"] is not None]
    excluded_rows = [row for row in rows if row["realizable_usd"] is None and row["price_usd"] is not None]
    rest_priced = [item for item in rest if item.get("price_usd") is not None]
    rest_unpriced = [item for item in rest if item.get("price_usd") is None]
    unpriced_rows = [row for row in rows if row["price_usd"] is None]
    nominal_total = sum(row["nominal_usd"] or 0 for row in estimated)
    real_total = sum(row["realizable_usd"] for row in estimated)
    excluded_nominal = sum(row["nominal_usd"] or 0 for row in excluded_rows) + \
        sum(item["nominal_usd"] or 0 for item in rest_priced)
    excluded_count = len(excluded_rows) + len(rest_priced)
    haircut_total = max(0.0, nominal_total - real_total)
    offenders = [row for row in estimated if (row["nominal_usd"] or 0) > row["realizable_usd"]]
    offender = max(offenders, key=lambda row: (row["nominal_usd"] or 0) - row["realizable_usd"], default=None)
    methods = {row["method"] for row in estimated if row["method"]}
    method = "mixed" if len(methods) > 1 else next(iter(methods), "pool-model")
    unpriced_total = len(unpriced_rows) + len(rest_unpriced)
    sold_nominal = sum((row["nominal_usd"] or 0) * (row["sellable_pct"] or 0) / 100 for row in estimated)
    unsold_nominal = max(0.0, nominal_total - sold_nominal)
    impact = max(0.0, sold_nominal - real_total)
    portfolio_total = float(simulation["proceeds_usd"])
    portfolio_gap = max(0.0, real_total - portfolio_total)
    method_gap = max(0.0, real_total - float(simulation["independent_usd"]))
    sequencing_cost = float(simulation["sequencing_cost_usd"])
    if nominal_total > 0:
        sentence = (f"Your wallet shows ${nominal_total:,.0f} across the holdings we could estimate. "
                    f"Today, buyers' best quotes would pay about ${real_total:,.0f} for ${sold_nominal:,.0f} of it — "
                    f"${impact:,.0f} of that screen value goes to price impact — and the other ${unsold_nominal:,.0f} "
                    f"is screen value that no quote we could get would pay for at any of the sizes we tried, so those "
                    f"tokens stay in the wallet. Sold all at once instead of one position at a time, the same book "
                    f"returns ${portfolio_total:,.0f}, ${portfolio_gap:,.0f} less: ${method_gap:,.0f} because a position "
                    f"priced on the pool curve is valued below its own quote, ${sequencing_cost:,.0f} because the "
                    f"sales share one SOL/USDC settlement market and each leaves less depth behind.")
        if excluded_count:
            sentence += (f" Another {excluded_count} position(s) worth ${excluded_nominal:,.0f} could not be estimated."
                         if excluded_nominal > 0 else f" Another {excluded_count} position(s) could not be priced.")
    else:
        sentence = "This wallet holds no tokens with a known price."
    report = {
        "ok": True, "wallet": wallet, "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "build": {"version": VERSION, "id": BUILD_ID},
        "currency": {"code": "usd", "symbol": "$", "rate": 1.0},
        "headline": {"label": "Covered holdings",
                     "sellable_usd": _round(real_total),
                     "portfolio_usd": _round(portfolio_total),
                     "portfolio_gap_usd": _round(portfolio_gap),
                     "portfolio_gap_pct": _round(portfolio_gap / real_total * 100, 1) if real_total else None,
                     "method_gap_usd": _round(method_gap),
                     "sequencing_cost_usd": _round(sequencing_cost),
                     "quote_sum_usd": _round(real_total),
                     "sold_nominal_usd": _round(sum((row["nominal_usd"] or 0) * (row["sellable_pct"] or 0) / 100
                                                    for row in estimated)),
                     "unsold_nominal_usd": _round(sum(row["unsold_nominal_usd"] or 0 for row in estimated)),
                     "impact_usd": _round(sum(row["impact_usd"] or 0 for row in estimated)),
                     "nominal_usd": _round(nominal_total), "realizable_usd": _round(real_total),
                     "haircut_usd": _round(haircut_total), "haircut_pct": _display_haircut(nominal_total, real_total),
                     "sentence": sentence,
                     "biggest_offender": ({"symbol": offender["symbol"], "haircut_usd": _round((offender["nominal_usd"] or 0) - offender["realizable_usd"])} if offender else None),
                     "method": method, "coverage": {
                         "estimated": len(estimated), "deep": len(deep), "pools_checked": len(pooled),
                         "excluded_count": excluded_count, "excluded_nominal_usd": _round(excluded_nominal),
                         "unpriced_count": unpriced_total,
                         "skipped": total_accounts - len(balances)}},
        "token_count": total_accounts, "analyzed_count": len(deep), "pools_checked_count": len(pooled),
        "truncated": truncated,
        "not_estimated": {"count": excluded_count, "nominal_usd": _round(excluded_nominal),
                          "unpriced_count": unpriced_total, "skipped": total_accounts - len(balances)},
        "incomplete": bool(unpriced_total or excluded_count or truncated),
        "rows": rows, "sources": ["CoinGecko onchain API", "Solana RPC"] + (["Jupiter"] if any(quotes.values()) else []),
        "simulation": simulation,
        "note": "Estimates only: real fills depend on routing, fees and MEV.",
    }
    stats = deps.cache.stats()
    elapsed_ms = int((time.monotonic() - started) * 1000)
    log.info("report wallet=%s tokens=%d ms=%d upstream_calls=%d cache_hits=%d",
             wallet[:6], len(balances), elapsed_ms, getattr(deps.http, "calls", 0) - calls_before,
             stats["hits"] - cache_before["hits"])
    return report


class ReportError(RuntimeError):
    def __init__(self, code, message):
        self.code, self.message = code, message
        super().__init__(message)
