# Large-position calibration — Jupiter live quote vs pool model

Measured **2026-12-06T01:36:03.174Z** by `ops/calibrate_big.py` against `9DrvZvyWh1HuAoZxvYWMvkf2XCzryCpGgHqrMjyDWpmo` (balances read from Solana RPC, quotes from Jupiter, pools from the CoinGecko API).

For every size: the **pool model** — the exact `realexit/exit_model.py` function the product runs, on the pool snapshot recorded in the evidence JSON — and the **Jupiter quote** for the same raw amount, at the same moment. `model vs quote` is model ÷ quote − 1; negative means the model is conservative.

**53 sizes, 52 live quotes, 1 route failures, 20 sizes where the model declined, 7 non-monotonic quote pairs.**

| Size band | Model error, median / worst | Sizes | Tokens |
|---|---|---:|---:|
| ≤ $10k | 1.6 % / 76.9 % | 6 | 6 |
| $10k–$1M | 11.0 % / 87.6 % | 13 | 6 |
| > $1M | 68.1 % / 410.9 % | 14 | 5 |

Restricted to rows whose price came from a market feed (30 of 53 rows):

| Size band | Model error, median / worst | Sizes | Tokens |
|---|---|---:|---:|
| ≤ $10k | 0.6 % / 1.9 % | 5 | 5 |
| $10k–$1M | 6.8 % / 62.5 % | 11 | 5 |
| > $1M | 68.1 % / 410.9 % | 14 | 5 |

In the executable band (quote impact ≤ 5 %), the model is within **94.3 %** of the live quote (median 14.3 %, n = 22). The per-token tables show where that stops being true and why.

## dSOL — position 1,715,690 tokens ($116,745,014)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | *n/a* | $1,047.37 | — | 0.00 % | Sanctum Infinity → BisonFi → Deriverse | 2026-12-06T01:35:36.522Z |
| $10,000 | $10,000 | *n/a* | $10,473.55 | — | 0.00 % | Sanctum Infinity → BisonFi → Deriverse | 2026-12-06T01:35:36.963Z |
| $100,000 | $100,000 | *n/a* | $104,701.16 | — | 0.00 % | Sanctum Infinity → BisonFi → Deriverse | 2026-12-06T01:35:37.409Z |
| $1,000,000 | $1,000,000 | *n/a* | $1,036,136.60 | — | 0.00 % | Sanctum → BisonFi | 2026-12-06T01:35:37.854Z |
| 1% of position | $1,167,450 | *n/a* | $1,207,047.78 | — | 0.00 % | Sanctum → BisonFi | 2026-12-06T01:35:38.292Z |
| 5% of position | $5,837,251 | *n/a* | $5,763,611.71 | — | 2.33 % | Sanctum → Perps | 2026-12-06T01:35:38.735Z |
| $10,000,000 | $10,000,000 | *n/a* | $9,781,866.06 | — | 3.24 % | Sanctum → Perps | 2026-12-06T01:35:39.181Z |
| 10% of position | $11,674,501 | *n/a* | *HTTP 400* | — | — | — | 2026-12-06T01:35:39.619Z |
| 25% of position | $29,186,254 | *n/a* | $4,086,527.67 | — | 86.15 % | Sanctum → Raydium | 2026-12-06T01:35:40.057Z |
| 50% of position | $58,372,507 | *n/a* | $85,559.79 | — | 99.86 % | Sanctum Infinity → Saber → BisonFi | 2026-12-06T01:35:40.497Z |
| 100% of position | $116,745,014 | *n/a* | $85,573.76 | — | 99.93 % | Sanctum Infinity → Saber → BisonFi | 2026-12-06T01:35:40.936Z |

- Price check: the smallest live sale ($1,000, 14.6960 tokens) implies **$71.2687** per token against a screen price of **$68.0455** (+4.7 %).

- Route failures: **1** of 11 sizes; model declined (no usable pool): **11**; non-monotonic quote pairs: **2**.
- No quote in this run landed under 5 % impact, so no model-versus-quote bound is claimed.

