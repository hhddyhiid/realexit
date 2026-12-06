# RealExit

**Your wallet says one number. Today it is worth another.**

RealExit reads a public Solana wallet and estimates what its holdings would actually return if sold right now, then explains the gap token by token: pool depth, 24-hour volume, pool age, what each pool pays out in, mint/freeze authority, holder concentration, and a 25 % / 50 % / 100 % sell ladder for every position.

- Live demo → **https://sol.amerb.com**
- How accurate is it? → **https://sol.amerb.com/validation** (the model measured against live quotes, size by size)
- 3 minute demo video → **https://check.amerb.com/realexit/demo.mp4?v=2** (re-recorded for this build: the three wallets, a dSOL position whose route stops at 5 %, and the validation page it is measured on)

[![Landing page](docs/screenshots/laptop-empty.png)](https://sol.amerb.com)

RealExit is read-only. It never asks for a signature, never moves funds, and never sends a transaction. Every number is an estimate, not a fill and not financial advice.

---

## The problem it solves

A portfolio screen multiplies your balance by the last traded price. That price is what *one small trade* cleared at. It is not what **your** position is worth: a $300 k position in a token with a $12 k pool cannot leave at the quoted price, thousands of airdropped long-tail tokens have no buyer at all, and a pool that pays you in another speculative token is not a dollar exit.

RealExit answers one question in a few seconds: **if this wallet tried to exit today, how much money would actually come out, and why is the rest stuck on the screen?**

Three real wallets, measured live on 2026-12-06 02:12 UTC (10:12 HKT) against build `0.6.0-2026-12-06-calibration`, saved in [`docs/EVIDENCE.md`](docs/EVIDENCE.md) (reproduce with `ops/verify_live.py`):

| Demo wallet | Holdings | Screen value | Sellable today at quoted prices | Gap | Response |
|---|---|---|---|---|---|
| A memecoin bag `C8kCG…TyzZ` | 32 tokens | $2,510 | $2,420 | **−3.6 %** | 2.7 s (1.1 s warm) |
| The dust drawer `8X8ZV…xYW6` | 175 tokens | $500 | $493 | −1.4 % (65 tokens have no price, 80 positions disclosed as not estimated) | 4.8 s (0.9 s warm) |
| A fund-sized wallet `9DrvZ…DWpmo` | 346 tokens | **$378,907,201** | **$89,838,034** | **−76.3 %** | 6.4 s cold (1.3 s warm) |

The third row is the product in one line: the wallet screen shows $379 M, and today's best quotes would pay $90 M — the other $239 M is what no quote we could get would buy at any size we tried, so those tokens stay in the wallet. The dSOL position alone ($116.7 M on screen) is worth about **$3–10 M**, and the size that wins moves with the routes: the calibration run below had a $10 M sale at $9.81 M, later live checks had a 5 % sale at $5.8 M and a $10 M sale at $3.3 M. Every published value is the **lower of two quotes at the winning size**, so it survives being checked again — and it is never the collapsed quote for selling all of it ($85 k).

**The number moves with live routing, and we say so.** Checks minutes apart on the same wallet returned $87 M, $90 M, $92 M and $95 M, because Jupiter's routes and prices change between them. Every report stamps its check time, every position names the size it was valued at, and `/validation` keeps the quote timestamps. A single number is a snapshot, not a promise.

## What a report contains

- **Two headline numbers, matched, with the cash and the inventory separated** — the same positions on both sides, and the arithmetic adds up to the penny: *“Your wallet shows $378,907,201 across the holdings we could estimate. Today, buyers' best quotes would pay about $89,838,034 for $139,921,283 of it — $50,083,249 of that screen value goes to price impact — and the other $238,985,918 belongs to tokens no quote would buy at any size we tried, so they stay in the wallet. Another 67 position(s) worth $46,456,191 could not be estimated.”* (139.9 M + 239.0 M = 378.9 M; 139.9 M − 50.1 M = 89.8 M.)
- **A coverage sentence, always** — how many positions could not be estimated and how much they are worth, in the headline itself.
- **A row per holding** — haircut bar, verdict (`liquid` / `thin` / `trapped` / `no market` / `unknown`), a badge when the router stops filling at a certain size, a badge when the screen price itself looks stale, one-line reasons in plain language, and the method actually used (`router` = live Jupiter quote, `pool-model` = depth model).
- **Expandable detail per token** — deepest pool name, TVL, 24 h volume, pool age, mint and freeze authority, top-10 holder share, which price the value used, what a small live sale implies per token, and the sell ladder with the modelled output for 25 %, 50 % and 100 % of the position.
- **Honest gaps** — a token with no usable price, no dollar-paying pool, or two CoinGecko price sources that disagree by more than half is reported as *unknown* and left out of both totals, never counted as zero.
- **Honest ceilings** — the position is valued at the best quote observed at **any** size (5 %, 10 %, 25 %, 50 %, 100 %), because a whale position is worth what its best executable sale returns, not what a collapsed full-size quote returns. When that best sale is smaller than the position, the row says *“route stops at 10 %”* and the ladder shows which rung produced the number. The extra tokens are not worthless; there is simply no executable route for them at this moment.
- **A linkable report** — the address lives in the URL (`?wallet=…`), and if a Solana wallet extension is installed the page offers **Connect wallet** instead of making you copy an address.
- **Mobile layout** — the same report at 390 px with no horizontal scrolling.

| Desktop report | Token detail | Mobile |
|---|---|---|
| ![Report](docs/screenshots/desktop-report.png) | ![Expanded token](docs/screenshots/desktop-expanded.png) | ![Mobile](docs/screenshots/mobile-report.png) |

| Fund-sized wallet | Its dSOL position |
|---|---|
| ![Fund wallet](docs/screenshots/fund-report.png) | ![Fund token](docs/screenshots/fund-expanded.png) |

## How accurate is the estimate? (the measurement the review asked for)

The headline uses a live Jupiter quote where one exists, so the pool model is not the number most users see — but it still drives the price, the depth story, the verdicts and every explanation. So it is measured, not asserted: `ops/calibrate_big.py` sells a real wallet's dSOL, dfdvSOL and JitoSOL positions at **1 %, 5 %, 10 %, 25 %, 50 % and 100 % of the position plus $1 k / $10 k / $100 k / $1 M / $10 M anchors**, computes the pool model on the CoinGecko snapshot, and asks Jupiter for the same raw amount at the same moment. mSOL, hSOL, jupSOL and BONK run as controls where a live pool exists.

Last run: **67 sizes, 67 live quotes, 22 sizes where the model declined to publish, 8 non-monotonic quote pairs** (`docs/evidence/calibration-latest.json`, rendered at `/validation`). A quote that fails is recorded as a failure — an earlier run had one HTTP 400 on a $11.7 M dSOL sale — never silently dropped.

| Size band | Model error, median / worst | Market-priced rows only | Sizes |
|---|---|---:|---:|
| < $10 k | 0.8 % / 100.6 % | **0.6 % / 5.0 %** | 18 |
| $10 k – $1 M | 11.0 % / 87.6 % | 7.1 % / 62.5 % | 13 |
| > $1 M | 68.5 % / 409.4 % | 68.5 % / 409.4 % | 14 |

“Market-priced rows” keeps only the 40 rows whose reference price came from the CoinGecko market feed. A row priced off a dead pool cannot judge the model — dfdvSOL has no market price at all and its pool quotes **2×** the price a live sale implies.

| | |
|---|---|
| ![Validation page](docs/screenshots/validation-top.png) | ![One token, measured](docs/screenshots/validation-token.png) |

What the numbers say, in the order that matters:

1. **Under $10 k the model is a model.** On the 15 market-priced sales below $10 k (five tokens, $100 / $1 k / $3 k sizes) the median error is **0.6 %** and the worst is **5.0 %** — it is a fair explanation of depth for the long tail it was built for. The band is *below* $10 k; a $10 k sale lands in the next band, where jupSOL's error is 14.3 %. The 100.6 % outlier in the left column is dfdvSOL at $100, whose reference price comes from a dead pool — which is exactly why the right column exists.
2. **At size it is conservative, and the reason is visible in the data.** CoinGecko lists DEX pools; Jupiter also routes through staking and perp liquidity (Sanctum, Perps) that is not a pool at all. On a $1 M JitoSOL sale the model says $721 k where the route says $997 k (−27.7 %).
3. **Where the model cannot see a live pool it refuses instead of inventing one.** dSOL's deepest pools ($613,894) are frozen at a 2025 SOL price, 2.5× today's market, so they are rejected; the only pool with a live price holds **$99** against a $116.7 M position, so the model declined all 13 sizes rather than print a $98 “estimate”. The production report applies the same rule and says *“the pools it can use hold only $99 against a $116,745,014 position”*.
4. **The screen price can be wrong too, not only the exit.** A live $1,000 dfdvSOL sale implies **$64.59** per token while the screen price is **$132.15** (−51.1 %) — the token has no market price and its pool has not traded in 24 h. The product runs that probe on every row and flags it.
5. **Whale sizes break the route itself.** The quotes stop being monotonic: dSOL quoted **$4.08 M for a 25 % sale**, **$85 k for 100 %** (99.86 % price impact) and **$9.81 M for a $10 M sale**. That is why the product quotes round dollar sizes as well as percentage rungs. In the benchmark that made the position worth **$9.81 M** (the $10 M sale); in later live runs the same logic valued it between **$3.3 M and $9.9 M**, depending on which size quoted best and on the second, confirming quote. The one number it is never valued at is the collapsed full-size quote.

The whole run is re-checkable without a key or a network: every model value is recomputed from the pool snapshot stored in the file, every quote carries its slot and UTC timestamp, and the summary is recomputed from the rows.

```bash
python3 ops/calibrate_big.py --json docs/evidence/calibration-latest.json --md docs/CALIBRATION-BIG.md
python3 ops/calibrate_big.py --verify docs/evidence/calibration-latest.json
```

Full table with every size, route and timestamp: [`docs/CALIBRATION-BIG.md`](docs/CALIBRATION-BIG.md).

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

Seven data-hygiene rules in `realexit/exit_model.py` came directly from using the data, not from theory:

1. Pools above a $1 bn TVL ceiling are ignored — a fake-priced counterparty token produced an “$8 bn MONERO/USDC pool”.
2. A pool quoted in another speculative token is **not** counted as a dollar exit.
3. A pool quoting a price more than **25 %** away from the token's market price is ignored. (It was 50 % until the calibration run above: dSOL's “deepest” pools sit 149 % away, frozen at a 2025 SOL price, and a 50 % band let a $98 estimate through for a $116 M position.)
4. Pools with zero 24 h volume are only preferred when no tradeable pool is a serious fraction of the deepest one (dSOL lists its deep pool with zero volume while a $830 side pool carries all the trades).
5. When the batch price and the pool price disagree by more than the tolerance, the token is reported as unknown instead of turning the disagreement into a fake gain or a fake loss.
6. A token with **no** market price falls back to its deepest pool's price — and the row is labelled `price used: from a pool, no market feed`, because a price read off a dead pool is a weaker number.
7. The deepest pools can be stale while a dust pool is the only live one; the reason text names both, so “the deepest pool is $152 deep” can never be read as “this token has $152 of liquidity”.

