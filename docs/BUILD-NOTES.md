# Build notes — what was built for this hackathon

The hackathon window began on 1 December 2026. On that day RealExit was a plan plus a
throwaway prototype script that printed a pool table to the terminal; none of the code
below existed. Everything that runs today was written inside the window.

## Before → after

| Area | 1 December prototype | Current build |
|---|---|---|
| Layout | one flat `engine.py`, one 97-line page | `realexit/` package (`config`, `http`, `cache`, `solana`, `coingecko`, `exit_model`, `report`, `demo`) |
| Prices | per-token pool calls only | one batched `tokens/multi` call per 25 mints for the whole bag, with `simple/price` fallback |
| Exit estimate | single-pass pool model with a hard capacity cap | exact constant-product split across the chosen pools (marginal price equalised, λ by bisection), no hop limit |
| Pair hygiene | none | pools that pay out in another speculative token are not counted as a dollar exit; pools far off the market price are ignored |
| Price hygiene | none | ignore pools above $1 bn TVL and any pool quoting > 25 % away from the market; refuse an estimate when the two CoinGecko price sources disagree; label a price taken from a pool instead of a market feed |
| Coverage | headline summarised the analysed rows only | two analysis tiers plus an explicit, disclosed “not estimated” bucket; the headline sentence states what was left out |
| Live quotes | one quote per token | quotes at 25 / 50 / 100 % plus a $1,000 probe, each ladder rung records whether it is a live route or a model, and a collapsed 100 % quote is carried forward as `route_limited` instead of dragging the ladder down |
| Balances | SPL + Token-2022 | same, plus native SOL as a row; 346-token wallet still answers in ~4 s |
| Verdicts | verdict only | verdict + plain-language `reasons[]` (`thin_pool`, `single_pool`, `young_pool`, `dead_market`, `non_usd_pool`, `price_disagreement`, `mint_authority`, …) |
| UI | table with mint prefixes | hero with two numbers and a coverage sentence, per-token cards, haircut bar, verdict pill, reason line, expandable pool/safety/ladder detail, wallet connect, deep link, loading/empty/error states, mobile layout |
| Tests | 5 math tests | 56 offline tests: math, exact split, pair and price hygiene, ladder floors, parsers, report assembly, coverage, route-limited and price-suspect flags, routes |
| Validation | none | `ops/calibrate_big.py`: 67 sells of a real whale wallet measured twice (pool model vs live Jupiter quote), evidence JSON with pool snapshots and quote slots, an offline `--verify`, `docs/CALIBRATION-BIG.md`, and a `/validation` page that draws the result |
| Ops | none | SQLite + memory cache, RPC rotation, retries, `/api/health` with build id, `ops/verify_live.py` (checks the report arithmetic **and** the published calibration), `ops/calibrate.py`, `ops/calibrate_big.py` |

## Tests

```
$ python3 -m unittest discover -s tests -v
Ran 56 tests in 0.15s

OK
```

No network, no API key, no wallet: every upstream is injected or recorded.

## Live checks (real data, 2026-12-06 09:37 HKT)

| Wallet | Tokens | Headline | Time |
|---|---|---|---|
| `C8kCG…TyzZ` (memecoin bag) | 32 | $2,535 → $2,424 (−4.4 %) | 2.3 s |
| `8X8ZV…xYW6` (dust drawer) | 175 | $492 → $484 (−1.6 %), 65 tokens with no price, 80 positions disclosed as not estimated | 4.0 s |
| `9DrvZ…DWpmo` (fund-sized) | 346 | $378.7 M → $92.3 M (−75.6 %) | 5.5 s |

Full report JSON: `GET /api/report?wallet=…` on https://sol.amerb.com, or
`python3 ops/verify_live.py --json evidence.json`. Each report carries the service
`build` id so an evidence file can be reconciled with the code that produced it.

A pathological address that owns 4,869 token accounts (the system program's renounced
token accounts) answers in ~5 s because pricing is capped at 400 balances and the batch
lookups run four at a time; before that cap it took 113 s.

## Known limits / next

- Token-2022 transfer-fee extensions are not decoded yet; a transfer-fee token reads
  slightly better than reality.
- A position larger than its pools is reported as “the pools run out”, not as a
  multi-day exit schedule.
- Only the largest 48 positions are checked at pool level per request; the rest are
  disclosed rather than guessed. A background job that warms a whole wallet is next.
- The pool model is conservative at size relative to Jupiter (see calibration), which is
  why a router quote wins whenever one exists.
