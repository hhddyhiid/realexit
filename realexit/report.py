"""Wallet report assembly. All external clients are injected for offline tests."""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

from .config import ANALYZE_MAX, JUPITER_MAX_TOKENS, MAX_PRICE_TOKENS, SOL_MINT, USDC_MINT
from .exit_model import (POOL_TVL_CEILING_USD, counts_as_usd, haircut, ladder, realise, reasons,
                         select_pools, verdict)
from .coingecko import pool_age_days
from .http import HttpError, url_with_query

log = logging.getLogger(__name__)

# The ladder is only useful if every leg is measured the same way, so a holding
# is quoted at all three sizes or priced by the pool model at all three.
QUOTE_SIZES = (25, 50, 100)


class Dependencies:
    def __init__(self, solana, coingecko, http, cache, *, jupiter_base, analyze_max=ANALYZE_MAX,
                 jupiter_max=JUPITER_MAX_TOKENS):
        self.solana, self.coingecko, self.http, self.cache = solana, coingecko, http, cache
        self.jupiter_base, self.analyze_max, self.jupiter_max = jupiter_base, analyze_max, jupiter_max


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


def _rpc_error(exc):
    if isinstance(exc, HttpError) and exc.status == 429:
        return "rate_limited", "Solana is receiving too many requests. Please try again shortly."
    return "upstream_busy", "Solana is temporarily busy. Please try again shortly."


def _quote(deps, mint, amount, decimals):
    if mint == USDC_MINT:  # already dollars; the router has no USDC -> USDC market
        return {"out_usd": float(amount), "impact_pct": 0.0, "route": "stablecoin, 1:1"}
    try:
        raw_amount = int(round(amount * (10 ** decimals)))
        if raw_amount <= 0:
            return None
        key = ("jupiter", mint, raw_amount)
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


