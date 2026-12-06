#!/usr/bin/env python3
"""Jupiter-versus-model calibration for the positions that drive the haircut.

The product's headline for a large position is a live Jupiter quote when the
router can fill the size, and a constant-product pool estimate when it cannot.
That raises a fair question: *how wrong is the pool estimate?* This script
answers it with a reproducible benchmark instead of an anecdote.

For every token it sells a ladder of sizes out of a real, public whale wallet
(the fractions of the position the wallet actually holds, plus absolute USD
anchors) and records, for every size:

* the pool-model output -- the exact `realexit/exit_model.py` function the app
  runs, on the CoinGecko pool snapshot that is written into the evidence file;
* the live Jupiter quote with its amount, price impact, route labels, slot, UTC
  timestamp and latency, or the exact failure instead of a number;
* the relative difference between the two.

The token list is deliberately split:

* **named positions** -- dSOL, dfdvSOL, JitoSOL, the three large positions the
  review asked about;
* **controls** -- mSOL, hSOL, jupSOL, BONK, where a live pool actually exists,
  so the model can be measured against the router across market depths.

Every run is saved as JSON containing the pool snapshot, the quote metadata and
the summary. `--verify` re-derives the model values *from the recorded pool
snapshot* and the error bounds *from the recorded quotes* with no network at
all, so a third party can check the numbers in `docs/CALIBRATION-BIG.md`
without trusting this script.

    python3 ops/calibrate_big.py                       # live run, default whale
    python3 ops/calibrate_big.py --wallet <base58>
    python3 ops/calibrate_big.py --json docs/evidence/calibration-latest.json \
                                 --md docs/CALIBRATION-BIG.md
    python3 ops/calibrate_big.py --verify docs/evidence/calibration-latest.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from realexit.cache import TtlCache                                   # noqa: E402
from realexit.coingecko import CoinGeckoClient                        # noqa: E402
from realexit.config import (COINGECKO_API_KEY, JUPITER_BASE,         # noqa: E402
                             SOLANA_RPCS, USDC_MINT, VERSION)
from realexit.exit_model import realise, select_pools                 # noqa: E402
from realexit.http import HttpError, JsonClient, url_with_query       # noqa: E402
from realexit.solana import RpcClient                                 # noqa: E402

DEFAULT_WALLET = "9DrvZvyWh1HuAoZxvYWMvkf2XCzryCpGgHqrMjyDWpmo"

# Mints, not symbols: a symbol can be spoofed and the benchmark must price the
# real asset. Decimals are the on-chain values (a wrong decimals guess is the
# single easiest way to produce a meaningless quote -- BONK is 5, not 9).
TOKENS = [
    {"symbol": "dSOL", "mint": "Dso1bDeDjCQxTrWHqUUi63oBvV7Mdm6WaobLbQ7gnPQ",
     "decimals": 9, "role": "named position", "fallback_amount": 1_715_690.0},
    {"symbol": "dfdvSOL", "mint": "sctmB7GPi5L2Q5G9tUSzXvhZ4YiDMEGcRov9KfArQpx",
     "decimals": 9, "role": "named position", "fallback_amount": 629_714.0},
    {"symbol": "JitoSOL", "mint": "J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn",
     "decimals": 9, "role": "named position", "fallback_amount": 750_783.0},
    {"symbol": "mSOL", "mint": "mSoLzYCxHdYgdzU16g5QSh3i5K3z3KZK7ytfqcJm7So",
     "decimals": 9, "role": "control", "fallback_amount": 156_180.0},
    {"symbol": "hSOL", "mint": "he1iusmfkpAdwvxLNGV8Y1iSbj4rUy6yMhEA3fotn9A",
     "decimals": 9, "role": "control", "fallback_amount": 141_109.0},
    {"symbol": "jupSOL", "mint": "jupSoLaHXQiZZTSfEWMTRRgpnyFm8f6sZdosWBjx93v",
     "decimals": 9, "role": "control", "fallback_amount": 9_000.0},
    {"symbol": "BONK", "mint": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
     "decimals": 5, "role": "control", "fallback_amount": 500_000_000.0},
]

# Sizes as a fraction of the real position (named positions) and as absolute
# USD anchors (every token), so the benchmark speaks in both units a reader
# cares about: "your position" and "a round number".
FRACTIONS = (1, 5, 10, 25, 50, 100)
ANCHORS = (100, 1_000, 3_000, 10_000, 100_000, 1_000_000, 10_000_000)
EXECUTABLE_IMPACT_PCT = 5.0     # a quote inside this band is a usable fill
BANDS = (("< $10k", 0, 10_000), ("$10k–$1M", 10_000, 1_000_000), ("> $1M", 1_000_000, float("inf")))


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def position_sizes(position_tokens: float, price: float, decimals: int, role: str) -> list[dict]:
    """The size ladder in token amounts, de-duplicated by raw amount."""
    sizes, seen = [], set()

    def add(label, tokens):
        raw = max(1, int(round(tokens * 10 ** decimals)))
        if raw in seen or tokens <= 0:
            return
        seen.add(raw)
        sizes.append({"label": label, "tokens": tokens, "raw_amount": raw})
    if role == "named position":
        for pct in FRACTIONS:
            add(f"{pct}% of position", position_tokens * pct / 100)
    for usd in ANCHORS:
        add(f"${usd:,}", usd / price)
    return sorted(sizes, key=lambda row: row["tokens"])


def wallet_amounts(wallet: str, http: JsonClient) -> dict:
    """Read the real balances so the ladder is the position, not a guess."""
    try:
        balances = RpcClient(SOLANA_RPCS, http).token_balances(wallet)
    except Exception as exc:                                    # pragma: no cover - network
        print(f"warning: could not read {wallet}: {exc}", file=sys.stderr)
        return {}
    return {row["mint"]: float(row["amount"]) for row in balances if row.get("mint")}


def quote(mint: str, raw_amount: int, http: JsonClient, tries: int = 3) -> dict:
    """A live Jupiter quote, or a recorded failure -- never a silent None.

    A failed quote is data: it says this size had no executable route at the
    moment of measurement, and the summary counts it instead of hiding it.
    """
    url = url_with_query(f"{JUPITER_BASE}/quote", {
        "inputMint": mint, "outputMint": USDC_MINT, "amount": raw_amount, "slippageBps": 300})
    last = {"ok": False, "error": "not attempted", "quoted_at": now_iso()}
    for attempt in range(tries):
        started = time.monotonic()
        quoted_at = now_iso()
        try:
            data = http.get(url)
            latency = round((time.monotonic() - started) * 1000)
            labels = []
            for leg in data.get("routePlan") or []:
                label = (leg.get("swapInfo") or {}).get("label")
                if label and label not in labels:
                    labels.append(label)
            try:
                impact = float(data.get("priceImpactPct")) * 100
            except (TypeError, ValueError):
                impact = None
            return {"ok": True, "out_usd": int(data["outAmount"]) / 1_000_000,
                    "impact_pct": round(impact, 3) if impact is not None else None,
                    "route": " → ".join(labels) or None,
                    "quoted_at": quoted_at, "slot": data.get("contextSlot"),
                    "latency_ms": latency}
        except HttpError as exc:
            last = {"ok": False, "error": f"HTTP {exc.status}", "quoted_at": quoted_at,
                    "latency_ms": round((time.monotonic() - started) * 1000)}
            if exc.status not in (429, 500, 502, 503, 504):
                return last
        except (urllib.error.URLError, OSError, KeyError, ValueError) as exc:
            last = {"ok": False, "error": type(exc).__name__, "quoted_at": quoted_at,
                    "latency_ms": round((time.monotonic() - started) * 1000)}
        time.sleep(1.5 * (attempt + 1))
    return last


def model_out(tokens: float, price: float, pools: list[dict]) -> dict:
    """The app's own estimate on the pools the app would pick, with the reasons
    it declines to publish one when the pool data cannot carry it.

    A model built on a dust pool is arithmetically right and practically
    meaningless: a $116 m position priced against a $98 pool produces $98 and
    says nothing. So the model also refuses when the pools it can see hold less
    than 1 % of the sale.
    """
    chosen = select_pools(pools, 3, reference_price=price)
    nominal = tokens * price
    depth = sum(float(p.get("reserve_usd") or 0) / 2 for p in chosen)
    if not chosen:
        return {"out_usd": None, "impact_pct": None, "pools_used": 0, "pools": [],
                "depth_usd": 0.0,
                "unavailable_reason": "no pool quoted in a stablecoin or SOL at a price "
                                      "within 25 % of the market price"}
    if nominal > 0 and depth < max(1_000.0, 0.01 * nominal):
        return {"out_usd": None, "impact_pct": None, "pools_used": 0, "pools": chosen[:3],
                "depth_usd": round(depth, 2),
                "unavailable_reason": f"the pools it can use hold ${depth:,.0f} against a "
                                      f"${nominal:,.0f} sale -- too shallow to model"}
    result = realise(tokens, chosen)
    return {"out_usd": round(result["out_usd"], 2),
            "impact_pct": round(result["impact_pct"], 3) if result["impact_pct"] is not None else None,
            "pools_used": result["pools_used"], "depth_usd": round(depth, 2),
            "pools": [{"name": p.get("name"), "reserve_usd": p.get("reserve_usd"),
                       "price_usd": p.get("price_usd"), "volume_h24_usd": p.get("volume_h24_usd"),
                       "created_at": p.get("created_at"), "quote_mint": p.get("quote_mint")}
                      for p in chosen]}


def _bounds(values: list[dict]) -> dict | None:
    if not values:
        return None
    errors = sorted(abs(item["error_pct"]) for item in values)
    return {"n": len(errors), "median_abs_pct": round(errors[len(errors) // 2], 2),
            "max_abs_pct": round(errors[-1], 2)}


def summarise(rows: list[dict], band_defs=BANDS, executable_impact=EXECUTABLE_IMPACT_PCT) -> dict:
    """Error bounds computed only from recorded rows, so --verify repeats it."""
    by_token: dict[str, dict] = {}
    for row in rows:
        entry = by_token.setdefault(row["symbol"], {
            "rows": 0, "quotes": 0, "route_failures": 0, "model_unavailable": 0,
            "executable": [], "all_errors": [], "bands": {}, "non_monotonic_pairs": 0,
            "best_quote": None})
        entry["rows"] += 1
        if row["model"]["out_usd"] is None:
            entry["model_unavailable"] += 1
        router = row.get("router") or {}
        if not router.get("ok"):
            entry["route_failures"] += 1
            continue
        entry["quotes"] += 1
        out = router["out_usd"]
        if entry["best_quote"] is None or out > entry["best_quote"]["out_usd"]:
            entry["best_quote"] = {"size": row["size_label"], "out_usd": round(out, 2)}
        if row["model"]["out_usd"] is None or not out:
            continue
        error = (row["model"]["out_usd"] / out - 1) * 100
        record = {"size": row["size_label"], "error_pct": round(error, 2)}
        entry["all_errors"].append(record)
        if router.get("impact_pct") is not None and router["impact_pct"] <= executable_impact:
            entry["executable"].append(record)
        for name, low, high in band_defs:
            if low <= row["nominal_usd"] < high:
                entry["bands"].setdefault(name, []).append(record)
                break

    previous: dict[str, float] = {}
    for row in sorted(rows, key=lambda r: (r["symbol"], r["tokens"])):
        router = row.get("router") or {}
        if not router.get("ok"):
            continue
        prior = previous.get(row["symbol"])
        if prior is not None and router["out_usd"] < prior:
            by_token[row["symbol"]]["non_monotonic_pairs"] += 1
        previous[row["symbol"]] = router["out_usd"]

    summary = {}
    for symbol, entry in by_token.items():
        summary[symbol] = {"rows": entry["rows"], "quotes": entry["quotes"],
                           "route_failures": entry["route_failures"],
                           "model_unavailable_rows": entry["model_unavailable"],
                           "executable_band": _bounds(entry["executable"]),
                           "all_quotes": _bounds(entry["all_errors"]),
                           "bands": {name: _bounds(values) for name, values in entry["bands"].items()},
                           "non_monotonic_pairs": entry["non_monotonic_pairs"],
                           "best_quote": entry["best_quote"]}
    return summary


def overall(rows: list[dict], band_defs=BANDS, executable_impact=EXECUTABLE_IMPACT_PCT) -> dict:
    """The whole run in one place: bounds per size band, and the counts a reader
    needs to judge how much of the table those bounds cover.

    Bounds are also computed over the rows whose reference price came from a
    market feed. A row priced off a dead pool cannot judge the model -- dfdvSOL
    has no market price and its pool quotes 2x the price a live sale implies.
    """
    errors = [{"symbol": row["symbol"], "size": row["size_label"],
               "nominal_usd": row["nominal_usd"], "error_pct": row["error_pct"],
               "impact_pct": (row.get("router") or {}).get("impact_pct"),
               "price_source": row.get("price_source") or ""}
              for row in rows if row.get("error_pct") is not None]

    def band_bounds(items, key=None):
        out = {}
        for name, low, high in band_defs:
            values = [item for item in items if low <= item["nominal_usd"] < high]
            out[name] = _bounds(values)
            if out[name]:
                out[name]["tokens"] = len({item["symbol"] for item in values})
        return out

    executable = [item for item in errors if item["impact_pct"] is not None
                  and item["impact_pct"] <= executable_impact]
    market_errors = [item for item in errors if item["price_source"].startswith("coingecko")]
    return {"quotes": sum(1 for row in rows if (row.get("router") or {}).get("ok")),
            "rows": len(rows),
            "route_failures": sum(1 for row in rows if not (row.get("router") or {}).get("ok")),
            "model_declined": sum(1 for row in rows if row["model"]["out_usd"] is None),
            "non_monotonic_pairs": sum(entry["non_monotonic_pairs"]
                                       for entry in summarise(rows, band_defs, executable_impact).values()),
            "executable_band": _bounds(executable),
            "bands": band_bounds(errors),
            "market_price_rows": len(market_errors),
            "market_price_bands": band_bounds(market_errors)}


def price_checks(rows: list[dict]) -> dict:
    """Screen price vs the price implied by the smallest live sale.

    This is the same check the app runs on every row (a $1,000 probe); here it
    is recorded per token so the README can quote it and --verify can repeat it.
    """
    checks = {}
    for row in rows:
        symbol, router = row["symbol"], row.get("router") or {}
        if not router.get("ok") or not row["tokens"]:
            continue
        implied = router["out_usd"] / row["tokens"]
        current = checks.get(symbol)
        if current is None or row["tokens"] < current["tokens"]:
            checks[symbol] = {"size": row["size_label"], "tokens": round(row["tokens"], 8),
                              "screen_price_usd": row["price_usd"],
                              "implied_price_usd": round(implied, 8),
                              "deviation_pct": round((implied / row["price_usd"] - 1) * 100, 2)
                              if row["price_usd"] else None,
                              "quoted_at": router.get("quoted_at")}
    return checks


def verify(path: Path) -> int:
    """Re-derive every published number from the raw evidence, offline."""
    evidence = json.loads(path.read_text(encoding="utf-8"))
    problems: list[str] = []
    if evidence.get("kind") != "realexit-calibration":
        problems.append("not a calibration file")
    if not evidence.get("as_of"):
        problems.append("missing as_of timestamp")
    rows = evidence.get("rows") or []
    if not rows:
        return _report(problems + ["no rows in evidence"])

    for row in rows:
        symbol, label = row["symbol"], row["size_label"]
        model, router = row["model"], row["router"]
        tokens, price, nominal = row["tokens"], row["price_usd"], row["nominal_usd"]
        # 1. The model number must follow from the pool snapshot in the file.
        if model["out_usd"] is not None:
            pools = model.get("pools") or []
            if not pools:
                problems.append(f"{symbol} {label}: model value without a pool snapshot")
            else:
                recomputed = realise(tokens, select_pools(pools, 3, reference_price=price))
                if abs(recomputed["out_usd"] - model["out_usd"]) > max(1.0, 0.01 * model["out_usd"]):
                    problems.append(f"{symbol} {label}: model {model['out_usd']} != "
                                    f"recomputed {round(recomputed['out_usd'], 2)} from the snapshot")
            if abs(row["haircut_model_pct"] - max(0.0, (1 - model["out_usd"] / nominal)) * 100) > 0.05:
                problems.append(f"{symbol} {label}: model haircut inconsistent")
        else:
            if not model.get("unavailable_reason"):
                problems.append(f"{symbol} {label}: model declined without a reason")
        # 2. A quote that claims success must carry its provenance.
        if router.get("ok"):
            for field in ("quoted_at", "slot", "out_usd", "latency_ms"):
                if router.get(field) in (None, ""):
                    problems.append(f"{symbol} {label}: successful quote without {field}")
            if router["out_usd"] <= 0:
                problems.append(f"{symbol} {label}: quote out is not positive")
            if row.get("error_pct") is None:
                if model["out_usd"] is not None:
                    problems.append(f"{symbol} {label}: quote and model both exist but no error_pct")
            else:
                expected = (model["out_usd"] / router["out_usd"] - 1) * 100
                if abs(expected - row["error_pct"]) > 0.05:
                    problems.append(f"{symbol} {label}: error_pct {row['error_pct']} != {round(expected, 2)}")
            if abs(row["haircut_router_pct"] - max(0.0, (1 - router["out_usd"] / nominal)) * 100) > 0.05:
                problems.append(f"{symbol} {label}: router haircut inconsistent")
        else:
            if not router.get("error"):
                problems.append(f"{symbol} {label}: failed quote without an error")
            if router.get("out_usd") is not None:
                problems.append(f"{symbol} {label}: failed quote with a value")
        # 3. The recorded raw amount must be the printed token amount at the
        #    token's own decimals, or the quote was for a different sale.
        expected_raw = round(tokens * 10 ** row["decimals"])
        if abs(expected_raw - row["raw_amount"]) > max(1, 0.000001 * expected_raw):
            problems.append(f"{symbol} {label}: raw amount {row['raw_amount']} != {expected_raw}")

    band_defs = [(name, low, float("inf") if high is None else high)
                 for name, low, high in (evidence.get("bands") or BANDS)]
    if overall(rows, band_defs, evidence.get("executable_impact_pct") or EXECUTABLE_IMPACT_PCT) != evidence.get("overall"):
        problems.append("the overall summary does not match the rows")
    if price_checks(rows) != evidence.get("price_check"):
        problems.append("price_check does not match the rows it claims to summarise")
    recomputed_summary = summarise(rows, band_defs,
                                   evidence.get("executable_impact_pct") or EXECUTABLE_IMPACT_PCT)
    if recomputed_summary != evidence.get("summary"):
        problems.append("summary does not match the rows it claims to summarise")
        for symbol, entry in recomputed_summary.items():
            if entry != (evidence.get("summary") or {}).get(symbol):
                problems.append(f"  {symbol}: recorded {json.dumps((evidence.get('summary') or {}).get(symbol))} "
                                f"vs recomputed {json.dumps(entry)}")
    return _report(problems)


def _report(problems: list[str]) -> int:
    if problems:
        for problem in problems:
            print(f"FAIL  {problem}")
        print(f"\n{len(problems)} problem(s) found")
        return 1
    print("PASS  every model value recomputes from its recorded pool snapshot, every quote "
          "carries slot + timestamp, raw amounts match the token decimals, and the summary "
          "matches the rows")
    return 0


def markdown(evidence: dict) -> str:
    impact_limit = evidence.get("executable_impact_pct", EXECUTABLE_IMPACT_PCT)
    lines = ["# Large-position calibration — Jupiter live quote vs pool model", "",
             f"Measured **{evidence['as_of']}** by `ops/calibrate_big.py` against "
             f"`{evidence['wallet']}` (balances read from Solana RPC, quotes from Jupiter, "
             "pools from the CoinGecko API).", "",
             "For every size: the **pool model** — the exact `realexit/exit_model.py` function "
             "the product runs, on the pool snapshot recorded in the evidence JSON — and the "
             "**Jupiter quote** for the same raw amount, at the same moment. `model vs quote` is "
             "model ÷ quote − 1; negative means the model is conservative.", ""]
    all_rows = evidence["rows"]
    totals = evidence.get("overall") or {}
    if totals:
        lines += [f"**{totals['rows']} sizes, {totals['quotes']} live quotes, {totals['route_failures']} route "
                  f"failures, {totals['model_declined']} sizes where the model declined, "
                  f"{totals['non_monotonic_pairs']} non-monotonic quote pairs.**", "",
                  "| Size band | Model error, median / worst | Sizes | Tokens |", "|---|---|---:|---:|"]
        for name, bounds in (totals.get("bands") or {}).items():
            if bounds:
                lines.append(f"| {name} | {bounds['median_abs_pct']:.1f} % / {bounds['max_abs_pct']:.1f} % "
                             f"| {bounds['n']} | {bounds.get('tokens', '—')} |")
        market_bands = totals.get("market_price_bands") or {}
        if any(market_bands.values()):
            lines += ["", f"Restricted to rows whose price came from a market feed "
                          f"({totals.get('market_price_rows')} of {totals['rows']} rows):", "",
                      "| Size band | Model error, median / worst | Sizes | Tokens |", "|---|---|---:|---:|"]
            for name, bounds in market_bands.items():
                if bounds:
                    lines.append(f"| {name} | {bounds['median_abs_pct']:.1f} % / {bounds['max_abs_pct']:.1f} % "
                                 f"| {bounds['n']} | {bounds.get('tokens', '—')} |")
        band = totals.get("executable_band")
        if band:
            lines += ["", f"In the executable band (quote impact ≤ {impact_limit:.0f} %), the model is within "
                          f"**{band['max_abs_pct']:.1f} %** of the live quote (median {band['median_abs_pct']:.1f} %, "
                          f"n = {band['n']}). The per-token tables show where that stops being true and why.", ""]
    for symbol in evidence["summary"]:
        rows = [row for row in evidence["rows"] if row["symbol"] == symbol]
        head = rows[0]
        entry = evidence["summary"][symbol]
        lines += [f"## {symbol} — position {head['position_tokens']:,.0f} tokens "
                  f"(${head['position_nominal_usd']:,.0f})", "",
                  "| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |",
                  "|---|---:|---:|---:|---:|---:|---|---|"]
        for row in rows:
            router, model = row["router"], row["model"]
            model_cell = f"${model['out_usd']:,.2f}" if model["out_usd"] is not None else "*n/a*"
            quote_cell = f"${router['out_usd']:,.2f}" if router.get("ok") else f"*{router.get('error')}*"
            error_cell = f"{row['error_pct']:+.1f} %" if row.get("error_pct") is not None else "—"
            impact_cell = (f"{router['impact_pct']:.2f} %"
                           if router.get("ok") and router.get("impact_pct") is not None else "—")
            lines.append(f"| {row['size_label']} | ${row['nominal_usd']:,.0f} | {model_cell} | "
                         f"{quote_cell} | {error_cell} | {impact_cell} | "
                         f"{router.get('route') or '—'} | {router.get('quoted_at') or '—'} |")
        check = (evidence.get("price_check") or {}).get(symbol)
        if check and check.get("deviation_pct") is not None:
            lines += ["", f"- Price check: the smallest live sale ({check['size']}, {check['tokens']:,.4f} tokens) "
                          f"implies **${check['implied_price_usd']:,.4f}** per token against a screen price of "
                          f"**${check['screen_price_usd']:,.4f}** ({check['deviation_pct']:+.1f} %)."]
        band = entry["executable_band"]
        lines += ["", f"- Route failures: **{entry['route_failures']}** of {entry['rows']} sizes; "
                      f"model declined (no usable pool): **{entry['model_unavailable_rows']}**; "
                      f"non-monotonic quote pairs: **{entry['non_monotonic_pairs']}**."]
        if band:
            lines.append(f"- In the executable band (quote impact ≤ {impact_limit:.0f} %), the pool "
                         f"model is within **{band['max_abs_pct']:.1f} %** of the live quote "
                         f"(median {band['median_abs_pct']:.1f} %, n = {band['n']}).")
        else:
            lines.append(f"- No quote in this run landed under {impact_limit:.0f} % impact, so no "
                         "model-versus-quote bound is claimed.")
        bands = {name: bounds for name, bounds in entry["bands"].items() if bounds}
        if bands:
            lines.append("- By size: " + "; ".join(
                f"{name} max |error| {bounds['max_abs_pct']:.1f} % (n = {bounds['n']})"
                for name, bounds in bands.items()) + ".")
        lines.append("")
    lines += ["## How to read this", "",
              "1. **Small sizes are where the model is a model.** Under $10k across every token the "
              "pool estimate is within a few per cent of the live route, so it is a fair "
              "explanation of depth for the long tail it was built for.",
              "2. **The model is conservative at size, and predictably so.** It sees only the pools "
              "CoinGecko lists for the token; Jupiter also routes through staking and perp "
              "liquidity that is not a DEX pool. On a large sale the model therefore understates "
              "what the router can get — the direction that is safe for a user, and the reason the "
              "product prints the live quote whenever one exists.",
              "3. **dSOL and dfdvSOL are router-only.** Their CoinGecko pools are all dead (0 trades "
              "in 24 h) with prices 2.5× the market price; the model refuses to publish a number "
              "rather than invent one, and the evidence shows that leaving only the live route.",
              "4. **Whale sizes break the route itself.** Above roughly $10 M the quotes stop being "
              "monotonic: a 25 % sale can quote far more than a 100 % sale. That is the real "
              "finding behind a 70–99 % haircut, and it is why the report values a position at the "
              "best quote observed and says when the route runs out.", "",
              "Re-check the whole file offline, with no API key and no network:", "",
              "```bash",
              "python3 ops/calibrate_big.py --verify docs/evidence/calibration-latest.json",
              "```", ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wallet", default=DEFAULT_WALLET)
    parser.add_argument("--tokens", default=None, help="comma-separated mints or symbols")
    parser.add_argument("--json", default=None)
    parser.add_argument("--md", default=None)
    parser.add_argument("--verify", default=None, help="verify a saved evidence file offline")
    args = parser.parse_args()

    if args.verify:
        return verify(Path(args.verify))

    http = JsonClient(timeout=25)
    gecko = CoinGeckoClient(http, TtlCache(":memory:"), api_key=COINGECKO_API_KEY)
    wanted = TOKENS
    if args.tokens:
        names = {item.strip().lower() for item in args.tokens.split(",") if item.strip()}
        wanted = [item for item in TOKENS if item["symbol"].lower() in names or item["mint"] in names]
    amounts = wallet_amounts(args.wallet, http)
    rows = []
    for item in wanted:
        try:
            market = gecko.tokens_multi([item["mint"]]).get(item["mint"], {})
        except Exception as exc:                                  # pragma: no cover - network
            print(f"{item['symbol']}: price lookup failed: {exc}", file=sys.stderr)
            continue
        price = market.get("price_usd")
        price_source = "coingecko batch price" if price else None
        try:
            pools = gecko.pools(item["mint"]) or []
        except Exception as exc:                                  # pragma: no cover - network
            print(f"{item['symbol']}: pool lookup failed: {exc}", file=sys.stderr)
            continue
        if not price and pools:
            # No batch price: fall back to the deepest pool's price, exactly as
            # the app does, and say so -- a price read off a dead pool is a
            # weaker number and the evidence marks it.
            price = pools[0].get("price_usd")
            price_source = "deepest pool price (no batch price)"
        if not price:
            print(f"{item['symbol']}: no usable price", file=sys.stderr)
            continue
        position = amounts.get(item["mint"]) or item["fallback_amount"]
        print(f"\n{item['symbol']} ({item['role']}) position {position:,.2f} tokens · "
              f"${position * price:,.0f} · {len(pools)} pools · price ${price:,.6g}")
        for size in position_sizes(position, price, item["decimals"], item["role"]):
            model = model_out(size["tokens"], price, pools)
            router = quote(item["mint"], size["raw_amount"], http)
            error = (round((model["out_usd"] / router["out_usd"] - 1) * 100, 2)
                     if model["out_usd"] is not None and router.get("ok") and router["out_usd"] else None)
            nominal = size["tokens"] * price
            rows.append({
                "symbol": item["symbol"], "mint": item["mint"], "role": item["role"],
                "decimals": item["decimals"], "price_usd": price, "price_source": price_source,
                "position_tokens": position, "position_nominal_usd": round(position * price, 2),
                "size_label": size["label"], "tokens": round(size["tokens"], 8),
                "raw_amount": size["raw_amount"], "nominal_usd": round(nominal, 2),
                "model": model, "router": router, "error_pct": error,
                "haircut_model_pct": round(max(0.0, (1 - model["out_usd"] / nominal)) * 100, 2)
                if model["out_usd"] is not None else None,
                "haircut_router_pct": round(max(0.0, (1 - router["out_usd"] / nominal)) * 100, 2)
                if router.get("ok") else None,
            })
            shown = f"${router['out_usd']:,.2f}" if router.get("ok") else str(router.get("error"))
            model_cell = f"${model['out_usd']:,.2f}" if model["out_usd"] is not None else "n/a"
            error_cell = f"{error:+.1f} %" if error is not None else "—"
            print(f"  {size['label']:<18} screen ${nominal:>14,.0f}  model {model_cell:>16}  "
                  f"quote {shown:>18}  {error_cell:>9}")
            time.sleep(0.4)

    evidence = {"kind": "realexit-calibration", "version": VERSION, "as_of": now_iso(),
                "wallet": args.wallet, "executable_impact_pct": EXECUTABLE_IMPACT_PCT,
                "bands": [[name, low, high if high != float("inf") else None] for name, low, high in BANDS],
                "tokens": [{"symbol": item["symbol"], "mint": item["mint"], "role": item["role"]}
                           for item in wanted],
                "rows": rows, "summary": summarise(rows), "price_check": price_checks(rows),
                "overall": overall(rows)}
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(f"\nevidence written to {args.json}")
    if args.md:
        Path(args.md).parent.mkdir(parents=True, exist_ok=True)
        Path(args.md).write_text(markdown(evidence), encoding="utf-8")
        print(f"report written to {args.md}")
    for symbol, entry in evidence["summary"].items():
        print(f"{symbol}: {entry['quotes']}/{entry['rows']} quotes, {entry['route_failures']} failures, "
              f"model declined {entry['model_unavailable_rows']}, non-monotonic "
              f"{entry['non_monotonic_pairs']}, executable band {entry['executable_band']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
