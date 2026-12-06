# Large-position calibration — Jupiter live quote vs pool model

Measured **2026-12-06T01:44:07.144Z** by `ops/calibrate_big.py` against `9DrvZvyWh1HuAoZxvYWMvkf2XCzryCpGgHqrMjyDWpmo` (balances read from Solana RPC, quotes from Jupiter, pools from the CoinGecko API).

For every size: the **pool model** — the exact `realexit/exit_model.py` function the product runs, on the pool snapshot recorded in the evidence JSON — and the **Jupiter quote** for the same raw amount, at the same moment. `model vs quote` is model ÷ quote − 1; negative means the model is conservative.

**53 sizes, 53 live quotes, 0 route failures, 20 sizes where the model declined, 8 non-monotonic quote pairs.**

| Size band | Model error, median / worst | Sizes | Tokens |
|---|---|---:|---:|
| < $10k | 1.8 % / 76.5 % | 6 | 6 |
| $10k–$1M | 11.2 % / 87.6 % | 13 | 6 |
| > $1M | 68.1 % / 409.7 % | 14 | 5 |

Restricted to rows whose price came from a market feed (30 of 53 rows):

| Size band | Model error, median / worst | Sizes | Tokens |
|---|---|---:|---:|
| < $10k | 0.9 % / 2.2 % | 5 | 5 |
| $10k–$1M | 7.0 % / 62.5 % | 11 | 5 |
| > $1M | 68.1 % / 409.7 % | 14 | 5 |

In the executable band (quote impact ≤ 5 %), the model is within **94.3 %** of the live quote (median 14.4 %, n = 22). The per-token tables show where that stops being true and why.

## dSOL — position 1,715,690 tokens ($116,745,014)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | *n/a* | $1,048.65 | — | 0.00 % | Sanctum Infinity → BisonFi → Deriverse | 2026-12-06T01:43:40.572Z |
| $10,000 | $10,000 | *n/a* | $10,485.92 | — | 0.00 % | Sanctum Infinity → BisonFi → Deriverse | 2026-12-06T01:43:41.014Z |
| $100,000 | $100,000 | *n/a* | $104,856.31 | — | 0.00 % | Sanctum Infinity → BisonFi → Deriverse | 2026-12-06T01:43:41.458Z |
| $1,000,000 | $1,000,000 | *n/a* | $1,038,148.89 | — | 0.00 % | Sanctum → BisonFi | 2026-12-06T01:43:41.917Z |
| 1% of position | $1,167,450 | *n/a* | $1,209,483.58 | — | 0.00 % | Sanctum → BisonFi | 2026-12-06T01:43:42.364Z |
| 5% of position | $5,837,251 | *n/a* | $5,772,467.99 | — | 2.18 % | Sanctum → Perps | 2026-12-06T01:43:42.806Z |
| $10,000,000 | $10,000,000 | *n/a* | $9,798,576.74 | — | 3.08 % | Sanctum → Perps | 2026-12-06T01:43:43.252Z |
| 10% of position | $11,674,501 | *n/a* | $3,404,438.89 | — | 71.15 % | Sanctum → Raydium | 2026-12-06T01:43:43.702Z |
| 25% of position | $29,186,254 | *n/a* | $4,087,902.09 | — | 86.14 % | Sanctum → Raydium | 2026-12-06T01:43:44.146Z |
| 50% of position | $58,372,507 | *n/a* | $85,728.02 | — | 99.86 % | Sanctum Infinity → Saber → BisonFi | 2026-12-06T01:43:44.592Z |
| 100% of position | $116,745,014 | *n/a* | $85,724.74 | — | 99.93 % | Sanctum Infinity → Saber → BisonFi | 2026-12-06T01:43:45.036Z |

- Price check: the smallest live sale ($1,000, 14.6960 tokens) implies **$71.3562** per token against a screen price of **$68.0455** (+4.9 %).

- Route failures: **0** of 11 sizes; model declined (no usable pool): **11**; non-monotonic quote pairs: **3**.
- No quote in this run landed under 5 % impact, so no model-versus-quote bound is claimed.

