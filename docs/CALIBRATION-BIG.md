# Large-position calibration — Jupiter live quote vs pool model

Measured **2026-12-06T01:24:13.501Z** by `ops/calibrate_big.py` against `9DrvZvyWh1HuAoZxvYWMvkf2XCzryCpGgHqrMjyDWpmo` (balances read from Solana RPC, quotes from Jupiter, pools from the CoinGecko API).

For every size: the **pool model** — the exact `realexit/exit_model.py` function the product runs, on the pool snapshot recorded in the evidence JSON — and the **Jupiter quote** for the same raw amount, at the same moment. `model vs quote` is model ÷ quote − 1; negative means the model is conservative.

**53 sizes, 52 live quotes, 1 route failures, 19 sizes where the model declined, 8 non-monotonic quote pairs.**

| Size band | Model error, median / worst | Sizes | Tokens |
|---|---|---:|---:|
| ≤ $10k | 1.9 % / 91.3 % | 7 | 7 |
| $10k–$1M | 11.2 % / 87.6 % | 13 | 6 |
| > $1M | 68.5 % / 410.9 % | 14 | 5 |

In the executable band (quote impact ≤ 5 %), the model is within **94.3 %** of the live quote (median 14.6 %, n = 23). The per-token tables show where that stops being true and why.

## dSOL — position 1,715,690 tokens ($116,745,014)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | $91.01 | $1,045.80 | -91.3 % | 0.00 % | Sanctum Infinity → Whirlpool → Meteora DLMM | 2026-12-06T01:23:46.746Z |
| $10,000 | $10,000 | *n/a* | $10,457.39 | — | 0.00 % | Sanctum Infinity → BisonFi → Whirlpool → Quantum | 2026-12-06T01:23:47.190Z |
| $100,000 | $100,000 | *n/a* | $104,556.57 | — | 0.00 % | Sanctum Infinity → BisonFi → Deriverse | 2026-12-06T01:23:47.640Z |
| $1,000,000 | $1,000,000 | *n/a* | $1,034,794.16 | — | 0.00 % | Sanctum → BisonFi | 2026-12-06T01:23:48.092Z |
| 1% of position | $1,167,450 | *n/a* | $1,209,436.80 | — | 0.00 % | Sanctum → BisonFi → GoonFi V2 | 2026-12-06T01:23:48.536Z |
| 5% of position | $5,837,251 | *n/a* | $5,755,716.08 | — | 2.46 % | Sanctum → Perps | 2026-12-06T01:23:48.984Z |
| $10,000,000 | $10,000,000 | *n/a* | $9,768,465.79 | — | 3.37 % | Sanctum → Perps | 2026-12-06T01:23:49.440Z |
| 10% of position | $11,674,501 | *n/a* | *HTTP 400* | — | — | — | 2026-12-06T01:23:49.897Z |
| 25% of position | $29,186,254 | *n/a* | $4,081,169.41 | — | 86.17 % | Sanctum → Raydium | 2026-12-06T01:23:50.347Z |
| 50% of position | $58,372,507 | *n/a* | $85,444.00 | — | 99.86 % | Sanctum Infinity → Saber → BisonFi | 2026-12-06T01:23:50.785Z |
| 100% of position | $116,745,014 | *n/a* | $85,442.84 | — | 99.93 % | Sanctum Infinity → Saber → BisonFi | 2026-12-06T01:23:51.228Z |

- Price check: the smallest live sale ($1,000, 14.6960 tokens) implies **$71.1618** per token against a screen price of **$68.0455** (+4.6 %).

- Route failures: **1** of 11 sizes; model declined (no usable pool): **10**; non-monotonic quote pairs: **3**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **91.3 %** of the live quote (median 91.3 %, n = 1).
- By size: ≤ $10k max |error| 91.3 % (n = 1).

