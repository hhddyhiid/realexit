# RealExit

**Your wallet says one number. Today it is worth another.**

RealExit reads a public Solana wallet and estimates what its holdings would actually return if sold right now, then explains the gap token by token: pool depth, 24-hour volume, pool age, what each pool pays out in, mint/freeze authority, holder concentration, and a 25 % / 50 % / 100 % sell ladder for every position.

- Live demo → **https://sol.amerb.com**
- 2 minute demo video → **https://check.amerb.com/realexit/demo.mp4**

[![Landing page](docs/screenshots/laptop-empty.png)](https://sol.amerb.com)

RealExit is read-only. It never asks for a signature, never moves funds, and never sends a transaction. Every number is an estimate, not a fill and not financial advice.

---

## The problem it solves

A portfolio screen multiplies your balance by the last traded price. That price is what *one small trade* cleared at. It is not what **your** position is worth: a $300 k position in a token with a $12 k pool cannot leave at the quoted price, thousands of airdropped long-tail tokens have no buyer at all, and a pool that pays you in another speculative token is not a dollar exit.

RealExit answers one question in a few seconds: **if this wallet tried to exit today, how much money would actually come out, and why is the rest stuck on the screen?**

Three real wallets, measured live on 2026-12-06 00:06 UTC+8 with the run saved in [`docs/EVIDENCE.md`](docs/EVIDENCE.md) (numbers move with the market; reproduce them with `ops/verify_live.py`):

| Demo wallet | Holdings | Screen value | Realistic exit today | Gap | Response |
|---|---|---|---|---|---|
| A memecoin bag `C8kCG…TyzZ` | 31 tokens | $2,486 | $2,292 | **−7.8 %** | 0.7 s |
| The dust drawer `8X8ZV…xYW6` | 174 tokens | $552 | $529 | −4.1 % (66 tokens have no price at all, 70 positions are disclosed as not estimated) | 0.7 s |
| A fund-sized wallet `9DrvZ…DWpmo` | 346 tokens | **$406,537,008** | **$65,095,710** | **−84.0 %** | 0.7 s |

The third row is the product in one line: the wallet screen shows $407 M, and the model finds a buyer for only $65 M of it at today's prices — one dSOL position alone accounts for $117 M of the gap.

## What a report contains

- **Two headline numbers, matched** — the same positions on both sides: *“Your wallet shows $406,537,008 across the holdings we could estimate. Today you could get about $65,095,710. $341,441,298 of it is paper. Another 58 position(s) worth $6,091,527 could not be estimated.”*
- **A coverage sentence, always** — how many positions could not be estimated and how much they are worth, in the headline itself.
- **A row per holding** — haircut bar, verdict (`liquid` / `thin` / `trapped` / `no market` / `unknown`), one-line reason in plain language, and the method actually used (`router` = live Jupiter quote, `pool-model` = depth model).
- **Expandable detail per token** — deepest pool name, TVL, 24 h volume, pool age, mint and freeze authority, top-10 holder share, holder count, and the sell ladder with the modeled output for 25 %, 50 % and 100 % of the position.
- **Honest gaps** — a token with no usable price, no dollar-paying pool, or two CoinGecko price sources that disagree by more than half is reported as *unknown* and left out of both totals, never counted as zero.
- **A linkable report** — the address lives in the URL (`?wallet=…`), and if a Solana wallet extension is installed the page offers **Connect wallet** instead of making you copy an address.
- **Mobile layout** — the same report at 390 px with no horizontal scrolling.

| Desktop report | Token detail | Mobile |
|---|---|---|
| ![Report](docs/screenshots/desktop-report.png) | ![Expanded token](docs/screenshots/desktop-expanded.png) | ![Mobile](docs/screenshots/mobile-report.png) |

| Fund-sized wallet | Its dSOL position |
|---|---|
| ![Fund wallet](docs/screenshots/fund-report.png) | ![Fund token](docs/screenshots/fund-expanded.png) |

## How the CoinGecko API is used

CoinGecko is the data backbone: it supplies the prices, the pools, the pair identities, the safety fields and the token names that the whole estimate is built on. The endpoint mix is chosen for the 500 calls/min Analyst allowance — one batched call prices an entire bag.

| Endpoint | Used for | Cache |
|---|---|---|
| `GET /onchain/networks/solana/tokens/multi/{mints}` | Batched price, supply, reserve, 24 h volume, symbol, name, logo, CoinGecko coin id for up to 25 mints per call — this is how a 346-token wallet is priced in a handful of requests | 60 s |
| `GET /onchain/networks/solana/tokens/{mint}/pools` | Pool depth (`reserve_in_usd`), 24 h volume, pool age, the token's own pool price, and — from the pool's `base_token` / `quote_token` relationships — **what the pool pays out in**, for up to three usable pools per holding | 10 min |
| `GET /onchain/networks/solana/tokens/{mint}/info` | Mint authority, freeze authority, top-10 holder concentration, holder count, honeypot flag, logo | 1 h |
| `GET /onchain/networks/solana/tokens/{mint}/top_holders` | Optional concentration cross-check; a 404 degrades to `null` instead of failing the report | 1 h |
| `GET /simple/price` | Fallback price by CoinGecko coin id when the batched USD price is missing | 60 s |
| GeckoTerminal public `/networks/solana/tokens/{mint}/pools` | Keyless fallback when no API key is configured, including base/quote price orientation | 10 min |

Five data-hygiene rules in `realexit/exit_model.py` came directly from using the data, not from theory:

1. Pools above a $1 bn TVL ceiling are ignored — a fake-priced counterparty token produced an “$8 bn MONERO/USDC pool”.
2. A pool quoted in another speculative token is **not** counted as a dollar exit.
3. A pool quoting a price more than 50 % away from the token's market price is ignored: one $1 k pool quoted a token at 40× the batch price and would otherwise have become “best execution”.
4. Pools with zero 24 h volume are only preferred when no tradeable pool is a serious fraction of the deepest one (dSOL lists its deep pool with zero volume while a $830 side pool carries all the trades).
5. When the batch price and the pool price disagree by more than half, the token is reported as unknown instead of turning the disagreement into a fake gain or a fake loss.

CoinGecko attribution appears in the page footer and in the copied summary, as the API terms require.

## How Solana is used

The report is built from chain state, not from a cached portfolio API:

- **Solana JSON-RPC** `getTokenAccountsByOwner` for both the SPL Token program and **Token-2022**, so new-program tokens are included; `getBalance` adds native SOL as its own row. Endpoints rotate on failure (`SOLANA_RPCS`), and a rate-limited RPC returns a clean 429/503 to the UI instead of a stack trace.
- **Jupiter** (`lite-api.jup.ag/swap/v1/quote`) gives a live, route-aware sell quote for the largest holdings — at all three ladder sizes, so each rung records whether it is an executable price or a model.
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
   ├── realexit/exit_model.py   pool selection, pair and price checks, exact constant-product split, ladder, verdicts, reasons
   ├── realexit/report.py       assembly: price → analyse (two tiers) → quote → matched headline
   ├── realexit/cache.py        memory + SQLite TTL cache (survives restarts)
   └── realexit/http.py         bounded-retry JSON client, injectable for tests
```

No database server, no build step, one Python process.

## The estimate model (and its limits)

For each holding:

1. Keep up to three usable pools, deepest first, that pay out in a stablecoin or SOL and quote a sane price.
2. Estimate the token-side reserve as `reserve_in_usd / 2 / price`.
3. Solve the sale **exactly** on the constant-product curves: the marginal price is equalised across the chosen pools (`x_i = (√(Q_i·R_i·f/λ) − R_i) / f`, λ by bisection), with a 30 bps fee. There is no hop limit and no arbitrary capacity: a very large order keeps pushing λ down until the pools approach their total quote reserve, and the average price falls accordingly.
4. Prefer Jupiter's live `outAmount` for each ladder rung where a quote exists; otherwise use the pool model for that rung. Rungs are clipped so a partial sale never claims more than a larger one.

### The three questions the model refuses to answer

- **“What if I sell into a pool that pays another token?”** Not counted. A swap that hands you another speculative token is not cash, and that token's price is exactly the number that cannot be trusted in a long-tail pool.
- **“What if the two price sources disagree?”** No estimate. A batch price 7× below the pool price would otherwise print a *gain* on a forced sale.
- **“What if there is no price or no dollar-paying pool?”** Unknown, excluded from both sides of the headline, and counted in `headline.coverage`. Missing evidence is never displayed as a loss of 100 %.

### Coverage, not a convenient subset

The headline is computed over positions that were **actually estimated**:

- the largest 12 holdings get pool checks, safety data and live quotes;
- the next 36 get a pair-aware pool estimate;
- anything beyond that, plus anything with no price or no dollar-paying pool, is counted and disclosed in the headline sentence (`coverage.excluded_count`, `coverage.excluded_nominal_usd`, `coverage.unpriced_count`).

`ANALYZE_MAX` and `POOLS_CHECK_MAX` tune the tiers; the disclosure is not optional.

This is a transparent estimate, not an order-book simulation. Real fills differ because of routing, fees, price movement, MEV, transfer restrictions and data freshness. A token with no route is *unknown*, not proven worthless.

`docs/CALIBRATION.md` compares both estimators against Jupiter for the same sells and explains why the router is the headline: on deep pools the model is within ±1 %, at $25 k size on a memecoin it is ~12 % conservative.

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

Or with Docker:

```bash
docker build -t realexit .
docker run --rm -p 8080:8080 --env-file .env realexit
```

Without a key the app still runs: prices and pools fall back to GeckoTerminal's public API (symbols may read `UNKNOWN` and the public endpoint is rate-limited). With a key, every endpoint above is used.

### Tests — offline, deterministic, no key required

```bash
python3 -m unittest discover -s tests -v
```

47 tests, no network, no API key, no wallet: the exit math (small/large/thin/multi-pool, the exact split, the pool ceiling), pair and price hygiene, ladder monotonicity and per-rung methods, verdict and reason thresholds, every CoinGecko parser including 404 degradation, pair relationships and the keyless fallback, report assembly (matched coverage, exclusion buckets, price disagreement, mixed methods, SOL row, tier caps, a single failing upstream, zero-token wallet, headline arithmetic), RPC failure mapping, and the Flask routes.

### Verify the live deployment without a key

```bash
python3 ops/verify_live.py                       # checks https://sol.amerb.com
python3 ops/verify_live.py --base http://localhost:8080 --json evidence.json
```

It calls the public endpoints and re-runs the arithmetic the page shows: headline = estimated rows, exit = the 100 % rung, haircuts, ladder monotonicity, USDC 1:1, router rows positive, coverage buckets consistent, and the build id of the service. Exit code is non-zero on any inconsistency.

### Reproduce the calibration

```bash
python3 ops/calibrate.py --symbols BONK,JitoSOL --usd 500
python3 ops/calibrate.py --symbols BONK,JitoSOL --usd 25000
```

Prints pool-model output, Jupiter output and the difference for each token, using public endpoints.

## API

| Route | Response |
|---|---|
| `GET /` | the single-page app |
| `GET /api/health` | version, build id, whether a CoinGecko key is configured, cache hit/miss counters |
| `GET /api/demo` | the three demo wallet addresses and their stories |
| `GET /api/report?wallet=<base58>` | the full report JSON |

Errors are a stable contract: `400 bad_wallet`, `404 wallet_not_found`, `429 rate_limited`, `503 upstream_busy`, `500 internal`, each as `{"ok": false, "error": {"code", "message"}}`.

## What changed since 1 December

RealExit did not exist as a product on 1 December. That day it was a plan plus a throwaway prototype script. Everything that runs today was written after it: the `realexit/` package, the Solana and CoinGecko clients, the SQLite cache, the exit model, the report assembly, the Flask routes, the entire UI, and the offline test suite. `docs/BUILD-NOTES.md` records the before/after.

## Limitations we would fix next

- Token-2022 transfer-fee extensions are not decoded yet, so a transfer-fee token reads slightly better than reality.
- A position larger than its pools is reported as “the pools run out”, not as a multi-day exit schedule.
- The pool model is deliberately conservative at size (see calibration); when a router quote exists for a size, it wins.
- Only the largest 48 positions are checked at pool level per request; the rest are disclosed, not guessed. A background job that warms the whole wallet is the natural next step.
- Native SOL is priced from CoinGecko but not routed through Jupiter (it is already the quote asset).

## License

MIT — see [LICENSE](LICENSE). Market data is provided by CoinGecko under their API terms; RealExit is not affiliated with CoinGecko or Solana.