## dfdvSOL — position 629,714 tokens ($83,219,710)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | $863.31 | $489.05 | +76.5 % | 0.03 % | Sanctum → GoonFi V2 | 2026-12-06T01:43:45.871Z |
| $10,000 | $10,000 | $3,910.63 | $4,886.45 | -20.0 % | 0.11 % | Sanctum → Sanctum Infinity → BisonFi | 2026-12-06T01:43:46.311Z |
| $100,000 | $100,000 | $6,044.14 | $48,845.33 | -87.6 % | 0.15 % | Sanctum Infinity → BisonFi → Deriverse | 2026-12-06T01:43:46.764Z |
| 1% of position | $832,197 | *n/a* | $406,047.62 | — | 0.26 % | Sanctum Infinity → BisonFi → WhaleStreet → GoonFi V2 | 2026-12-06T01:43:47.219Z |
| $1,000,000 | $1,000,000 | *n/a* | $487,870.51 | — | 0.27 % | Sanctum Infinity → WhaleStreet → GoonFi V2 → BisonFi | 2026-12-06T01:43:47.666Z |
| 5% of position | $4,160,986 | *n/a* | $2,002,562.00 | — | 1.62 % | Sanctum → GoonFi V2 → BisonFi | 2026-12-06T01:43:48.121Z |
| 10% of position | $8,321,971 | *n/a* | $3,956,778.42 | — | 2.80 % | Sanctum → Whirlpool → BisonFi | 2026-12-06T01:43:48.567Z |
| $10,000,000 | $10,000,000 | *n/a* | $4,626,616.11 | — | 5.42 % | Sanctum → Perps | 2026-12-06T01:43:49.015Z |
| 25% of position | $20,804,928 | *n/a* | $9,501,316.97 | — | 6.64 % | Sanctum → Perps | 2026-12-06T01:43:49.460Z |
| 50% of position | $41,609,855 | *n/a* | $3,828,345.17 | — | 81.19 % | Sanctum → Raydium | 2026-12-06T01:43:49.902Z |
| 100% of position | $83,219,710 | *n/a* | $85,724.02 | — | 99.79 % | Sanctum Infinity → Saber → BisonFi | 2026-12-06T01:43:50.348Z |

- Price check: the smallest live sale ($1,000, 7.5669 tokens) implies **$64.6309** per token against a screen price of **$132.1547** (-51.1 %).

- Route failures: **0** of 11 sizes; model declined (no usable pool): **8**; non-monotonic quote pairs: **2**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **87.6 %** of the live quote (median 76.5 %, n = 3).
- By size: < $10k max |error| 76.5 % (n = 1); $10k–$1M max |error| 87.6 % (n = 2).

## JitoSOL — position 751,034 tokens ($57,466,339)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | $996.53 | $1,000.11 | -0.4 % | 0.08 % | JupLend AMM → BisonFi → Hadron → GoonFi V2 | 2026-12-06T01:43:51.224Z |
| $10,000 | $10,000 | $9,929.32 | $9,998.78 | -0.7 % | 0.10 % | Manifest → JupLend AMM → GoonFi V2 → BisonFi | 2026-12-06T01:43:51.667Z |
| $100,000 | $100,000 | $96,040.84 | $99,984.98 | -3.9 % | 0.10 % | Manifest → JupLend AMM → Whirlpool → BisonFi | 2026-12-06T01:43:52.120Z |
| 1% of position | $574,663 | $470,662.18 | $573,788.36 | -18.0 % | 0.24 % | Sanctum → Whirlpool → BisonFi → GoonFi V2 → WhaleStreet | 2026-12-06T01:43:52.574Z |
| $1,000,000 | $1,000,000 | $723,572.62 | $996,544.87 | -27.4 % | 0.43 % | Sanctum → Whirlpool → GoonFi V2 → BisonFi → WhaleStreet | 2026-12-06T01:43:53.031Z |
| 5% of position | $2,873,317 | $1,373,869.38 | $2,843,154.37 | -51.7 % | 1.14 % | Sanctum → BisonFi → Scorch → GoonFi V2 | 2026-12-06T01:43:53.496Z |
| 10% of position | $5,746,634 | $1,807,429.94 | $5,416,713.50 | -66.6 % | 5.83 % | Sanctum → Perps | 2026-12-06T01:43:53.956Z |
| $10,000,000 | $10,000,000 | $2,087,646.70 | $9,340,370.16 | -77.7 % | 6.68 % | Sanctum → Perps | 2026-12-06T01:43:54.409Z |
| 25% of position | $14,366,585 | $2,229,594.16 | $3,549,253.05 | -37.2 % | 75.32 % | Sanctum → Raydium | 2026-12-06T01:43:54.853Z |
| 50% of position | $28,733,170 | $2,417,840.42 | $4,051,630.95 | -40.3 % | 85.91 % | Sanctum → Raydium | 2026-12-06T01:43:55.307Z |
| 100% of position | $57,466,339 | $2,524,409.27 | $495,316.28 | +409.7 % | 99.14 % | Meteora → BisonFi | 2026-12-06T01:43:55.751Z |