CoinGecko attribution appears in the page footer and in the copied summary, as the API terms require.

## How Solana is used

The report is built from chain state, not from a cached portfolio API:

- **Solana JSON-RPC** `getTokenAccountsByOwner` for both the SPL Token program and **Token-2022**, so new-program tokens are included; `getBalance` adds native SOL as its own row. Endpoints rotate on failure (`SOLANA_RPCS`), and a rate-limited RPC returns a clean 429/503 to the UI instead of a stack trace.
- **Jupiter** (`lite-api.jup.ag/swap/v1/quote`) gives a live, route-aware sell quote for the largest holdings at **5 %, 10 %, 25 %, 50 % and 100 % of the position, plus a $1,000 probe**. Each ladder rung records whether it is an executable price or a model; the probe checks the screen price itself.
- **Route collapse is handled explicitly.** A position is worth the best quote observed at any size: when a 100 % quote comes back below a smaller sale, the row records `route_limited` and `best_size_pct` and the UI says “route stops at 10 %”. Quoting only the ladder rungs was not enough — dSOL's *ladder* quotes top out at $4.08 M (25 %) while a **$10 M sale quoted $9.81 M** in the benchmark, so the position is valued at the best sale across both grids, not at $4.08 M and certainly not at the $85 k the 100 % quote returned. The winning size is quoted twice and the lower value is published, because that sale can quote several times apart a minute later.
- **Real SPL decimals** are read from the chain — a decimals guess makes every later amount wrong (one test token is 9 decimals, not 6; BONK is 5).
- **Wallet connect** uses the injected provider (`window.phantom.solana`, `window.solana`, Solflare, Backpack) only to read the public key. No signature, no transaction, and the page works identically with a pasted address.