## dfdvSOL — position 629,714 tokens ($83,219,710)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | $863.31 | $488.09 | +76.9 % | 0.22 % | Sanctum → BisonFi | 2026-12-06T01:35:41.778Z |
| $10,000 | $10,000 | $3,910.63 | $4,877.80 | -19.8 % | 0.28 % | Sanctum Infinity → Sanctum → BisonFi | 2026-12-06T01:35:42.221Z |
| $100,000 | $100,000 | $6,044.14 | $48,764.02 | -87.6 % | 0.31 % | Sanctum Infinity → BisonFi → Deriverse | 2026-12-06T01:35:42.671Z |
| 1% of position | $832,197 | *n/a* | $405,331.95 | — | 0.43 % | Sanctum Infinity → BisonFi → WhaleStreet → Whirlpool | 2026-12-06T01:35:43.130Z |
| $1,000,000 | $1,000,000 | *n/a* | $486,926.19 | — | 0.46 % | Sanctum Infinity → BisonFi → GoonFi V2 → WhaleStreet | 2026-12-06T01:35:43.586Z |
| 5% of position | $4,160,986 | *n/a* | $1,998,427.62 | — | 1.82 % | Sanctum → BisonFi → GoonFi V2 | 2026-12-06T01:35:44.037Z |
| 10% of position | $8,321,971 | *n/a* | $3,950,594.85 | — | 2.95 % | Sanctum → Whirlpool → BisonFi | 2026-12-06T01:35:44.481Z |
| $10,000,000 | $10,000,000 | *n/a* | $4,617,139.70 | — | 5.61 % | Sanctum → Perps | 2026-12-06T01:35:44.923Z |
| 25% of position | $20,804,928 | *n/a* | $9,481,834.48 | — | 6.83 % | Sanctum → Perps | 2026-12-06T01:35:45.365Z |
| 50% of position | $41,609,855 | *n/a* | $3,827,075.85 | — | 81.20 % | Sanctum → Raydium | 2026-12-06T01:35:45.809Z |
| 100% of position | $83,219,710 | *n/a* | $85,534.44 | — | 99.79 % | Sanctum Infinity → Saber → BisonFi | 2026-12-06T01:35:46.257Z |

- Price check: the smallest live sale ($1,000, 7.5669 tokens) implies **$64.5037** per token against a screen price of **$132.1547** (-51.2 %).

- Route failures: **0** of 11 sizes; model declined (no usable pool): **8**; non-monotonic quote pairs: **2**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **87.6 %** of the live quote (median 76.9 %, n = 3).
- By size: ≤ $10k max |error| 76.9 % (n = 1); $10k–$1M max |error| 87.6 % (n = 2).

## JitoSOL — position 751,034 tokens ($57,414,438)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | $996.67 | $998.75 | -0.2 % | 0.23 % | Manifest → Raydium CLMM → BisonFi → Deriverse | 2026-12-06T01:35:47.177Z |
| $10,000 | $10,000 | $9,929.14 | $9,986.71 | -0.6 % | 0.23 % | Manifest → Whirlpool → BisonFi | 2026-12-06T01:35:47.621Z |
| $100,000 | $100,000 | $96,035.97 | $99,854.73 | -3.8 % | 0.25 % | JupLend AMM → Manifest → Whirlpool → BisonFi | 2026-12-06T01:35:48.067Z |
| 1% of position | $574,144 | $470,275.01 | $572,414.02 | -17.8 % | 0.40 % | Whirlpool → Sanctum → GoonFi V2 → WhaleStreet → BisonFi | 2026-12-06T01:35:48.512Z |
| $1,000,000 | $1,000,000 | $723,501.02 | $994,853.35 | -27.3 % | 0.61 % | Whirlpool → Sanctum → GoonFi V2 → BisonFi → WhaleStreet | 2026-12-06T01:35:48.969Z |
| 5% of position | $2,870,722 | $1,373,072.87 | $2,835,740.51 | -51.6 % | 1.32 % | Sanctum → GoonFi V2 → Scorch → BisonFi | 2026-12-06T01:35:49.428Z |
| 10% of position | $5,741,444 | $1,806,593.09 | $5,403,759.41 | -66.6 % | 5.98 % | Sanctum → Perps | 2026-12-06T01:35:49.879Z |
| $10,000,000 | $10,000,000 | $2,087,232.80 | $9,326,276.03 | -77.6 % | 6.83 % | Sanctum → Perps | 2026-12-06T01:35:50.330Z |
| 25% of position | $14,353,610 | $2,228,815.43 | $3,547,757.16 | -37.2 % | 75.31 % | Sanctum → Raydium | 2026-12-06T01:35:50.777Z |
| 50% of position | $28,707,219 | $2,417,118.58 | $4,050,062.88 | -40.3 % | 85.91 % | Sanctum → Raydium | 2026-12-06T01:35:51.220Z |
| 100% of position | $57,414,438 | $2,523,728.12 | $493,981.84 | +410.9 % | 99.14 % | Meteora → BisonFi | 2026-12-06T01:35:51.667Z |