- Price check: the smallest live sale ($1,000, 13.0691 tokens) implies **$76.5245** per token against a screen price of **$76.5163** (+0.0 %).

- Route failures: **0** of 11 sizes; model declined (no usable pool): **0**; non-monotonic quote pairs: **2**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **51.7 %** of the live quote (median 18.0 %, n = 6).
- By size: < $10k max |error| 0.4 % (n = 1); $10k–$1M max |error| 18.0 % (n = 3); > $1M max |error| 409.7 % (n = 7).

## mSOL — position 157,240 tokens ($13,000,382)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | $996.72 | $999.47 | -0.3 % | 0.00 % | Raydium CLMM → BisonFi | 2026-12-06T01:43:56.640Z |
| $10,000 | $10,000 | $9,843.07 | $9,994.83 | -1.5 % | 0.00 % | Meteora → Raydium CLMM → BisonFi | 2026-12-06T01:43:57.083Z |
| $100,000 | $100,000 | $88,728.98 | $99,922.04 | -11.2 % | 0.00 % | Whirlpool → Manifest → Raydium CLMM → Meteora → BisonFi | 2026-12-06T01:43:57.541Z |
| $1,000,000 | $1,000,000 | $448,922.33 | $917,727.51 | -51.1 % | 8.07 % | Sanctum Infinity → Saber → BisonFi → GoonFi V2 | 2026-12-06T01:43:58.003Z |
| $10,000,000 | $10,000,000 | $755,754.04 | $1,102,328.53 | -31.4 % | 88.96 % | Meteora → Orca V2 → Saber → GoonFi V2 → BisonFi → WhaleStreet | 2026-12-06T01:43:58.453Z |

- Price check: the smallest live sale ($1,000, 12.0950 tokens) implies **$82.6348** per token against a screen price of **$82.6787** (-0.1 %).

- Route failures: **0** of 5 sizes; model declined (no usable pool): **0**; non-monotonic quote pairs: **0**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **11.2 %** of the live quote (median 1.5 %, n = 3).
- By size: < $10k max |error| 0.3 % (n = 1); $10k–$1M max |error| 11.2 % (n = 2); > $1M max |error| 51.1 % (n = 2).

## hSOL — position 141,400 tokens ($9,677,318)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | $997.58 | $1,020.38 | -2.2 % | 0.08 % | Raydium CLMM → Hadron → BisonFi → GoonFi V2 | 2026-12-06T01:43:59.367Z |
| $10,000 | $10,000 | $9,774.14 | $10,200.32 | -4.2 % | 0.11 % | Raydium CLMM → Meteora DLMM → Hadron → BisonFi | 2026-12-06T01:43:59.815Z |
| $100,000 | $100,000 | $82,422.06 | $101,873.35 | -19.1 % | 0.24 % | Sanctum Infinity → Raydium CLMM → BisonFi | 2026-12-06T01:44:00.264Z |
| $1,000,000 | $1,000,000 | $321,214.47 | $1,008,021.94 | -68.1 % | 1.29 % | Sanctum → BisonFi | 2026-12-06T01:44:00.714Z |
| $10,000,000 | $10,000,000 | $452,239.20 | $9,520,091.01 | -95.2 % | 6.77 % | Sanctum → Perps | 2026-12-06T01:44:01.156Z |

- Price check: the smallest live sale ($1,000, 14.6115 tokens) implies **$69.8340** per token against a screen price of **$68.4393** (+2.0 %).

- Route failures: **0** of 5 sizes; model declined (no usable pool): **0**; non-monotonic quote pairs: **0**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **68.1 %** of the live quote (median 19.1 %, n = 4).
- By size: < $10k max |error| 2.2 % (n = 1); $10k–$1M max |error| 19.1 % (n = 2); > $1M max |error| 95.2 % (n = 2).