## Architecture

```text
Browser (single page, no framework, no CDN)
   │  GET /                     static/index.html
   │  GET /validation           static/validation.html   (the calibration, drawn in-page)
   │  GET /api/report?wallet=…  JSON report
   │  GET /api/validation       the published calibration run
   ▼
Flask (gunicorn in production)
   ├── realexit/solana.py       JSON-RPC, endpoint rotation, SPL + Token-2022 + native SOL
   ├── realexit/coingecko.py    tokens/multi, pools (+pair ids), info, top_holders, simple/price, GeckoTerminal fallback
   ├── realexit/exit_model.py   pool selection, pair and price checks, exact constant-product split, ladder, verdicts, reasons
   ├── realexit/report.py       assembly: price → analyse (two tiers) → quote + probe → matched headline
   ├── realexit/cache.py        memory + SQLite TTL cache (survives restarts)
   └── realexit/http.py         bounded-retry JSON client, injectable for tests
```

No database server, no build step, one Python process.

## The estimate model (and its limits)

For each holding:

1. Keep up to three usable pools, deepest first, that pay out in a stablecoin or SOL and quote a price within 25 % of the market.
2. Estimate the token-side reserve as `reserve_in_usd / 2 / price`.
3. Solve the sale **exactly** on the constant-product curves: the marginal price is equalised across the chosen pools (`x_i = (√(Q_i·R_i·f/λ) − R_i) / f`, λ by bisection), with a 30 bps fee. There is no hop limit and no arbitrary capacity: a very large order keeps pushing λ down until the pools approach their total quote reserve, and the average price falls accordingly.
4. Prefer Jupiter's live `outAmount` for each ladder rung where a quote exists; otherwise use the pool model for that rung. Rungs are floored by the best quote seen, never by a collapsed larger one.
5. The row's exit value is the 100 % rung, and that rung is floored by the best quote observed at *any* size (5 / 10 / 25 / 50 / 100 %). When the best sale is smaller than the position, the row is marked `route_limited` with `best_size_pct`, and the UI explains it.
6. A pool side of the estimate is refused when the usable pools hold less than $1,000, or less than 1 % of the sale — the same rule the calibration uses. The row still appears, with the pool depth in its reason, but it is counted in “could not be estimated” rather than given a dust-pool number.

