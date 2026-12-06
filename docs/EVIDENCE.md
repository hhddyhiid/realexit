# Evidence — the deployed build and its numbers

Every report carries the build id of the service that produced it (`build`), and
`ops/verify_live.py` records the service `/api/health` response next to the wallet
results, so an evidence file can be reconciled with the code that served it.

Run captured by `python3 ops/verify_live.py --json docs/evidence/verify-live-2026-12-06.json`
at **2026-12-06T02:12:00Z** (= 10:12 HKT).

**Service:** `realexit` version `0.6.0`, build `0.6.0-2026-12-06-calibration`,
CoinGecko key configured: `True`.

| Wallet | Token accounts | Screen value | Exit today | Estimated rows | Disclosed, not estimated | No price | Response |
|---|---:|---:|---:|---:|---:|---:|---:|
| `C8kCGN…TyzZ` | 32 | $2,510 | $2,420 | 23 | 9 | 0 | 2,715 ms (1.1 s warm) |
| `8X8ZVr…xYW6` | 175 | $500 | $493 | 30 | 80 | 65 | 4,772 ms (0.9 s warm) |
| `9DrvZv…Wpmo` | 346 | $378,907,201 | $89,838,034 | 36 | 67 | 243 | 6,364 ms cold (1.3 s warm) |

For the fund wallet the accounting is exact and checkable: $139,921,283 of screen value is in the sale,
$50,083,249 of it is price impact, $89,838,034 is the cash, and $238,985,918 of screen value belongs to
tokens no quote would buy at any size tested (it stays in the wallet).

The verifier also re-runs the arithmetic and asserts that

- the headline equals the sum of the estimated rows (matched coverage);
- each row's exit equals the 100 % rung of its own ladder;
- every ladder is monotonic and every haircut equals `1 − exit / nominal`;
- no exit exceeds the screen value of the same row;
- a row flagged `route_limited` is valued exactly at the rung it names, and that
  rung is a live router quote for a smaller sale;
- a row flagged `price_suspect` has a `$1,000` probe whose implied price differs
  from the screen price by more than 20 %;
- a USDC row exits 1:1;
- `estimated + excluded + unpriced + skipped == token_count` for each wallet;
- sold nominal + unsold nominal == the covered nominal, and sold nominal − price impact == the proceeds;
- no row claims a method without a value, or a value without a method;
- the published calibration run (`/api/validation`) matches its own rows —
  every model value recomputes from the recorded pool snapshot, every quote has
  a slot and a UTC timestamp, and the summary recomputes from the rows;
- the five largest positions of each wallet are **re-quoted against Jupiter
  outside the app**, for the exact sale the report priced, and the deltas are
  recorded in the evidence file (`requote`). Whale-size routes move between
  calls, so the product quotes the winning size a second time and publishes the
  lower of the two. In this run: USDG 0.0 %, dfdvSOL 0.0 %, JitoSOL 0.0 %,
  dSOL −0.0 %, and **PYUSD −34.7 %** — PYUSD had no route when the report was
  built, so its row fell back to the pool model and under-reported, which is the
  conservative direction and is visible in the file rather than hidden.

It exits non-zero on any inconsistency, so the same command can be run against any
deployment (`--base`) as an acceptance check.

The full report JSON for any wallet is `GET /api/report?wallet=…` on the live service;
`ops/verify_live.py --wallet <address>` adds it to a run. Market values move between
runs — including between two runs minutes apart, when Jupiter's routing changes —
so the README table and these numbers can differ by a few percent. The method used
per row and the quote timestamps are what stay comparable.

## The calibration run

`docs/evidence/calibration-latest.json`, measured 2026-12-06T01:44:07Z by
`ops/calibrate_big.py` against the same wallet, is the second half of the evidence:

- 67 sizes, 67 successful Jupiter quotes, 22 sizes where the pool model declined to
  publish, 8 non-monotonic quote pairs;
- over the 40 rows whose price came from a market feed: median model error **0.6 %**
  under $10 k (worst 5.0 %), 7.1 % between $10 k and $1 M, 68.5 % above $1 M (where
  the router reaches liquidity CoinGecko does not list);
- `python3 ops/calibrate_big.py --verify docs/evidence/calibration-latest.json`
  re-derives every published number with no key and no network.
