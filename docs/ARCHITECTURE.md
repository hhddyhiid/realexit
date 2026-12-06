# Architecture

## 1. Request path

```text
Browser ── GET /                      ──> static/index.html (single page, no framework, no CDN)
        ├─ GET /validation            ──> static/validation.html (the calibration, drawn in-page)
        ├─ GET /api/validation        ──> docs/evidence/calibration-latest.json
        └─ GET /api/report?wallet=…   ──> Flask -> build_report()
                                            ├── solana.token_balances()   SPL + Token-2022
                                            ├── solana.sol_balance()      native SOL
                                            ├── coingecko.tokens_multi()  batched prices (25 mints / call)
                                            ├── coingecko.pools()         per analysed token, with pair ids
                                            ├── coingecko.token_info()    per analysed token
                                            ├── coingecko.top_holders()   optional
                                            └── Jupiter quote             25 / 50 / 100 % + $1k probe per top holding
```

One process serves the page and the JSON. In production it runs under gunicorn behind a
reverse proxy with TLS; locally `python3 server.py` is enough.

## 2. Why Flask, not Next.js

- One service, zero build step, starts in well under a second, no `node_modules`.
- A reviewer can reproduce the whole product with `pip install -r requirements.txt && python3 server.py`.
- The UI is plain HTML/CSS/JS with no external requests except token logos, so the page
  renders even when every third-party script host is unreachable.
- Tests use the standard library `unittest`, so CI needs no extra tooling.

## 3. Data layer

| Data | Source | TTL | On failure |
|---|---|---|---|
| Balances | RPC `getTokenAccountsByOwner` (spl-token, token-2022) + `getBalance` | 30 s per wallet | rotate to the next RPC endpoint; after all endpoints fail, return a clean `upstream_busy` |
| Prices / identities | CoinGecko `tokens/multi` | 60 s | per-token `null`; a pool price may fill the gap |
| Pools + pair ids | CoinGecko `/pools` | 10 min | GeckoTerminal public endpoint; if that fails, the token is `no-market` |
| Safety | CoinGecko `/info` | 1 h | row shows `unknown` fields |
| Holders | CoinGecko `/top_holders` | 1 h | `null` (404 is normal) |
| Live quotes | Jupiter `quote` at 25/50/100 % plus a $1,000 probe | 30 s | fall back to the pool model for all three rungs; the probe simply does not run |
| Calibration | `docs/evidence/calibration-latest.json`, produced by `ops/calibrate_big.py` | build artifact | `/api/validation` returns `404 no_calibration`, the page says nothing is published |

The cache is two layers: an in-process dictionary plus SQLite (`data/cache.db`), which
survives a restart and keeps a shared cache warm across gunicorn workers. Keys are
SHA-256 hashes of a structured tuple; values are JSON.

### Request budget

- One `tokens/multi` call per 25 mints (eight calls for a 346-token wallet).
- Two calls (`pools`, `info`) plus one optional (`top_holders`) per deep-tier token
  (default 12) and one (`pools`) per pool-tier token (default 36).
- Four quotes (25/50/100 % + a $1,000 probe) for at most `JUPITER_MAX_TOKENS` (default 6) holdings.
- Worst case on a cold cache is well inside the 500 requests/minute Analyst allowance;
  a warm cache serves the same wallet without touching upstream at all for a minute.

### Wallet coverage

The headline must describe what it actually covers, so the report has three tiers:

1. **Deep tier** — the largest `ANALYZE_MAX` (12) holdings: pools, pair checks, safety
   data and live quotes at 25/50/100 %.
2. **Pool tier** — the next `POOLS_CHECK_MAX` (36): a pair-aware pool estimate with
   ladder, no safety fields and no quotes.
3. **Not estimated** — everything beyond those tiers and every position with no price,
   no dollar-paying pool, or two disagreeing CoinGecko price sources. These are counted
   in `headline.coverage` (`excluded_count`, `excluded_nominal_usd`, `unpriced_count`)
   and named in the headline sentence. They are excluded from *both* sides of the
   comparison: missing evidence is never displayed as a 100 % loss, and a guessed tail
   never inflates the exit total.

### Pathological wallets