### The four questions the model refuses to answer

- **“What if I sell into a pool that pays another token?”** Not counted. A swap that hands you another speculative token is not cash, and that token's price is exactly the number that cannot be trusted in a long-tail pool.
- **“What if the two price sources disagree?”** No estimate. A batch price 7× below the pool price would otherwise print a *gain* on a forced sale.
- **“What if there is no price or no dollar-paying pool?”** Unknown, excluded from both sides of the headline, and counted in `headline.coverage`. Missing evidence is never displayed as a loss of 100 %.
- **“What if the pools are dust?”** The calibration declines to model a sale against pools that hold less than 1 % of it, and the app reports the dust pool as the reason rather than a $98 “estimate” for a $116 M position.

### Coverage, not a convenient subset

The headline is computed over positions that were **actually estimated**:

- the largest 12 holdings get pool checks, safety data, live quotes and the $1,000 price probe;
- the next 36 get a pair-aware pool estimate;
- anything beyond that, plus anything with no price or no dollar-paying pool, is counted and disclosed in the headline sentence (`coverage.excluded_count`, `coverage.excluded_nominal_usd`, `coverage.unpriced_count`).

`ANALYZE_MAX` and `POOLS_CHECK_MAX` tune the tiers; the disclosure is not optional.

This is a transparent estimate, not an order-book simulation. Real fills differ because of routing, fees, price movement, MEV, transfer restrictions and data freshness. A token with no route is *unknown*, not proven worthless.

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

55 tests, no network, no API key, no wallet: the exit math (small/large/thin/multi-pool, the exact split, the pool ceiling), pair and price hygiene including the 25 % band, ladder monotonicity, the forward floor that survives a collapsed whale quote, per-rung methods, verdict and reason thresholds, every CoinGecko parser including 404 degradation, pair relationships and the keyless fallback, report assembly (matched coverage, exclusion buckets, price disagreement, mixed methods, SOL row, tier caps, a single failing upstream, zero-token wallet, headline arithmetic), the route-limited and price-suspect flags, RPC failure mapping, and the Flask routes including `/validation` and `/api/validation`.