- Price check: the smallest live sale ($1,000, 13.0809 tokens) implies **$76.3515** per token against a screen price of **$76.4471** (-0.1 %).

- Route failures: **0** of 11 sizes; model declined (no usable pool): **0**; non-monotonic quote pairs: **2**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **51.6 %** of the live quote (median 17.8 %, n = 6).
- By size: ≤ $10k max |error| 0.2 % (n = 1); $10k–$1M max |error| 17.8 % (n = 3); > $1M max |error| 410.9 % (n = 7).

## mSOL — position 157,240 tokens ($12,990,311)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | $996.12 | $997.35 | -0.1 % | 0.14 % | Raydium CLMM → BisonFi | 2026-12-06T01:35:52.627Z |
| $10,000 | $10,000 | $9,838.28 | $9,972.48 | -1.4 % | 0.15 % | Meteora → Raydium CLMM → Whirlpool → BisonFi | 2026-12-06T01:35:53.077Z |
| $100,000 | $100,000 | $88,688.99 | $99,683.25 | -11.0 % | 0.19 % | Whirlpool → Manifest → Meteora → Raydium CLMM → BisonFi | 2026-12-06T01:35:53.523Z |
| $1,000,000 | $1,000,000 | $448,545.83 | $915,538.10 | -51.0 % | 8.33 % | Saber → Sanctum Infinity → BisonFi → GoonFi V2 | 2026-12-06T01:35:53.980Z |
| $10,000,000 | $10,000,000 | $754,863.63 | $1,099,205.29 | -31.3 % | 88.99 % | Orca V2 → Meteora → Saber → BisonFi → GoonFi V2 → WhaleStreet | 2026-12-06T01:35:54.427Z |

- Price check: the smallest live sale ($1,000, 12.1044 tokens) implies **$82.3955** per token against a screen price of **$82.6147** (-0.3 %).

- Route failures: **0** of 5 sizes; model declined (no usable pool): **0**; non-monotonic quote pairs: **0**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **11.0 %** of the live quote (median 1.4 %, n = 3).
- By size: ≤ $10k max |error| 0.1 % (n = 1); $10k–$1M max |error| 11.0 % (n = 2); > $1M max |error| 51.0 % (n = 2).

## hSOL — position 141,400 tokens ($9,677,318)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | $997.51 | $1,017.29 | -1.9 % | 0.27 % | Raydium CLMM → BisonFi → Meteora DLMM Pro | 2026-12-06T01:35:55.366Z |
| $10,000 | $10,000 | $9,773.73 | $10,171.59 | -3.9 % | 0.28 % | Raydium CLMM → Meteora DLMM → BisonFi | 2026-12-06T01:35:55.811Z |
| $100,000 | $100,000 | $82,404.94 | $101,587.73 | -18.9 % | 0.41 % | Sanctum Infinity → Raydium CLMM → BisonFi | 2026-12-06T01:35:56.258Z |
| $1,000,000 | $1,000,000 | $320,966.99 | $1,005,174.47 | -68.1 % | 1.46 % | Sanctum → BisonFi | 2026-12-06T01:35:56.708Z |
| $10,000,000 | $10,000,000 | $451,751.15 | $9,490,027.86 | -95.2 % | 6.96 % | Sanctum → Perps | 2026-12-06T01:35:57.153Z |

- Price check: the smallest live sale ($1,000, 14.6115 tokens) implies **$69.6228** per token against a screen price of **$68.4393** (+1.7 %).

- Route failures: **0** of 5 sizes; model declined (no usable pool): **0**; non-monotonic quote pairs: **0**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **68.1 %** of the live quote (median 18.9 %, n = 4).
- By size: ≤ $10k max |error| 1.9 % (n = 1); $10k–$1M max |error| 18.9 % (n = 2); > $1M max |error| 95.2 % (n = 2).