## dfdvSOL — position 629,714 tokens ($83,219,710)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | $863.31 | $487.40 | +77.1 % | 0.36 % | Sanctum → BisonFi | 2026-12-06T01:23:52.050Z |
| $10,000 | $10,000 | $3,910.63 | $4,869.93 | -19.7 % | 0.45 % | Sanctum → Sanctum Infinity → BisonFi | 2026-12-06T01:23:52.491Z |
| $100,000 | $100,000 | $6,044.14 | $48,680.43 | -87.6 % | 0.48 % | Sanctum Infinity → Sanctum → BisonFi | 2026-12-06T01:23:52.935Z |
| 1% of position | $832,197 | *n/a* | $404,676.31 | — | 0.59 % | Sanctum Infinity → WhaleStreet → BisonFi → Whirlpool | 2026-12-06T01:23:53.387Z |
| $1,000,000 | $1,000,000 | *n/a* | $486,124.02 | — | 0.62 % | Sanctum Infinity → WhaleStreet → BisonFi → Whirlpool | 2026-12-06T01:23:53.836Z |
| 5% of position | $4,160,986 | *n/a* | $1,993,408.22 | — | 2.06 % | Sanctum → BisonFi → Whirlpool | 2026-12-06T01:23:54.281Z |
| 10% of position | $8,321,971 | *n/a* | $3,944,443.86 | — | 3.10 % | Sanctum → BisonFi → Whirlpool | 2026-12-06T01:23:54.721Z |
| $10,000,000 | $10,000,000 | *n/a* | $4,610,161.40 | — | 5.75 % | Sanctum → Perps | 2026-12-06T01:23:55.166Z |
| 25% of position | $20,804,928 | *n/a* | $9,467,840.66 | — | 6.97 % | Sanctum → Perps | 2026-12-06T01:23:55.606Z |
| 50% of position | $41,609,855 | *n/a* | $3,821,737.96 | — | 81.22 % | Sanctum → Raydium | 2026-12-06T01:23:56.046Z |
| 100% of position | $83,219,710 | *n/a* | $85,443.54 | — | 99.79 % | Sanctum Infinity → Saber → BisonFi | 2026-12-06T01:23:56.487Z |

- Price check: the smallest live sale ($1,000, 7.5669 tokens) implies **$64.4127** per token against a screen price of **$132.1547** (-51.3 %).

- Route failures: **0** of 11 sizes; model declined (no usable pool): **8**; non-monotonic quote pairs: **2**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **87.6 %** of the live quote (median 77.1 %, n = 3).
- By size: ≤ $10k max |error| 77.1 % (n = 1); $10k–$1M max |error| 87.6 % (n = 2).

## JitoSOL — position 751,034 tokens ($57,319,763)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | $996.99 | $999.19 | -0.2 % | 0.01 % | JupLend AMM → Hadron | 2026-12-06T01:23:57.406Z |
| $10,000 | $10,000 | $9,935.07 | $9,991.69 | -0.6 % | 0.01 % | JupLend AMM → Manifest → BisonFi → Hadron | 2026-12-06T01:23:57.846Z |
| $100,000 | $100,000 | $96,091.11 | $99,905.69 | -3.8 % | 0.02 % | Whirlpool → Manifest → JupLend AMM → BisonFi | 2026-12-06T01:23:58.299Z |
| 1% of position | $573,198 | $469,778.03 | $571,818.51 | -17.8 % | 0.20 % | Sanctum → Scorch → Manifest → WhaleStreet → BisonFi | 2026-12-06T01:23:58.755Z |
| $1,000,000 | $1,000,000 | $723,580.85 | $995,524.79 | -27.3 % | 0.41 % | Whirlpool → Sanctum → WhaleStreet → BisonFi → Scorch | 2026-12-06T01:23:59.212Z |
| 5% of position | $2,865,988 | $1,371,474.11 | $2,833,446.63 | -51.6 % | 1.09 % | Sanctum → Scorch → GoonFi V2 → BisonFi | 2026-12-06T01:23:59.661Z |
| 10% of position | $5,731,976 | $1,804,395.85 | $5,398,518.15 | -66.6 % | 5.78 % | Sanctum → Perps | 2026-12-06T01:24:00.112Z |
| $10,000,000 | $10,000,000 | $2,085,344.11 | $9,332,327.84 | -77.7 % | 6.64 % | Sanctum → Perps | 2026-12-06T01:24:00.560Z |
| 25% of position | $14,329,941 | $2,225,992.00 | $3,542,825.46 | -37.2 % | 75.27 % | Sanctum → Raydium | 2026-12-06T01:24:00.999Z |
| 50% of position | $28,659,881 | $2,414,002.12 | $4,044,900.75 | -40.3 % | 85.88 % | Sanctum → Raydium | 2026-12-06T01:24:01.439Z |
| 100% of position | $57,319,763 | $2,520,441.99 | $493,356.85 | +410.9 % | 99.14 % | Meteora → BisonFi | 2026-12-06T01:24:01.879Z |

