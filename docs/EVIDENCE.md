# Evidence — the deployed build and its numbers

Every report carries the build id of the service that produced it (`build`), and
`ops/verify_live.py` records the service `/api/health` response next to the wallet
results, so an evidence file can be reconciled with the code that served it.

Run captured by `python3 ops/verify_live.py --json docs/evidence/verify-live-2026-12-06.json`
at **2026-12-06T03:53:56Z** (= 11:53 HKT).

**Service:** `realexit` version `0.7.0`, build `0.7.0-2026-12-06-sequence`,
CoinGecko key configured: `True`.

| Wallet | Token accounts | Screen value | Exit today (quotes) | Sold in one pass | Estimated rows | Disclosed, not estimated | No price | Response |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `C8kCGN…TyzZ` | 32 | $2,632 | $2,515 | $2,515 | 24 | 8 | 0 | 3,153 ms (0.9 s warm) |
| `8X8ZVr…xYW6` | 175 | $486 | $475 | $474 | 30 | 80 | 65 | 5,495 ms (0.9 s warm) |
| `9DrvZv…Wpmo` | 346 | $401,510,602 | $98,938,248 | **$93,035,711** | 37 | 65 | 244 | 6,573 ms cold (1.3 s warm) |

For the fund wallet the accounting is exact and checkable: $164,776,761 of screen value is in
the sale, $65,838,513 of it is price impact, $98,938,248 is the cash, and $236,733,841 is screen
value that no quote we could get would pay for at any size tried (it stays in the wallet). Under
the one-pass simulation the same book returns $93,035,711.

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
- the portfolio simulation covers exactly the estimated rows, sells largest
  first, balances per step (sold + left = nominal), its totals equal the sums of
  its steps, the headline's one-pass figure equals the simulation, and the whole
  block **replays to the same numbers from its own published inputs**;
- the five largest positions of each wallet are **re-quoted against Jupiter
  outside the app**, for the exact sale the report priced, and the deltas are
  recorded in the evidence file (`requote`). In this run dSOL −0.0 %,
  dfdvSOL +0.0 %, JupSOL +0.0 %, JitoSOL +0.0 %, and USDG, whose published row is $7.13 M and whose
  fresh quote is $14.31 M — 2.0x, because the row had no live route when the report
  was built and used the pool model. The fresh quote is higher, so the report is
  conservative, and the method is printed on the row. A seven-figure row with no fresh quote at all is a failure.

It exits non-zero on any inconsistency, so the same command can be run against any
deployment (`--base`) as an acceptance check.

## The portfolio exit simulation

`docs/evidence/exit-simulation-latest.json`, captured from the same live service at
**2026-12-06T03:54:12Z**, from the same fetch as the headline above, sells the fund
wallet's 37 estimated positions once, largest first, against shared pool state:

| | Amount |
|---|---:|
| Quoted one position at a time | $98,938,248 |
| Each position sold alone, same floor and same settlement hop | $94,080,746 |
| **Sold in one pass, in order** | **$93,035,711** |
| Sequencing cost (what sharing adds) | $1,045,034 |
| The sequence's own SOL/USDC hop (a standalone sale pays one too) | $1,324,950 |
| Screen value left in the wallet | $280,337,546 |

Rules, all printed in the file: largest screen value first; a 50 % price floor per
position; one pool object shared by every position that lists it; SOL payouts pushed
through the deepest SOL/USDC pool CoinGecko lists ($13,798,789 deep that minute); a
live quote is sold as published, not re-modelled, but still draws down its pool.

The published block carries, for every step, the sale and the pool snapshot it used.
`python3 ops/simulate_exit.py --verify docs/evidence/exit-simulation-latest.json`
reproduces it to within five cents of the published totals (rounding) and to a cent per step, with no key, no network and no app. The published file also
carries the `caveat`: router liquidity outside CoinGecko's pool list is not visible, so
a quoted sale is not proven to coexist with the next one.

## The calibration run

`docs/evidence/calibration-latest.json`, measured 2026-12-06T01:44:07Z by
`ops/calibrate_big.py` against the same wallet, is the other half of the evidence:

- 67 sizes, 67 successful Jupiter quotes, 22 sizes where the pool model declined to
  publish, 8 non-monotonic quote pairs;
- over the 40 rows whose price came from a market feed: median model error **0.6 %**
  under $10 k (worst 5.0 %), 7.1 % between $10 k and $1 M, 68.5 % above $1 M (where
  the router reaches liquidity CoinGecko does not list);
- `python3 ops/calibrate_big.py --verify docs/evidence/calibration-latest.json`
  re-derives every published number with no key and no network.

The full report JSON for any wallet is `GET /api/report?wallet=…` on the live service;
`ops/verify_live.py --wallet <address>` adds it to a run. Market values move between
runs — including between two runs minutes apart, when Jupiter's routing changes — so
the README table and these numbers can differ by a few percent. The method used per
row and the quote timestamps are what stay comparable.