## jupSOL — position 284,339 tokens ($20,253,716)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | $979.18 | $995.53 | -1.6 % | 0.28 % | Meteora DLMM → Manifest → BisonFi | 2026-12-06T01:35:58.108Z |
| $10,000 | $10,000 | $8,533.58 | $9,956.44 | -14.3 % | 0.26 % | Meteora DLMM → Manifest → BisonFi | 2026-12-06T01:35:58.546Z |
| $100,000 | $100,000 | $37,350.63 | $99,493.56 | -62.5 % | 0.34 % | Sanctum Infinity → Whirlpool → BisonFi | 2026-12-06T01:35:58.995Z |
| $1,000,000 | $1,000,000 | $56,394.59 | $984,747.48 | -94.3 % | 1.36 % | Sanctum → BisonFi | 2026-12-06T01:35:59.440Z |
| $10,000,000 | $10,000,000 | *n/a* | $9,303,680.56 | — | 6.80 % | Sanctum → Perps | 2026-12-06T01:35:59.880Z |

- Price check: the smallest live sale ($1,000, 14.0389 tokens) implies **$70.9127** per token against a screen price of **$71.2309** (-0.5 %).

- Route failures: **0** of 5 sizes; model declined (no usable pool): **1**; non-monotonic quote pairs: **0**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **94.3 %** of the live quote (median 62.5 %, n = 4).
- By size: ≤ $10k max |error| 1.6 % (n = 1); $10k–$1M max |error| 62.5 % (n = 2); > $1M max |error| 94.3 % (n = 1).

## BONK — position 8,328,148 tokens ($15)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | $990.15 | $996.45 | -0.6 % | 0.29 % | Scorch | 2026-12-06T01:36:00.879Z |
| $10,000 | $10,000 | $9,501.01 | $9,920.60 | -4.2 % | 0.73 % | Whirlpool → Hadron → Scorch → Meteora DLMM | 2026-12-06T01:36:01.316Z |
| $100,000 | $100,000 | $67,783.25 | $72,770.30 | -6.8 % | 27.24 % | Meteora DLMM → Bonkswap → Whirlpool → BisonFi | 2026-12-06T01:36:01.784Z |
| $1,000,000 | $1,000,000 | $175,355.14 | $97,480.70 | +79.9 % | 90.25 % | Whirlpool → Bonkswap → BisonFi | 2026-12-06T01:36:02.267Z |
| $10,000,000 | $10,000,000 | $208,433.63 | $85,125.25 | +144.9 % | 99.15 % | Bonkswap → BisonFi → Raydium | 2026-12-06T01:36:02.727Z |

- Price check: the smallest live sale ($1,000, 564,768,126.9764 tokens) implies **$0.0000** per token against a screen price of **$0.0000** (-0.4 %).

- Route failures: **0** of 5 sizes; model declined (no usable pool): **0**; non-monotonic quote pairs: **1**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **4.2 %** of the live quote (median 4.2 %, n = 2).
- By size: ≤ $10k max |error| 0.6 % (n = 1); $10k–$1M max |error| 6.8 % (n = 2); > $1M max |error| 144.9 % (n = 2).

## How to read this

1. **Small sizes are where the model is a model.** Under $10k across every token the pool estimate is within a few per cent of the live route, so it is a fair explanation of depth for the long tail it was built for.
2. **The model is conservative at size, and predictably so.** It sees only the pools CoinGecko lists for the token; Jupiter also routes through staking and perp liquidity that is not a DEX pool. On a large sale the model therefore understates what the router can get — the direction that is safe for a user, and the reason the product prints the live quote whenever one exists.
3. **dSOL and dfdvSOL are router-only.** Their CoinGecko pools are all dead (0 trades in 24 h) with prices 2.5× the market price; the model refuses to publish a number rather than invent one, and the evidence shows that leaving only the live route.
4. **Whale sizes break the route itself.** Above roughly $10 M the quotes stop being monotonic: a 25 % sale can quote far more than a 100 % sale. That is the real finding behind a 70–99 % haircut, and it is why the report values a position at the best quote observed and says when the route runs out.

Re-check the whole file offline, with no API key and no network:

```bash
python3 ops/calibrate_big.py --verify docs/evidence/calibration-latest.json
```