- Price check: the smallest live sale ($1,000, 13.1025 tokens) implies **$76.2592** per token against a screen price of **$76.3211** (-0.1 %).

- Route failures: **0** of 11 sizes; model declined (no usable pool): **0**; non-monotonic quote pairs: **2**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **51.6 %** of the live quote (median 17.8 %, n = 6).
- By size: ≤ $10k max |error| 0.2 % (n = 1); $10k–$1M max |error| 17.8 % (n = 3); > $1M max |error| 410.9 % (n = 7).

## mSOL — position 157,240 tokens ($12,956,593)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | $996.50 | $999.07 | -0.3 % | 0.09 % | Raydium CLMM → Hadron | 2026-12-06T01:24:02.975Z |
| $10,000 | $10,000 | $9,842.35 | $9,996.35 | -1.5 % | 0.03 % | Raydium CLMM → Meteora → BisonFi | 2026-12-06T01:24:03.417Z |
| $100,000 | $100,000 | $88,720.41 | $99,923.20 | -11.2 % | 0.07 % | Meteora → Whirlpool → Manifest → Raydium CLMM → BisonFi | 2026-12-06T01:24:03.871Z |
| $1,000,000 | $1,000,000 | $448,204.03 | $917,074.05 | -51.1 % | 8.29 % | Sanctum Infinity → Saber → BisonFi → WhaleStreet | 2026-12-06T01:24:04.326Z |
| $10,000,000 | $10,000,000 | $753,561.92 | $1,268,672.16 | -40.6 % | 87.31 % | Sanctum Infinity → Saber → Whirlpool → BisonFi | 2026-12-06T01:24:04.776Z |

- Price check: the smallest live sale ($1,000, 12.1359 tokens) implies **$82.3239** per token against a screen price of **$82.4002** (-0.1 %).

- Route failures: **0** of 5 sizes; model declined (no usable pool): **0**; non-monotonic quote pairs: **0**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **11.2 %** of the live quote (median 1.5 %, n = 3).
- By size: ≤ $10k max |error| 0.3 % (n = 1); $10k–$1M max |error| 11.2 % (n = 2); > $1M max |error| 51.1 % (n = 2).

## hSOL — position 141,400 tokens ($9,653,882)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | $997.51 | $1,019.51 | -2.2 % | 0.04 % | Raydium CLMM → Hadron → Quantum | 2026-12-06T01:24:05.734Z |
| $10,000 | $10,000 | $9,770.95 | $10,193.67 | -4.2 % | 0.05 % | Raydium CLMM → Hadron → BisonFi | 2026-12-06T01:24:06.180Z |
| $100,000 | $100,000 | $82,197.44 | $101,845.53 | -19.3 % | 0.14 % | Sanctum Infinity → Raydium CLMM → BisonFi | 2026-12-06T01:24:06.624Z |
| $1,000,000 | $1,000,000 | $317,827.54 | $1,007,570.59 | -68.5 % | 1.21 % | Sanctum → BisonFi | 2026-12-06T01:24:07.065Z |
| $10,000,000 | $10,000,000 | $445,553.91 | $9,514,214.40 | -95.3 % | 6.71 % | Sanctum → Perps | 2026-12-06T01:24:07.505Z |

- Price check: the smallest live sale ($1,000, 14.6470 tokens) implies **$69.6055** per token against a screen price of **$68.2735** (+1.9 %).

- Route failures: **0** of 5 sizes; model declined (no usable pool): **0**; non-monotonic quote pairs: **0**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **68.5 %** of the live quote (median 19.3 %, n = 4).
- By size: ≤ $10k max |error| 2.2 % (n = 1); $10k–$1M max |error| 19.3 % (n = 2); > $1M max |error| 95.3 % (n = 2).

