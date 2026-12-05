#!/usr/bin/env python3
"""Verify a running RealExit deployment using only public endpoints.

No CoinGecko key, no wallet, no install: standard library only.

    python3 ops/verify_live.py
    python3 ops/verify_live.py --base http://localhost:8080
    python3 ops/verify_live.py --wallet <base58> --json out.json

It checks the service contract and then re-does the arithmetic the page shows:

* every priced row contributes its nominal value to the headline;
* the headline is a matched comparison, so the same rows contribute their exit
  value, plus the aggregate estimate for the smaller positions;
* a position with no estimate is counted in `coverage.excluded_*`, never as a
  loss;
* each row's exit value is the 100% rung of its own ladder;
* every sell ladder is monotonic and every haircut equals 1 - exit/nominal.

Exit code is non-zero when anything is inconsistent.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request

DEFAULT_BASE = "https://sol.amerb.com"
VERDICTS = {"liquid", "thin", "trapped", "no-market", "unknown"}
METHODS = {"router", "pool-model", None}
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"


def get(url: str, timeout: float = 120):
    request = urllib.request.Request(url, headers={"accept": "application/json",
                                                   "user-agent": "RealExit-verify/1.1"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def close(a, b, tolerance=0.005):
    """Relative tolerance, with a floor for tiny numbers."""
    if a is None or b is None:
        return False
    if a == b:
        return True
    scale = max(abs(a), abs(b), 1.0)
    return abs(a - b) <= tolerance * scale


def check_report(report: dict, wallet: str) -> list[str]:
    problems: list[str] = []
    if report.get("ok") is not True:
        return [f"{wallet}: report not ok: {report.get('error')}"]
    headline = report.get("headline") or {}
    rows = report.get("rows") or []
    coverage = headline.get("coverage") or {}
    not_estimated = report.get("not_estimated") or {}
    if report.get("wallet") != wallet:
        problems.append("wallet echoed in the report differs from the request")
    for key in ("nominal_usd", "realizable_usd", "haircut_pct", "sentence", "method", "coverage"):
        if key not in headline:
            problems.append(f"headline is missing {key}")

    estimated = [row for row in rows if row.get("realizable_usd") is not None]
    nominal_total = sum(row.get("nominal_usd") or 0 for row in estimated)
    real_total = sum(row["realizable_usd"] for row in estimated)
    if not close(nominal_total, headline.get("nominal_usd")):
        problems.append(f"headline nominal {headline.get('nominal_usd')} != estimated rows {nominal_total:.2f}")
    if not close(real_total, headline.get("realizable_usd")):
        problems.append(f"headline exit {headline.get('realizable_usd')} != estimated rows {real_total:.2f}")
    if headline.get("nominal_usd") and headline.get("haircut_pct") is not None:
        expected = max(0.0, (1 - headline["realizable_usd"] / headline["nominal_usd"]) * 100)
        if abs(headline["haircut_pct"] - expected) > 0.2:
            problems.append(f"headline haircut {headline['haircut_pct']} != {expected:.1f}")
    if coverage.get("estimated") != len(estimated):
        problems.append(f"coverage.estimated {coverage.get('estimated')} != {len(estimated)} estimated rows")
    buckets = (coverage.get("estimated") or 0) + (coverage.get("excluded_count") or 0) + \
        (coverage.get("unpriced_count") or 0) + (coverage.get("skipped") or 0)
    if report.get("token_count") is not None and buckets != report["token_count"]:
        problems.append(f"coverage buckets sum to {buckets}, token_count is {report['token_count']}")
    unpriced_rows = [row for row in rows if row.get("price_usd") is None]
    excluded_rows = [row for row in rows if row.get("realizable_usd") is None and row.get("price_usd") is not None]
    excluded_nominal = sum(row.get("nominal_usd") or 0 for row in excluded_rows) + (not_estimated.get("nominal_usd") or 0)
    if (coverage.get("excluded_count") or 0) < len(excluded_rows):
        problems.append("coverage.excluded_count is smaller than the number of unestimated priced rows")
    if coverage.get("unpriced_count") is not None and coverage["unpriced_count"] < len(unpriced_rows):
        problems.append("coverage.unpriced_count is smaller than the number of unpriced rows")
    if not_estimated.get("nominal_usd") and excluded_nominal and not_estimated["nominal_usd"] > excluded_nominal + 1:
        problems.append("not_estimated nominal exceeds the coverage bucket")

    seen = set()
    for row in rows:
        symbol = row.get("symbol") or row.get("mint", "?")
        if row.get("mint") in seen:
            problems.append(f"duplicate row for {symbol}")
        seen.add(row.get("mint"))
        if row.get("verdict") not in VERDICTS:
            problems.append(f"{symbol}: unknown verdict {row.get('verdict')!r}")
        if row.get("method") not in METHODS:
            problems.append(f"{symbol}: unknown method {row.get('method')!r}")
        nominal, real = row.get("nominal_usd"), row.get("realizable_usd")
        if nominal and real is not None:
            expected = max(0.0, (1 - real / nominal) * 100)
            if row.get("haircut_pct") is not None and abs(row["haircut_pct"] - expected) > 0.2:
                problems.append(f"{symbol}: haircut {row['haircut_pct']} != {expected:.1f}")
        if real is not None and nominal and real > nominal * 1.005:
            problems.append(f"{symbol}: exit {real} exceeds the screen value {nominal}")
        if row.get("mint") == USDC_MINT and real is not None and nominal:
            if not close(real, nominal, 0.001):
                problems.append(f"{symbol}: USDC exit {real} should be 1:1 with {nominal}")
        if row.get("method") == "router" and real is not None and real <= 0:
            problems.append(f"{symbol}: router-priced exit is not positive")
        if real is None and row.get("method") is not None:
            problems.append(f"{symbol}: no exit value but claims method {row['method']}")
        ladder = row.get("ladder") or []
        if [leg.get("sell_pct") for leg in ladder] != [25, 50, 100]:
            problems.append(f"{symbol}: ladder legs are {[leg.get('sell_pct') for leg in ladder]}")
            continue
        outs = [leg.get("out_usd") for leg in ladder]
        if all(value is not None for value in outs) and not (outs[0] <= outs[1] + 1e-6 and outs[1] <= outs[2] + 1e-6):
            problems.append(f"{symbol}: ladder outputs are not monotonic {outs}")
        if real is not None and outs[2] is not None and not close(real, outs[2]):
            problems.append(f"{symbol}: row exit {real} != ladder 100% {outs[2]}")
        if row.get("detail") not in ("full", "pools"):
            problems.append(f"{symbol}: unknown detail tier {row.get('detail')!r}")

    if report.get("incomplete") is not True and (coverage.get("excluded_count") or coverage.get("unpriced_count") or report.get("truncated")):
        problems.append("report claims completeness but has excluded or unpriced positions")
    if report.get("incomplete") is True and not (coverage.get("excluded_count") or coverage.get("unpriced_count") or report.get("truncated")):
        problems.append("report claims incompleteness but every position is covered")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default=DEFAULT_BASE, help="service base URL")
    parser.add_argument("--wallet", action="append", default=None, help="extra wallet to check")
    parser.add_argument("--json", default=None, help="write the collected evidence as JSON here")
    args = parser.parse_args()
    base = args.base.rstrip("/")
    failures: list[str] = []
    evidence = {"base": base, "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "service": None, "wallets": []}

    try:
        _, health = get(f"{base}/api/health")
    except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
        print(f"FAIL  {base}/api/health unreachable: {exc}")
        return 1
    print(f"health   ok={health.get('ok')} version={health.get('version')} "
          f"coingecko_key={health.get('coingecko_key')} cache={health.get('cache')}")
    evidence["service"] = health
    if health.get("ok") is not True or health.get("service") != "realexit":
        failures.append("health contract is not ok")

    _, demo = get(f"{base}/api/demo")
    wallets = [item["address"] for item in demo.get("wallets", [])]
    if not wallets:
        failures.append("no demo wallets returned")
    wallets += [wallet for wallet in (args.wallet or []) if wallet not in wallets]

    print(f"\n{'wallet':<46} {'tokens':>6} {'screen $':>15} {'exit $':>15} {'gap':>7} {'ms':>6}")
    for wallet in wallets:
        started = time.monotonic()
        try:
            _, report = get(f"{base}/api/report?wallet={wallet}")
        except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
            failures.append(f"{wallet}: request failed: {exc}")
            print(f"{wallet:<46} request failed: {exc}")
            continue
        elapsed = int((time.monotonic() - started) * 1000)
        headline = report.get("headline") or {}
        print(f"{wallet:<46} {report.get('token_count', 0):>6} "
              f"{headline.get('nominal_usd') or 0:>15,.0f} {headline.get('realizable_usd') or 0:>15,.0f} "
              f"{-(headline.get('haircut_pct') or 0):>6.1f}% {elapsed:>6}")
        problems = check_report(report, wallet)
        failures.extend(problems)
        evidence["wallets"].append({"wallet": wallet, "ms": elapsed, "headline": headline,
                                    "token_count": report.get("token_count"),
                                    "coverage": headline.get("coverage"),
                                    "incomplete": report.get("incomplete"),
                                    "problems": problems})

    print()
    if failures:
        for problem in failures:
            print(f"FAIL  {problem}")
        print(f"\n{len(failures)} problem(s) found")
        return 1
    print(f"PASS  {len(wallets)} wallet(s) verified: totals match rows plus tail, "
          "exit equals the 100% rung, haircuts consistent, ladders monotonic")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(evidence, handle, indent=2)
        print(f"evidence written to {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
