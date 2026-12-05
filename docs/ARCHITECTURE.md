# Architecture

## 1. Request path

```text
Browser ── GET /                      ──> static/index.html (single page, no framework, no CDN)
        └─ GET /api/report?wallet=…   ──> Flask -> build_report()
                                            ├── solana.token_balances()   SPL + Token-2022
                                            ├── solana.sol_balance()      native SOL
                                            ├── coingecko.tokens_multi()  batched prices (25 mints / call)
                                            ├── coingecko.pools()         per analysed token, with pair ids
                                            ├── coingecko.token_info()    per analysed token
                                            ├── coingecko.top_holders()   optional
                                            └── Jupiter quote             25 / 50 / 100 % per top holding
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
| Live quotes | Jupiter `quote` at 25/50/100 % | 30 s | fall back to the pool model for all three rungs |

The cache is two layers: an in-process dictionary plus SQLite (`data/cache.db`), which
survives a restart and keeps a shared cache warm across gunicorn workers. Keys are
SHA-256 hashes of a structured tuple; values are JSON.

### Request budget

- One `tokens/multi` call per 25 mints (eight calls for a 346-token wallet).
- Two calls (`pools`, `info`) plus one optional (`top_holders`) per *analysed* token,
  capped at `ANALYZE_MAX` (default 12) — the largest holdings.
- Up to three quotes (25/50/100 %) for at most `JUPITER_MAX_TOKENS` (default 6) holdings.
- Worst case on a cold cache is well inside the 500 requests/minute Analyst allowance;
  a warm cache serves the same wallet without touching upstream at all for a minute.

### Wallet coverage

The headline must describe the whole wallet, so the report has three tiers:

1. **Analysed rows** — top `ANALYZE_MAX` by value, with pools, pair checks, safety data
   and live quotes.
2. **Aggregate tail** — every remaining priced position, modelled against the token's
   *total* reserve from `tokens/multi` as one synthetic pool. Coarser (no per-pair check)
   and labelled as such; it exists so a third of the wallet cannot silently disappear
   from the headline.
3. **Excluded** — positions with no price, no dollar-paying pool, or two disagreeing
   CoinGecko price sources. They are counted in `headline.coverage.excluded_*` and
   excluded from *both* sides of the comparison. Missing evidence is never displayed as
   a 100 % loss.

### Pathological wallets

One address can own thousands of token accounts (the system program's renounced
accounts are a real example: 4,869 accounts). Two guards keep the endpoint responsive:
`MAX_PRICE_TOKENS` (400) caps how many balances are priced, and the batch lookups run
four at a time. The same wallet that took 113 s before the cap answers in ~5 s, and the
report says how many positions were skipped instead of silently dropping them.

## 4. Estimate model

For each analysed holding:

1. Keep up to three usable pools (deepest first) that pay out in a stablecoin or SOL.
2. Token-side reserve ≈ `reserve_in_usd / 2 / price`.
3. Sell in hops: each hop takes ≤ 30 % of the pool's *current* token-side reserve,
   applies the 30 bps fee, trades on `out = Q·x / (R+x)`, then updates the pool's
   reserves (`R += x`, `Q -= out`).
4. Repeat (≤ 40 hops) until the position is sold or the pool has no quote currency
   left; leftovers are reported as unsold.
5. Prefer Jupiter quotes for all three ladder rungs when they exist; otherwise the pool
   model prices all three, so a rung can never show a bigger return than a larger rung.

The hop loop is what makes a very large position honest: the model does not stop at an
arbitrary size, it keeps trading down the curve until the market runs out of dollars.

### Refusals

| Situation | Behaviour |
|---|---|
| Pool pays out in another speculative token | Not counted as a dollar exit; reason `non_usd_pool` when it dominates |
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