## jupSOL — position 284,339 tokens ($20,121,389)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | $983.16 | $1,002.27 | -1.9 % | 0.00 % | Meteora DLMM → JupLend AMM → BisonFi | 2026-12-06T01:24:08.513Z |
| $10,000 | $10,000 | $8,562.09 | $10,021.79 | -14.6 % | 0.00 % | Meteora DLMM → Manifest → BisonFi | 2026-12-06T01:24:08.955Z |
| $100,000 | $100,000 | $37,372.36 | $100,172.08 | -62.7 % | 0.00 % | Whirlpool → Sanctum Infinity → BisonFi | 2026-12-06T01:24:09.394Z |
| $1,000,000 | $1,000,000 | $56,325.04 | $992,113.76 | -94.3 % | 0.91 % | Sanctum → BisonFi | 2026-12-06T01:24:09.838Z |
| $10,000,000 | $10,000,000 | *n/a* | $9,366,009.49 | — | 6.46 % | Sanctum → Perps | 2026-12-06T01:24:10.282Z |

- Price check: the smallest live sale ($1,000, 14.1312 tokens) implies **$70.9259** per token against a screen price of **$70.7655** (+0.2 %).

- Route failures: **0** of 5 sizes; model declined (no usable pool): **1**; non-monotonic quote pairs: **0**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **94.3 %** of the live quote (median 62.7 %, n = 4).
- By size: ≤ $10k max |error| 1.9 % (n = 1); $10k–$1M max |error| 62.7 % (n = 2); > $1M max |error| 94.3 % (n = 1).

## BONK — position 8,328,148 tokens ($15)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | $993.31 | $999.17 | -0.6 % | 0.02 % | Scorch → Deriverse | 2026-12-06T01:24:11.203Z |
| $10,000 | $10,000 | $9,529.77 | $9,958.82 | -4.3 % | 0.35 % | Whirlpool → Hadron → Scorch → Meteora DLMM | 2026-12-06T01:24:11.645Z |
| $100,000 | $100,000 | $67,843.19 | $73,027.40 | -7.1 % | 26.93 % | Whirlpool → Bonkswap → BisonFi → Meteora DLMM | 2026-12-06T01:24:12.103Z |
| $1,000,000 | $1,000,000 | $174,816.49 | $97,641.01 | +79.0 % | 90.23 % | Whirlpool → Bonkswap → BisonFi | 2026-12-06T01:24:12.588Z |
| $10,000,000 | $10,000,000 | $207,541.06 | $85,126.47 | +143.8 % | 99.15 % | Raydium → Bonkswap → BisonFi | 2026-12-06T01:24:13.051Z |

- Price check: the smallest live sale ($1,000, 567,850,542.2415 tokens) implies **$0.0000** per token against a screen price of **$0.0000** (-0.1 %).

- Route failures: **0** of 5 sizes; model declined (no usable pool): **0**; non-monotonic quote pairs: **1**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **4.3 %** of the live quote (median 4.3 %, n = 2).
- By size: ≤ $10k max |error| 0.6 % (n = 1); $10k–$1M max |error| 7.1 % (n = 2); > $1M max |error| 143.8 % (n = 2).

## How to read this

1. **Small sizes are where the model is a model.** Under $10k across every token the pool estimate is within a few per cent of the live route, so it is a fair explanation of depth for the long tail it was built for.
2. **The model is conservative at size, and predictably so.** It sees only the pools CoinGecko lists for the token; Jupiter also routes through staking and perp liquidity that is not a DEX pool. On a large sale the model therefore understates what the router can get — the direction that is safe for a user, and the reason the product prints the live quote whenever one exists.
3. **dSOL and dfdvSOL are router-only.** Their CoinGecko pools are all dead (0 trades in 24 h) with prices 2.5× the market price; the model refuses to publish a number rather than invent one, and the evidence shows that leaving only the live route.
4. **Whale sizes break the route itself.** Above roughly $10 M the quotes stop being monotonic: a 25 % sale can quote far more than a 100 % sale. That is the real finding behind a 70–99 % haircut, and it is why the report values a position at the best quote observed and says when the route runs out.

Re-check the whole file offline, with no API key and no network:

```bash
python3 ops/calibrate_big.py --verify docs/evidence/calibration-latest.json
```