### Verify the live deployment without a key

```bash
python3 ops/verify_live.py                       # checks https://sol.amerb.com
python3 ops/verify_live.py --base http://localhost:8080 --json evidence.json
```

It calls the public endpoints and re-runs the arithmetic the page shows: headline = estimated rows, exit = the 100 % rung, haircuts, ladder monotonicity, USDC 1:1, router rows positive, coverage buckets consistent, route-limited rows equal to the rung they name, price-suspect rows backed by a probe, the published calibration matching its own rows, and the build id of the service.

It then **re-quotes the five largest positions of every wallet against Jupiter directly** — outside the app — for exactly the sale the report says it priced, and records every delta in the evidence file (`requote`). In the saved run USDG, dfdvSOL, JitoSOL and dSOL matched within 0.1 %, PYUSD came back **34.7 % higher** (the report had no route for it and fell back to its pool model — conservative, and not hidden), and one row had no fresh route at all when it was re-checked. That is the closest thing to an independent execution check available without signing a transaction. Exit code is non-zero when a material row claims more than 60 % above a fresh quote (35 % for small rows).

### Reproduce the calibration

```bash
python3 ops/calibrate_big.py --wallet <base58> --json out.json --md out.md
python3 ops/calibrate_big.py --verify out.json     # offline, no key, no network
```

## API

| Route | Response |
|---|---|
| `GET /` | the single-page app |
| `GET /validation` | the calibration page |
| `GET /api/health` | version, build id, whether a CoinGecko key is configured, cache hit/miss counters |
| `GET /api/demo` | the three demo wallet addresses and their stories |
| `GET /api/report?wallet=<base58>` | the full report JSON |
| `GET /api/validation` | the published calibration run (the same file `--verify` checks) |

Errors are a stable contract: `400 bad_wallet`, `404 wallet_not_found`, `429 rate_limited`, `503 upstream_busy`, `500 internal`, each as `{"ok": false, "error": {"code", "message"}}`.

## What changed in this version (0.5.2)

- **A reproducible calibration benchmark** for the large positions: `ops/calibrate_big.py` + `docs/CALIBRATION-BIG.md` + `/validation`, 67 sizes, quote slot and timestamp on every row, route failures recorded, error bounds by size band, and an offline verifier.
- **Route-limited valuation.** A collapsed 100 % quote no longer drags the whole ladder down to its value; the best quote seen is carried forward and disclosed.
- **A $1,000 probe on every top holding.** It turns “the price might be stale” into a number, and the row flags the token when a live sale disagrees with the screen price by more than 20 %. It is how the app now catches that dfdvSOL's screen value is roughly 2× its real price.
- **Tighter pool-price hygiene (25 %)** and a stale-pool disclosure, both driven by dSOL's frozen 2025 pools.
- **A separate `/validation` page** with log-log value-vs-size charts, error bounds by size band (all rows and market-priced rows), the full table with routes and timestamps, and the reproduction commands.
- **A finer quote grid (5 %, 10 %, 25 %, 50 %, 100 % + a $1,000 probe)** because the best executable sale is not always the largest rung; and the dust-pool refusal is now enforced in production as well as in the benchmark.

## Limitations we would fix next

- Token-2022 transfer-fee extensions are not decoded yet, so a transfer-fee token reads slightly better than reality.
- A position larger than its pools is reported as “the pools run out” (or at the best quote observed), not as a multi-day exit schedule.
- The pool model is deliberately conservative at size; when a router quote exists for a size, it wins. The calibration quantifies exactly where that matters.
- Only the largest 48 positions are checked at pool level per request; the rest are disclosed, not guessed. A background job that warms the whole wallet is the natural next step.
- Native SOL is priced from CoinGecko but not routed through Jupiter (it is already the quote asset).
- The headline moves between runs when Jupiter's routing changes: a token that had a route a minute ago may fall back to the pool model, which is more conservative. The report says which method priced each row, and the evidence files keep the timestamps.

## License

MIT — see [LICENSE](LICENSE). Market data is provided by CoinGecko under their API terms; RealExit is not affiliated with CoinGecko or Solana.
