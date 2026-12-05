# Build notes — what was built for this hackathon

The hackathon window began on 1 December 2026. On that day RealExit was a plan plus a
throwaway prototype script that printed a pool table to the terminal; none of the code
below existed. Everything that runs today was written inside the window.

## Before → after

| Area | 1 December prototype | Current build |
|---|---|---|
| Layout | one flat `engine.py`, one 97-line page | `realexit/` package (`config`, `http`, `cache`, `solana`, `coingecko`, `exit_model`, `report`, `demo`) |
| Prices | per-token pool calls only | one batched `tokens/multi` call per 25 mints for the whole bag, with `simple/price` fallback |
| Exit estimate | single-pass pool model with a hard capacity cap | hop-by-hop constant-product simulation that updates reserves each hop and keeps trading until the pools run out |
| Pair hygiene | none | pools that pay out in another speculative token are not counted as a dollar exit |
| Price hygiene | none | ignore pools above $1 bn TVL; refuse an estimate when the two CoinGecko price sources disagree by > 50 % |
| Coverage | headline summarised the analysed rows only | headline = analysed rows + aggregate estimate for every remaining priced position + explicit excluded bucket |
| Live quotes | one quote per token | quotes at 25 / 50 / 100 % so the ladder is three executable prices |
| Balances | SPL + Token-2022 | same, plus native SOL as a row; 346-token wallet still answers in ~4 s |
| Verdicts | verdict only | verdict + plain-language `reasons[]` (`thin_pool`, `single_pool`, `young_pool`, `dead_market`, `non_usd_pool`, `price_disagreement`, `unsold_leftover`, `mint_authority`, …) |
| UI | table with mint prefixes | hero with two numbers, per-token cards, haircut bar, verdict pill, reason line, expandable pool/safety/ladder detail, tail row, aggregate-coverage notice, wallet connect, deep link, loading/empty/error states, mobile layout |
| Tests | 5 math tests | 45 offline tests: math, hops, pair rules, ladder, parsers, report assembly, coverage, routes |
| Ops | none | SQLite + memory cache, RPC rotation, retries, `/api/health`, `ops/verify_live.py`, `ops/calibrate.py`, CI workflow |

## Tests

```
$ python3 -m unittest discover -s tests -v
Ran 45 tests in 0.13s

OK
```

No network, no API key, no wallet: every upstream is injected or recorded.

## Live checks (real data, 2026-12-05 23:40 UTC+8)

| Wallet | Tokens | Headline | Time |
|---|---|---|---|
| `C8kCG…TyzZ` (memecoin bag) | 31 | $2,586 → $2,355 (−9.0 %) | 1.3 s |
| `8X8ZV…xYW6` (dust drawer) | 173 | $732 → $716 (−2.2 %), 66 tokens with no price | 2.6 s |
| `9DrvZ…DWpmo` (fund-sized) | 346 | $407.7 M → $62.5 M (−84.7 %) | 3.4 s |

Full report JSON: `GET /api/report?wallet=…` on https://sol.amerb.com, or
`python3 ops/verify_live.py --json evidence.json`.

A pathological address that owns 4,869 token accounts (the system program's renounced
token accounts) answers in ~5 s because pricing is capped at 400 balances and the batch
lookups run four at a time; before that cap it took 113 s.

## Known limits / next

- Token-2022 transfer-fee extensions are not decoded yet; a transfer-fee token reads
  slightly better than reality.
- A position larger than its pools is reported as “the pools run out”, not as a
  multi-day exit schedule.
- When Jupiter refuses a very large amount, the row says `pool-model` and the ladder is
  a model estimate; liquidity-aware sizing is the next step.
- The aggregate tail uses a token's total reserve without per-pair checks, and is
  labelled as coarser for that reason.