def _tail_estimate(items, market):
    """Model the positions below the per-token analysis cut.

    Their prices already arrived in the batched call, so the only missing piece
    is depth. The token's total reserve from the batch endpoint is used as one
    synthetic pool — clearly a coarser estimate than an individually analysed
    row, but it keeps the wallet total honest instead of silently leaving a
    third of the wallet out of the headline.
    """
    nominal = real = excluded = 0.0
    priced = no_depth = 0
    for item in items:
        price = item.get("price_usd")
        if price is None:
            continue
        priced += 1
        value = item["amount"] * price
        info = market.get(item["mint"]) or {}
        reserve = info.get("reserve_usd")
        if reserve and 0 < reserve <= POOL_TVL_CEILING_USD:
            # The batch endpoint gives the token's total reserve, not the pair
            # composition, so this is a single synthetic pool marked aggregate:
            # coarser than an analysed row (which checks what each pair pays
            # out in), but it keeps the wallet total complete instead of
            # silently dropping a third of the wallet from the headline.
            pool = {"name": "Aggregate pools", "reserve_usd": reserve, "price_usd": price,
                    "volume_h24_usd": info.get("volume_h24_usd"), "created_at": None,
                    "aggregate": True}
            nominal += value
            real += realise(item["amount"], [pool])["out_usd"]
        else:
            # A price with no usable pool is an unknown exit, not a total loss.
            no_depth += 1
            excluded += value
    return {"count": len(items), "priced_count": priced, "nominal_usd": nominal,
            "realizable_usd": real, "no_depth_count": no_depth, "excluded_nominal_usd": excluded}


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
        item["nominal_usd"] = item["amount"] * price if price is not None else None

    ranked = sorted(balances, key=lambda b: (b["nominal_usd"] is not None, b["nominal_usd"] or 0), reverse=True)
    selected = ranked[:deps.analyze_max]
    remaining = ranked[deps.analyze_max:]

    def analyze(item):
        mint = item["mint"]
        try:
            pools = deps.coingecko.pools(mint) or []
        except Exception:
            pools = []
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
            item["nominal_usd"] = item["amount"] * price if price is not None else None
        return item, pools, risk

    analyzed_data = {}
    # Keep per-token API latency bounded; each worker is independently mockable.
    with ThreadPoolExecutor(max_workers=min(12, max(1, len(selected)))) as executor:
        futures = [executor.submit(analyze, item) for item in selected]
        for future in as_completed(futures):
            item, pools, risk = future.result()
            analyzed_data[item["mint"]] = (pools, risk)

    # Re-sort selected rows if a missing batch price was recovered from pools.
    selected.sort(key=lambda b: (b["nominal_usd"] is not None, b["nominal_usd"] or 0), reverse=True)
    quote_candidates = [b for b in selected if b.get("amount", 0) > 0 and b.get("price_usd") is not None]
    quote_candidates = quote_candidates[:deps.jupiter_max]

    def quote_all(item):
        return item["mint"], {pct: _quote(deps, item["mint"], item["amount"] * pct / 100,
                                          item.get("decimals", 0)) for pct in QUOTE_SIZES}

    quotes = {}
    with ThreadPoolExecutor(max_workers=min(8, max(1, len(quote_candidates)))) as executor:
        futures = [executor.submit(quote_all, item) for item in quote_candidates]
        for future in as_completed(futures):
            mint, by_size = future.result()
            quotes[mint] = {pct: value for pct, value in by_size.items() if value}

    rows = []
    for item in selected:
        mint = item["mint"]
        pools, risk = analyzed_data.get(mint, ([], {}))
        all_pools = pools
        pools = select_pools(pools, 3)
        if not pools and all_pools:
            pools = sorted(all_pools, key=lambda p: p.get("reserve_usd") or 0, reverse=True)[:1]
        price = item.get("price_usd")
        nominal = item.get("nominal_usd")
        quote_sizes = quotes.get(mint) or {}
        # The batch price and the pool's own price are two independent CoinGecko
        # reads. When they disagree by more than half, the token's price is not
        # trustworthy and a pool-model number would be fiction (a market price
        # 7x below the pool price would print a "gain" on a forced sale). A live
        # router quote is executable evidence, so it is kept.
        price_disagreement = bool(
            price and pools and pools[0].get("price_usd")
            and abs(float(pools[0]["price_usd"]) / float(price) - 1) > 0.5
            and not quote_sizes.get(100))
        pool_result = realise(item["amount"], pools)
        if price_disagreement:
            pool_result = {"out_usd": 0.0, "unsold_tokens": item["amount"], "routes": [],
                           "impact_pct": None, "usd": 0.0, "spot_usd": 0.0, "rounds": 0, "pools_used": 0}
            legs = [{"sell_pct": pct, "tokens": _round(item["amount"] * pct / 100, 8), "nominal_usd": None,
                     "out_usd": None, "haircut_pct": None, "method": None} for pct in QUOTE_SIZES]
        else:
            legs = ladder(item["amount"], price, pools, quote_sizes)
        for leg in legs:
            leg["tokens"] = _round(leg["tokens"], 8)
            leg["nominal_usd"] = _round(leg["nominal_usd"])
            leg["out_usd"] = _round(leg["out_usd"])
            leg["haircut_pct"] = _round(leg["haircut_pct"], 1)
        top_quote = quote_sizes.get(100)
        # One source of truth: the row's exit value is the 100% rung of its own ladder.
        real = legs[-1]["out_usd"] if legs else None
        method = legs[-1]["method"] if legs else None
        if real is not None and real <= 0 and not top_quote:
            # A pool that can pay nothing is indistinguishable from no market;
            # printing "$0" would be a claim the data does not support.
            legs = [{"sell_pct": pct, "tokens": _round(item["amount"] * pct / 100, 8), "nominal_usd": None,
                     "out_usd": None, "haircut_pct": None, "method": None} for pct in QUOTE_SIZES]
            real, method = None, None
        impact = (top_quote.get("impact_pct") if method == "router" else pool_result.get("impact_pct")) \
            if (top_quote or pools) else None
        deepest = pools[0] if pools else None
        ignored_pools = len([p for p in all_pools if not counts_as_usd(p)]) if all_pools else 0
        reasons_list = reasons(pools, risk, pool_result["unsold_tokens"], bool(top_quote),
                               ignored_pools=ignored_pools, price_stale=price_disagreement)
        if price_disagreement:
            reasons_list = [r for r in reasons_list if r["code"] != "unsold_leftover"]
            reasons_list.append({"code": "price_disagreement",
                                 "text": "The two CoinGecko price sources for this token disagree by more than half, so no exit estimate is published."})
        row = {
            "mint": mint, "symbol": (market.get(mint) or {}).get("symbol") or ("SOL" if mint == SOL_MINT else "UNKNOWN"),
            "name": (market.get(mint) or {}).get("name") or ("Solana" if mint == SOL_MINT else "Unknown token"),
            "logo": (risk.get("logo") or (market.get(mint) or {}).get("logo")),
            "amount": item["amount"], "decimals": item.get("decimals"), "program": item.get("program"),
            "price_usd": price, "nominal_usd": _round(nominal), "realizable_usd": _round(real),
            "haircut_pct": _display_haircut(nominal, real), "method": method,
            "router": ({"out_usd": _round(top_quote["out_usd"]), "impact_pct": _round(top_quote.get("impact_pct"), 3),
                        "route": top_quote.get("route")} if top_quote else None),
            "pool_model": {"out_usd": _round(pool_result["out_usd"]) if pools else None,
                           "impact_pct": _round(pool_result.get("impact_pct"), 3) if pools else None,
                           "unsold_tokens": _round(pool_result["unsold_tokens"], 8) if pools else None,
                           "routes": pool_result["routes"]},
            "deepest_pool": ({"name": deepest.get("name") or "Pool", "reserve_usd": _round(deepest.get("reserve_usd")),
                              "volume_h24_usd": _round(deepest.get("volume_h24_usd")),
                              "age_days": _round(pool_age_days(deepest.get("created_at")), 1)} if deepest else None),
            "verdict": "unknown" if price_disagreement else verdict(pools, real, nominal, has_route=method == "router", unsold_tokens=pool_result["unsold_tokens"]),
            "reasons": reasons_list, "risk": {key: risk.get(key) for key in ("mint_authority", "freeze_authority", "top10_pct", "holders", "honeypot")},
            "ladder": legs,
        }
        rows.append(row)

    tail = _tail_estimate(remaining, market)
    unpriced_tail = sum(1 for item in remaining if item.get("price_usd") is None)

    # The headline is a matched comparison: the same positions contribute to
    # both numbers. A position whose exit cannot be estimated is left out of
    # both and counted as excluded, never treated as a total loss.
    priced_rows = [row for row in rows if row["realizable_usd"] is not None]
    unpriced_rows = [row for row in rows if row["realizable_usd"] is None]
    nominal_total = sum(row["nominal_usd"] or 0 for row in priced_rows) + tail["nominal_usd"]
    real_total = sum(row["realizable_usd"] for row in priced_rows) + tail["realizable_usd"]
    excluded_count = len(unpriced_rows) + tail["no_depth_count"]
    excluded_nominal = sum(row["nominal_usd"] or 0 for row in unpriced_rows) + tail["excluded_nominal_usd"]
    haircut_total = max(0.0, nominal_total - real_total)
    offenders = [row for row in priced_rows if (row["nominal_usd"] or 0) > row["realizable_usd"]]
    offender = max(offenders, key=lambda row: (row["nominal_usd"] or 0) - row["realizable_usd"], default=None)
    methods = {row["method"] for row in rows if row["method"]}
    if tail["priced_count"]:
        methods.add("pool-aggregate")
    method = "mixed" if len(methods) > 1 else next(iter(methods), "pool-model")
    if nominal_total > 0:
        sentence = (f"Your wallet shows ${nominal_total:,.0f}. Today you could get about ${real_total:,.0f}. "
                    f"${haircut_total:,.0f} of it is paper.")
        if excluded_count:
            sentence += (f" Another {excluded_count} position(s) worth ${excluded_nominal:,.0f} could not be estimated."
                         if excluded_nominal > 0 else f" Another {excluded_count} position(s) could not be priced.")
    else:
        sentence = "This wallet holds no tokens with a known price."
    unpriced_total = len(unpriced_rows) + unpriced_tail
    report = {
        "ok": True, "wallet": wallet, "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "currency": {"code": "usd", "symbol": "$", "rate": 1.0},
        "headline": {"nominal_usd": _round(nominal_total), "realizable_usd": _round(real_total),
                     "haircut_usd": _round(haircut_total), "haircut_pct": _display_haircut(nominal_total, real_total),
                     "sentence": sentence,
                     "biggest_offender": ({"symbol": offender["symbol"], "haircut_usd": _round((offender["nominal_usd"] or 0) - offender["realizable_usd"])} if offender else None),
                     "method": method, "priced_tokens": len(priced_rows) + tail["priced_count"], "unpriced_tokens": unpriced_total,
                     "coverage": {"analyzed": len(priced_rows), "aggregate": tail["priced_count"],
                                  "excluded_count": excluded_count, "excluded_nominal_usd": _round(excluded_nominal)}},
        "token_count": total_accounts, "analyzed_count": len(selected), "truncated": truncated,
        "unanalyzed": {"count": len(remaining), "nominal_usd": _round(tail["nominal_usd"]),
                       "realizable_usd": _round(tail["realizable_usd"]), "method": "pool-aggregate",
                       "priced_count": tail["priced_count"], "unknown_count": unpriced_tail,
                       "no_depth_count": tail["no_depth_count"],
                       "excluded_nominal_usd": _round(tail["excluded_nominal_usd"]),
                       "skipped": total_accounts - len(balances)},
        "incomplete": bool(unpriced_total or excluded_count or truncated),
        "rows": rows, "sources": ["CoinGecko onchain API", "Solana RPC"] + (["Jupiter"] if any(quotes.values()) else []),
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