One address can own thousands of token accounts (the system program's renounced
accounts are a real example: 4,869 accounts). Two guards keep the endpoint responsive:
`MAX_PRICE_TOKENS` (400) caps how many balances are priced, and the batch lookups run
four at a time. The same wallet that took 113 s before the cap answers in ~5 s, and the
report says how many positions were skipped instead of silently dropping them.

## 4. Estimate model

For each analysed holding:

1. Keep up to three usable pools (deepest first) that pay out in a stablecoin or SOL and
   quote a price within 25 % of the token's market price. The tighter band came out of the
   large-position calibration: dSOL's deepest pools are frozen at a 2025 SOL price (2.5×
   today), and a 50 % band let a dust pool price a $116 m position.
2. Token-side reserve ≈ `reserve_in_usd / 2 / price`.
3. Solve the sale exactly on the constant-product curves. For a pool with reserves
   (R tokens, Q dollars) the marginal price after paying x tokens is
   `Q·R·f / (R + f·x)²`; setting every pool to the same marginal λ gives
   `x_i = (√(Q_i·R_i·f/λ) − R_i) / f`, and λ is found by bisection so that Σx_i equals
   the position. No hop limit, no capacity cap: a very large order keeps pushing λ down
   until the pools approach their total quote reserve.
4. Prefer Jupiter quotes per ladder rung where they exist; otherwise use the pool model
   for that rung. A rung is floored by the best quote seen so far: at whale sizes Jupiter
   can quote a 100 % sale below a 25 % sale, and the honest value is the best quote
   observed (marked `route_limited`, with `best_size_pct` naming the rung it came from)
   rather than the collapsed one, which understated dSOL by 50×.

### Refusals

| Situation | Behaviour |
|---|---|
| Pool pays out in another speculative token | Not counted as a dollar exit; reason `non_usd_pool` when it dominates |
| Pool price > 25 % away from the market price | Pool ignored (stale or fake depth); if the deeper pools were skipped this way, `stale_pools` says so |
| No market price for the token | Price comes from the deepest pool, and the row says `price_source: pool` |
| A $1,000 live sale implies a price > 20 % away from the screen price | Row flagged `price_suspect`; the screen value itself is called out |
| Batch price vs pool price differ by > 50 % | Row is `unknown` (`price_disagreement`), excluded from both totals |
| Pool model returns zero for a priced holding | Row is `unknown`, not `$0` |
| No price anywhere | `unpriced`, excluded from both totals |

## 5. Concurrency

`build_report` fans out per-token work with `ThreadPoolExecutor` (12 workers for
analysis, 8 for quotes, 4 for large price batches). Each future is independently
wrapped: one upstream failure costs one row, never the report. Rows are assembled after
all futures resolve, so the table order is deterministic.

## 6. Error contract

| Condition | HTTP | `error.code` |
|---|---|---|
| Address is not valid base58 / not 32 bytes | 400 | `bad_wallet` |
| Wallet does not exist on chain | 404 | `wallet_not_found` |
| RPC rate-limited | 429 | `rate_limited` |
| Any upstream is down or times out | 503 | `upstream_busy` |
| Unexpected exception | 500 | `internal` |

The UI maps each of these to a human sentence and a retry button, never a stack trace.

## 7. Security and privacy

- Read-only: public addresses only, no signature, no key material, no transaction.
- Wallet connect only reads the injected provider's public key.
- The CoinGecko key lives in `.env` (git-ignored) and is sent only to the CoinGecko host.
- `.env.example` documents every variable with an empty value; the repository contains
  no key, no token and no host credentials.
- Logs contain the first six characters of the wallet address and timing counters, not
  the full address.

## 8. Testing seams

Every external dependency is injected through `Dependencies` (`solana`, `coingecko`,
`http`, `cache`), so the whole report pipeline is exercised offline with fakes and
recorded fixtures. `server.build_report` is patched in the route tests, so route
behaviour is tested without a network call.

## 9. Deployment shape

The public instance is a single gunicorn service on a VPS behind nginx and Cloudflare,
with the SQLite cache on local disk. Nothing in the application depends on that
particular host: any machine that can reach the Solana RPC, CoinGecko and Jupiter
endpoints can run it.
