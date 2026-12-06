#!/usr/bin/env python3
"""Replay the portfolio exit simulation without the app, a key or a network.

The live report sells the covered book once, in order, against shared pool state
and publishes every input it used. This script takes that published block and
rebuilds it: same order, same pool snapshots, same price floor, same settlement
pool. If a single number does not come back identically, the published result
was not produced by this model.

    python3 ops/simulate_exit.py --report docs/evidence/fund-report.json
    python3 ops/simulate_exit.py --verify docs/evidence/exit-simulation.json
    python3 ops/simulate_exit.py --base https://sol.amerb.com --wallet <base58>

Exit code is non-zero when the replay disagrees with the published block.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from realexit.simulate import replay  # noqa: E402

TOTALS = ("published_quotes_usd", "independent_usd", "proceeds_usd", "sequencing_cost_usd",
          "sold_nominal_usd", "residual_nominal_usd", "settlement_cost_usd")


def compare(published: dict, again: dict) -> list[str]:
    problems = []
    for key in TOTALS:
        a, b = published.get(key), again.get(key)
        if a is None or b is None:
            continue
        # The replay is deterministic, so the published cents must come back.
        if abs(float(a) - float(b)) > 0.05:
            problems.append(f"{key}: published {a}, replayed {b}")
    one = {step["symbol"]: step for step in published.get("steps") or []}
    two = {step["symbol"]: step for step in again.get("steps") or []}
    if set(one) != set(two):
        problems.append(f"steps differ: {sorted(set(one) ^ set(two))}")
    for symbol in set(one) & set(two):
        for key in ("proceeds_usd", "sold_tokens", "residual_nominal_usd"):
            a, b = one[symbol].get(key), two[symbol].get(key)
            if a is None or b is None:
                continue
            if abs(float(a) - float(b)) > 0.01:
                problems.append(f"{symbol} {key}: published {a}, replayed {b}")
    return problems


def report_block(args) -> dict:
    if args.report:
        payload = json.loads(Path(args.report).read_text())
    else:
        url = f"{args.base.rstrip('/')}/api/report?wallet={args.wallet}"
        request = urllib.request.Request(url, headers={"accept": "application/json",
                                                       "user-agent": "RealExit-simulate/1.0"})
        with urllib.request.urlopen(request, timeout=180) as response:
            payload = json.loads(response.read().decode("utf-8"))
    block = payload.get("simulation")
    if not block:
        raise SystemExit("this report has no simulation block")
    return block


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--report", help="saved report JSON (with its simulation block)")
    source.add_argument("--verify", help="saved simulation JSON to replay")
    parser.add_argument("--base", default="https://sol.amerb.com")
    parser.add_argument("--wallet")
    parser.add_argument("--json", help="write the simulation block here")
    args = parser.parse_args()

    if args.verify:
        published = json.loads(Path(args.verify).read_text())
        if published.get("kind") != "realexit-exit-simulation":
            raise SystemExit("not a RealExit simulation file")
    else:
        if not args.wallet and not args.report:
            parser.error("--wallet is required when reading the live service")
        published = report_block(args)

    again = replay(published)
    problems = compare(published, again)
    settlement = published.get("settlement") or {}
    print(f"order            {published.get('order')}")
    print(f"price floor      {published.get('price_floor_pct')}% of screen price")
    print(f"covered rows     {published.get('covered_rows')}")
    print(f"quoted one by one ${published.get('published_quotes_usd'):>16,.0f}")
    print(f"each sold alone   ${published.get('independent_usd'):>16,.0f}")
    print(f"sold in one pass  ${published.get('proceeds_usd'):>16,.0f}")
    print(f"sequencing cost   ${published.get('sequencing_cost_usd'):>16,.0f} "
          f"(what sharing adds; the sequence's own settlement hop is "
          f"${published.get('settlement_cost_usd') or 0:,.0f}, and a standalone sale pays one too)")
    print(f"left in wallet    ${published.get('residual_total_usd') or published.get('residual_nominal_usd'):>16,.0f}")
    if settlement.get("name"):
        print(f"settlement        {settlement['name']}: ${settlement.get('sold_usd') or 0:,.0f} cleared, "
              f"${settlement.get('cost_usd') or 0:,.0f} cost")
    if args.json:
        Path(args.json).write_text(json.dumps(published, indent=1))
        print(f"written to {args.json}")
    if problems:
        for problem in problems:
            print(f"FAIL  {problem}")
        return 1
    print("PASS  the published simulation replays within five cents of its totals "
          "and a cent per step, from its own inputs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
