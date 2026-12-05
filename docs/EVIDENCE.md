# Evidence — the deployed build and its numbers

Every report carries the build id of the service that produced it (`build`), and
`ops/verify_live.py` records the service `/api/health` response next to the wallet
results, so an evidence file can be reconciled with the code that served it.

Run captured by `python3 ops/verify_live.py --json docs/evidence/verify-live-2026-12-06.json`
at 2026-12-05T16:05:59Z.

**Service:** `realexit` version `0.4.0`, build `0.4.0-2026-12-06`,
CoinGecko key configured: `True`.

| Wallet | Token accounts | Screen value | Exit today | Estimated rows | Disclosed, not estimated | No price | Response |
|---|---:|---:|---:|---:|---:|---:|---:|
| `C8kCGN…TyzZ` | 31 | $2,486 | $2,292 | 27 | 4 | 0 | 680 ms |
| `8X8ZVr…xYW6` | 174 | $552 | $529 | 38 | 70 | 66 | 660 ms |
| `9DrvZv…Wpmo` | 346 | $406,537,008 | $65,095,710 | 45 | 58 | 243 | 745 ms |

The verifier also re-runs the arithmetic and asserts that

- the headline equals the sum of the estimated rows (matched coverage);
- each row's exit equals the 100 % rung of its own ladder;
- every ladder is monotonic and every haircut equals `1 − exit / nominal`;
- no exit exceeds the screen value of the same row;
- a USDC row exits 1:1;
- `estimated + excluded + unpriced + skipped == token_count` for each wallet;
- no row claims a method without a value, or a value without a method.

It exits non-zero on any inconsistency, so the same command can be run against any
deployment (`--base`) as an acceptance check.

The full report JSON for any wallet is `GET /api/report?wallet=…` on the live service;
`ops/verify_live.py --wallet <address>` adds it to a run. Market values move between
runs, so the README table and these numbers can differ by a few percent.
