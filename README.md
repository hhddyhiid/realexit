# RealExit

**Your wallet says one number. Today it is worth another.**

RealExit reads a public Solana wallet and estimates what its holdings would actually return if sold right now, then explains the gap token by token: pool depth, 24-hour volume, pool age, what each pool pays out in, mint/freeze authority, holder concentration, and a 25 % / 50 % / 100 % sell ladder for every position.

Live demo → **https://sol.amerb.com**

[![Landing page](docs/screenshots/laptop-empty.png)](https://sol.amerb.com)

RealExit is read-only. It never asks for a signature, never moves funds, and never sends a transaction. Every number is an estimate, not a fill and not financial advice.

---

## The problem it solves

A portfolio screen multiplies your balance by the last traded price. That price is what *one small trade* cleared at. It is not what **your** position is worth: a $300 k position in a token with a $12 k pool cannot leave at the quoted price, thousands of airdropped long-tail tokens have no buyer at all, and a pool that pays you in another speculative token is not a dollar exit.

RealExit answers one question in a few seconds: **if this wallet tried to exit today, how much money would actually come out, and why is the rest stuck on the screen?**

Three real wallets, measured live on 2026-12-05 23:40 UTC+8 (numbers move with the market):

| Demo wallet | Holdings | Screen value | Realistic exit today | Gap | Response |
|---|---|---|---|---|---|
| A memecoin bag `C8kCG…TyzZ` | 31 tokens | $2,586 | $2,355 | **−9.0 %** | 1.3 s |
| The dust drawer `8X8ZV…xYW6` | 173 tokens | $732 | $716 | −2.2 % (66 tokens have no price at all) | 2.6 s |
| A fund-sized wallet `9DrvZ…DWpmo` | 346 tokens | **$407,724,956** | **$62,514,907** | **−84.7 %** | 3.4 s |

The third row is the product in one line: the wallet screen shows $407 M, and $345 M of it cannot leave today — one dSOL position alone accounts for $117 M of the haircut. Every number in that table can be reproduced with `ops/verify_live.py`; nothing is hardcoded.

## What a report contains

- **Two headline numbers** — screen value vs realistic exit, with a plain sentence: *“Your wallet shows $407,724,956. Today you could get about $62,514,907. $345,210,049 of it is paper.”*
- **A row per holding** — haircut bar, verdict (`liquid` / `thin` / `trapped` / `no market` / `unknown`), one-line reason in plain language, and the method actually used (`router` = live Jupiter quote, `pool-model` = depth model).
- **Expandable detail per token** — deepest pool name, TVL, 24 h volume, pool age, mint and freeze authority, top-10 holder share, holder count, and the sell ladder with the modeled output for 25 %, 50 % and 100 % of the position.
- **A wallet-wide total** — the largest 12 holdings are analysed at pool level; the remaining priced positions are modelled at aggregate pool depth and named as such, so the headline describes the whole wallet rather than a convenient subset.
- **Honest gaps** — a token with no usable price, no dollar-paying pool, or two CoinGecko price sources that disagree by more than half is reported as *unknown* and excluded from both sides of the comparison, never counted as zero.
- **A linkable report** — the address lives in the URL (`?wallet=…`), and if a Solana wallet extension is installed the page offers **Connect wallet** instead of making you copy an address.
- **Mobile layout** — the same report at 375 px with no horizontal scrolling.

| Desktop report | Token detail | Mobile |
|---|---|---|
| ![Report](docs/screenshots/desktop-report.png) | ![Expanded token](docs/screenshots/desktop-expanded.png) | ![Mobile](docs/screenshots/mobile-report.png) |

## How the CoinGecko API is used

CoinGecko is the data backbone: it supplies the prices, the pools, the pair identities, the safety fields and the token names that the whole estimate is built on. The endpoint mix is chosen for the 500 calls/min Analyst allowance — one batched call prices an entire bag.

| Endpoint | Used for | Cache |
|---|---|---|
| `GET /onchain/networks/solana/tokens/multi/{mints}` | Batched price, supply, reserve, 24 h volume, symbol, name, logo, CoinGecko coin id for up to 25 mints per call — this is how a 346-token wallet is priced in a handful of requests, including the smaller positions the UI reports at aggregate depth | 60 s |
| `GET /onchain/networks/solana/tokens/{mint}/pools` | Pool depth (`reserve_in_usd`), 24 h volume, pool age, the token's own pool price, and — from the pool's `base_token` / `quote_token` relationships — **what the pool pays out in**, for up to three usable pools per analysed token | 10 min |
| `GET /onchain/networks/solana/tokens/{mint}/info` | Mint authority, freeze authority, top-10 holder concentration, holder count, honeypot flag, logo | 1 h |
| `GET /onchain/networks/solana/tokens/{mint}/top_holders` | Optional concentration cross-check; a 404 degrades to `null` instead of failing the report | 1 h |
| `GET /simple/price` | Fallback price by CoinGecko coin id when the batched USD price is missing | 60 s |
| GeckoTerminal public `/networks/solana/tokens/{mint}/pools` | Keyless fallback when no API key is configured, including base/quote price orientation | 10 min |

Four data-hygiene rules in `realexit/exit_model.py` came directly from using the data, not from theory:

1. Pools above a $1 bn TVL ceiling are ignored — a fake-priced counterparty token produced an “$8 bn MONERO/USDC pool”.
2. A pool quoted in another speculative token is **not** counted as a dollar exit (see “the three questions the model refuses to answer” below).
3. Pools with zero 24 h volume are only preferred when no tradeable pool is a serious fraction of the deepest one (dSOL lists its deep pool with zero volume while a $830 side pool carries all the trades).
4. When the batch price and the pool price disagree by more than half, the token is reported as unknown instead of turning the disagreement into a fake gain or a fake loss.

CoinGecko attribution appears in the page footer and in the copied summary, as the API terms require.

## How Solana is used

The report is built from chain state, not from a cached portfolio API:

- **Solana JSON-RPC** `getTokenAccountsByOwner` for both the SPL Token program and **Token-2022**, so new-program tokens are included; `getBalance` adds native SOL as its own row. Endpoints rotate on failure (`SOLANA_RPCS`), and a rate-limited RPC returns a clean 429/503 to the UI instead of a stack trace.
- **Jupiter** (`lite-api.jup.ag/swap/v1/quote`) gives a live, route-aware sell quote for the largest holdings — at all three ladder sizes, so the ladder is three executable prices rather than one number and a curve. When a quote exists it *is* the row's number; when it does not, the pool model takes over and the row says so. Router failures never fail the report.
- **Real SPL decimals** are read from the chain — a decimals guess makes every later amount wrong (one test token is 9 decimals, not 6).
- **Wallet connect** uses the injected provider (`window.phantom.solana`, `window.solana`, Solflare, Backpack) only to read the public key. No signature, no transaction, and the page works identically with a pasted address.

## Architecture

```text
Browser (single page, no framework, no CDN)
   │  GET /                     static/index.html
   │  GET /api/report?wallet=…  JSON report
   ▼
Flask (gunicorn in production)
   ├── realexit/solana.py       JSON-RPC, endpoint rotation, SPL + Token-2022 + native SOL
   ├── realexit/coingecko.py    tokens/multi, pools (+pair ids), info, top_holders, simple/price, GeckoTerminal fallback
   ├── realexit/exit_model.py   pool selection, pair check, hop-by-hop constant-product exits, ladder, verdicts, reasons
   ├── realexit/report.py       assembly: price → analyse → quote → headline (matched coverage)
   ├── realexit/cache.py        memory + SQLite TTL cache (survives restarts)
   └── realexit/http.py         bounded-retry JSON client, injectable for tests
```

No database server, no build step, one Python process.

## The estimate model (and its limits)

For each analysed holding:

1. Keep up to three usable pools, deepest first, that pay out in a stablecoin or SOL.
2. Estimate the token-side reserve as `reserve_in_usd / 2 / price`.
3. Sell hop by hop: each hop takes at most 30 % of the pool's *current* token-side reserve, trades on the constant-product curve (`out = Q·x / (R+x)`) with a 30 bps fee, then updates that pool's reserves. Larger positions keep trading at progressively worse prices until the pool runs out of quote currency — the market, not an arbitrary cutoff, is what stops the sale.
4. Anything left after the pools are drained is reported as unsold.
5. Prefer Jupiter's live `outAmount` for every ladder rung when quotes exist for all three sizes; otherwise use the pool model for all three, so the ladder can never show a bigger return for a larger sale.

### The three questions the model refuses to answer

- **“What if I sell into a pool that pays another token?”** Not counted. A swap that hands you another speculative token is not cash, and that token's price is exactly the number that cannot be trusted in a long-tail pool.
- **“What if the two price sources disagree?”** No estimate. A batch price 7× below the pool price would otherwise print a *gain* on a forced sale.
- **“What if there is no price or no pool?”** Unknown, excluded from both sides of the headline, and counted in `coverage.excluded_*`. Missing evidence is never displayed as a loss of 100 %.

This is a transparent estimate, not an order-book simulation. Real fills differ because of routing, fees, price movement, MEV, transfer restrictions and data freshness. A token with no route is *unknown*, not proven worthless.

`docs/CALIBRATION.md` compares both estimators against Jupiter for the same $500 sell and explains why the router is the headline: on deep pools the model is within ±1 %, on one thin pool it was off by −8.6 % / +13.6 % in either direction.

## Run it locally

Python 3.10+. No frontend build step, no database to install.

```bash
git clone https://github.com/hhddyhiid/realexit.git
cd realexit
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # optional: add a CoinGecko Analyst/Pro key
python3 server.py             # http://localhost:8080
```

Without a key the app still runs: prices and pools fall back to GeckoTerminal's public API (symbols may read `UNKNOWN` and the public endpoint is rate-limited). With a key, every endpoint above is used.

### Tests — offline, deterministic, no key required

```bash
python3 -m unittest discover -s tests -v
```

The suite uses recorded fixtures and injected fakes only: no network, no API key, no wallet. It covers the exit math (small/large/thin/multi-hop/unsold), the hop-by-hop reserve update, pair-aware pool selection, ladder monotonicity and router-vs-model consistency, verdict and reason thresholds, every CoinGecko parser including 404 degradation, pair relationships and the keyless fallback, report assembly (matched coverage, aggregate tail, price disagreement, mixed methods, SOL row, analysis cap, a single failing upstream, zero-token wallet, headline arithmetic), RPC failure mapping, and the Flask routes.

### Verify the live deployment without a key

```bash
python3 ops/verify_live.py                       # checks https://sol.amerb.com
python3 ops/verify_live.py --base http://localhost:8080
```

It calls the public endpoints, re-runs the arithmetic the page shows (headline = rows + aggregate tail, exit = the 100 % rung, haircuts, ladder monotonicity, coverage counts) and exits non-zero if anything is inconsistent — a judge can confirm the deployed build and its numbers without a CoinGecko key.

### Reproduce the calibration

```bash
python3 ops/calibrate.py --symbols BONK,JitoSOL --usd 500
```

Prints pool-model output, Jupiter output and the difference for each token, using only public endpoints.

## API

| Route | Response |
|---|---|
| `GET /` | the single-page app |
| `GET /api/health` | version, whether a CoinGecko key is configured, cache hit/miss counters |
| `GET /api/demo` | the three demo wallet addresses and their stories |
| `GET /api/report?wallet=<base58>` | the full report JSON |

Errors are a stable contract: `400 bad_wallet`, `404 wallet_not_found`, `429 rate_limited`, `503 upstream_busy`, `500 internal`, each as `{"ok": false, "error": {"code", "message"}}`.

## What changed since 1 December

RealExit did not exist as a product on 1 December. That day it was a plan plus a throwaway prototype script. Everything that runs today was written after it: the `realexit/` package, the Solana and CoinGecko clients, the SQLite cache, the exit model, the report assembly, the Flask routes, the entire UI, and the offline test suite. `docs/BUILD-NOTES.md` records the before/after.

## Limitations we would fix next

- Token-2022 transfer-fee extensions are not decoded yet, so a transfer-fee token reads slightly better than reality.
- A position larger than the pools it can reach is reported as “the pools run out” rather than as a multi-day exit plan with a schedule.
- When Jupiter will not quote a very large amount, the row falls back to the pool model and says so; a liquidity-aware sizing ladder (quote 10 %/25 %/50 % of capacity) is the next step.
- The aggregate tail estimate uses a token's total reserve without checking each pair, so it is deliberately coarser than an analysed row — the UI labels it.
- Native SOL is priced from CoinGecko but not routed through Jupiter (it is already the quote asset).

## License

MIT — see [LICENSE](LICENSE). Market data is provided by CoinGecko under their API terms; RealExit is not affiliated with CoinGecko or Solana.