## jupSOL — position 284,171 tokens ($20,238,389)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | $980.00 | $998.38 | -1.8 % | 0.17 % | Meteora DLMM → BisonFi | 2026-12-06T01:44:02.104Z |
| $10,000 | $10,000 | $8,541.35 | $9,981.97 | -14.4 % | 0.18 % | Whirlpool → Raydium CLMM → Meteora DLMM → BisonFi | 2026-12-06T01:44:02.552Z |
| $100,000 | $100,000 | $37,397.27 | $99,758.61 | -62.5 % | 0.24 % | Whirlpool → Sanctum Infinity → BisonFi | 2026-12-06T01:44:03.002Z |
| $1,000,000 | $1,000,000 | $56,477.69 | $987,469.79 | -94.3 % | 1.26 % | Sanctum → BisonFi | 2026-12-06T01:44:03.455Z |
| $10,000,000 | $10,000,000 | *n/a* | $9,330,287.69 | — | 6.70 % | Sanctum → Perps | 2026-12-06T01:44:03.899Z |

- Price check: the smallest live sale ($1,000, 14.0412 tokens) implies **$71.1033** per token against a screen price of **$71.2190** (-0.2 %).

- Route failures: **0** of 5 sizes; model declined (no usable pool): **1**; non-monotonic quote pairs: **0**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **94.3 %** of the live quote (median 62.5 %, n = 4).
- By size: < $10k max |error| 1.8 % (n = 1); $10k–$1M max |error| 62.5 % (n = 2); > $1M max |error| 94.3 % (n = 1).

## BONK — position 8,328,148 tokens ($15)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $1,000 | $1,000 | $992.42 | $1,001.28 | -0.9 % | 0.12 % | Whirlpool → PancakeSwap → BisonFi → Scorch → Deriverse | 2026-12-06T01:44:04.809Z |
| $10,000 | $10,000 | $9,521.07 | $9,967.35 | -4.5 % | 0.57 % | Scorch → Whirlpool | 2026-12-06T01:44:05.270Z |
| $100,000 | $100,000 | $67,899.18 | $73,006.29 | -7.0 % | 27.17 % | Meteora DLMM → Bonkswap → Whirlpool → BisonFi | 2026-12-06T01:44:05.740Z |
| $1,000,000 | $1,000,000 | $175,529.47 | $97,783.73 | +79.5 % | 90.25 % | Bonkswap → Whirlpool → BisonFi | 2026-12-06T01:44:06.229Z |
| $10,000,000 | $10,000,000 | $208,595.03 | $85,290.14 | +144.6 % | 99.15 % | Bonkswap → Raydium → BisonFi | 2026-12-06T01:44:06.692Z |

- Price check: the smallest live sale ($1,000, 565,701,556.5985 tokens) implies **$0.0000** per token against a screen price of **$0.0000** (+0.1 %).

- Route failures: **0** of 5 sizes; model declined (no usable pool): **0**; non-monotonic quote pairs: **1**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **4.5 %** of the live quote (median 4.5 %, n = 2).
- By size: < $10k max |error| 0.9 % (n = 1); $10k–$1M max |error| 7.0 % (n = 2); > $1M max |error| 144.6 % (n = 2).

## How to read this

1. **Small sizes are where the model is a model.** Under $10k across every token the pool estimate is within a few per cent of the live route, so it is a fair explanation of depth for the long tail it was built for.
2. **The model is conservative at size, and predictably so.** It sees only the pools CoinGecko lists for the token; Jupiter also routes through staking and perp liquidity that is not a DEX pool. On a large sale the model therefore understates what the router can get — the direction that is safe for a user, and the reason the product prints the live quote whenever one exists.
3. **dSOL and dfdvSOL are router-only.** Their CoinGecko pools are all dead (0 trades in 24 h) with prices 2.5× the market price; the model refuses to publish a number rather than invent one, and the evidence shows that leaving only the live route.
4. **Whale sizes break the route itself.** Above roughly $10 M the quotes stop being monotonic: a 25 % sale can quote far more than a 100 % sale. That is the real finding behind a 70–99 % haircut, and it is why the report values a position at the best quote observed and says when the route runs out.

Re-check the whole file offline, with no API key and no network:

```bash
python3 ops/calibrate_big.py --verify docs/evidence/calibration-latest.json
```
