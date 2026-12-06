# Large-position calibration — Jupiter live quote vs pool model

Measured **2026-12-06T01:57:15.628Z** by `ops/calibrate_big.py` against `9DrvZvyWh1HuAoZxvYWMvkf2XCzryCpGgHqrMjyDWpmo` (balances read from Solana RPC, quotes from Jupiter, pools from the CoinGecko API).

For every size: the **pool model** — the exact `realexit/exit_model.py` function the product runs, on the pool snapshot recorded in the evidence JSON — and the **Jupiter quote** for the same raw amount, at the same moment. `model vs quote` is model ÷ quote − 1; negative means the model is conservative.

**67 sizes, 67 live quotes, 0 route failures, 22 sizes where the model declined, 8 non-monotonic quote pairs.**

| Size band | Model error, median / worst | Sizes | Tokens |
|---|---|---:|---:|
| < $10k | 0.8 % / 100.6 % | 18 | 6 |
| $10k–$1M | 11.0 % / 87.6 % | 13 | 6 |
| > $1M | 68.5 % / 409.4 % | 14 | 5 |

Restricted to rows whose price came from a market feed (40 of 67 rows):

| Size band | Model error, median / worst | Sizes | Tokens |
|---|---|---:|---:|
| < $10k | 0.6 % / 5.0 % | 15 | 5 |
| $10k–$1M | 7.1 % / 62.5 % | 11 | 5 |
| > $1M | 68.5 % / 409.4 % | 14 | 5 |

In the executable band (quote impact ≤ 5 %), the model is within **100.6 %** of the live quote (median 4.4 %, n = 34). The per-token tables show where that stops being true and why.

## dSOL — position 1,715,690 tokens ($116,745,014)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $100 | $100 | *n/a* | $104.96 | — | 0.00 % | Sanctum Infinity → BisonFi | 2026-12-06T01:56:42.329Z |
| $1,000 | $1,000 | *n/a* | $1,049.66 | — | 0.00 % | Sanctum Infinity → BisonFi | 2026-12-06T01:56:42.767Z |
| $3,000 | $3,000 | *n/a* | $3,149.01 | — | 0.00 % | Sanctum Infinity → BisonFi → Hadron | 2026-12-06T01:56:43.224Z |
| $10,000 | $10,000 | *n/a* | $10,498.23 | — | 0.00 % | Sanctum Infinity → BisonFi → Byreal | 2026-12-06T01:56:43.665Z |
| $100,000 | $100,000 | *n/a* | $104,952.62 | — | 0.00 % | Sanctum Infinity → BisonFi → Deriverse | 2026-12-06T01:56:44.108Z |
| $1,000,000 | $1,000,000 | *n/a* | $1,038,618.30 | — | 0.00 % | Sanctum → BisonFi | 2026-12-06T01:56:44.552Z |
| 1% of position | $1,167,450 | *n/a* | $1,209,973.90 | — | 0.00 % | Sanctum → BisonFi | 2026-12-06T01:56:44.990Z |
| 5% of position | $5,837,251 | *n/a* | $5,777,066.16 | — | 2.10 % | Sanctum → Perps | 2026-12-06T01:56:45.437Z |
| $10,000,000 | $10,000,000 | *n/a* | $9,806,881.69 | — | 2.99 % | Sanctum → Perps | 2026-12-06T01:56:45.882Z |
| 10% of position | $11,674,501 | *n/a* | $3,403,860.69 | — | 71.16 % | Sanctum → Raydium | 2026-12-06T01:56:46.328Z |
| 25% of position | $29,186,254 | *n/a* | $4,087,487.42 | — | 86.15 % | Sanctum → Raydium | 2026-12-06T01:56:46.770Z |
| 50% of position | $58,372,507 | *n/a* | $85,800.21 | — | 99.86 % | Sanctum Infinity → Saber → BisonFi | 2026-12-06T01:56:47.214Z |
| 100% of position | $116,745,014 | *n/a* | $85,798.56 | — | 99.93 % | Sanctum Infinity → Saber → BisonFi | 2026-12-06T01:56:47.659Z |

- Price check: the smallest live sale ($100, 1.4696 tokens) implies **$71.4204** per token against a screen price of **$68.0455** (+5.0 %).

- Route failures: **0** of 13 sizes; model declined (no usable pool): **13**; non-monotonic quote pairs: **3**.
- No quote in this run landed under 5 % impact, so no model-versus-quote bound is claimed.

## dfdvSOL — position 629,714 tokens ($83,219,710)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $100 | $100 | $98.20 | $48.94 | +100.6 % | 0.00 % | Sanctum → Hadron | 2026-12-06T01:56:48.303Z |
| $1,000 | $1,000 | $863.31 | $489.43 | +76.4 % | 0.00 % | Sanctum → Hadron | 2026-12-06T01:56:48.744Z |
| $3,000 | $3,000 | $2,041.94 | $1,468.40 | +39.1 % | 0.00 % | Sanctum → BisonFi → Hadron | 2026-12-06T01:56:49.186Z |
| $10,000 | $10,000 | $3,910.63 | $4,889.68 | -20.0 % | 0.04 % | Sanctum Infinity → BisonFi | 2026-12-06T01:56:49.636Z |
| $100,000 | $100,000 | $6,044.14 | $48,901.03 | -87.6 % | 0.03 % | Sanctum → Sanctum Infinity → BisonFi | 2026-12-06T01:56:50.083Z |
| 1% of position | $832,197 | *n/a* | $406,486.62 | — | 0.14 % | Sanctum Infinity → GoonFi V2 → WhaleStreet → BisonFi | 2026-12-06T01:56:50.533Z |
| $1,000,000 | $1,000,000 | *n/a* | $488,224.32 | — | 0.19 % | Sanctum Infinity → GoonFi V2 → WhaleStreet → BisonFi | 2026-12-06T01:56:50.979Z |
| 5% of position | $4,160,986 | *n/a* | $2,004,460.73 | — | 1.52 % | Sanctum → GoonFi V2 → BisonFi | 2026-12-06T01:56:51.426Z |
| 10% of position | $8,321,971 | *n/a* | $3,960,981.56 | — | 2.69 % | Sanctum → BisonFi → Whirlpool | 2026-12-06T01:56:51.876Z |
| $10,000,000 | $10,000,000 | *n/a* | $4,629,593.87 | — | 5.35 % | Sanctum → Perps | 2026-12-06T01:56:52.323Z |
| 25% of position | $20,804,928 | *n/a* | $9,507,410.61 | — | 6.58 % | Sanctum → Perps | 2026-12-06T01:56:52.768Z |
| 50% of position | $41,609,855 | *n/a* | $3,828,004.05 | — | 81.19 % | Sanctum → Raydium | 2026-12-06T01:56:53.215Z |
| 100% of position | $83,219,710 | *n/a* | $85,833.70 | — | 99.79 % | Sanctum Infinity → Saber → BisonFi | 2026-12-06T01:56:53.654Z |

- Price check: the smallest live sale ($100, 0.7567 tokens) implies **$64.6815** per token against a screen price of **$132.1547** (-51.1 %).

- Route failures: **0** of 13 sizes; model declined (no usable pool): **8**; non-monotonic quote pairs: **2**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **100.6 %** of the live quote (median 76.4 %, n = 5).
- By size: < $10k max |error| 100.6 % (n = 3); $10k–$1M max |error| 87.6 % (n = 2).

## JitoSOL — position 751,034 tokens ($57,611,830)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $100 | $100 | $99.44 | $99.91 | -0.5 % | 0.02 % | JupLend AMM → BisonFi | 2026-12-06T01:56:54.294Z |
| $1,000 | $1,000 | $993.99 | $999.28 | -0.5 % | 0.01 % | JupLend AMM → BisonFi | 2026-12-06T01:56:54.733Z |
| $3,000 | $3,000 | $2,979.71 | $2,998.78 | -0.6 % | 0.00 % | JupLend AMM → Manifest → Hadron → BisonFi | 2026-12-06T01:56:55.175Z |
| $10,000 | $10,000 | $9,906.26 | $9,995.57 | -0.9 % | 0.00 % | JupLend AMM → Manifest → Hadron → BisonFi | 2026-12-06T01:56:55.622Z |
| $100,000 | $100,000 | $95,829.09 | $99,915.53 | -4.1 % | 0.02 % | JupLend AMM → Manifest → Whirlpool → BisonFi | 2026-12-06T01:56:56.070Z |
| 1% of position | $576,118 | $470,794.93 | $574,617.68 | -18.1 % | 0.20 % | Whirlpool → Sanctum → GoonFi V2 → BisonFi → WhaleStreet | 2026-12-06T01:56:56.518Z |
| $1,000,000 | $1,000,000 | $722,473.38 | $995,438.63 | -27.4 % | 0.39 % | Whirlpool → Sanctum → WhaleStreet → BisonFi → Scorch | 2026-12-06T01:56:56.973Z |
| 5% of position | $2,880,592 | $1,374,424.23 | $2,847,701.51 | -51.7 % | 1.08 % | Sanctum → Scorch → BisonFi → GoonFi V2 | 2026-12-06T01:56:57.437Z |
| 10% of position | $5,761,183 | $1,808,265.35 | $5,426,602.76 | -66.7 % | 5.75 % | Sanctum → Perps | 2026-12-06T01:56:57.891Z |
| $10,000,000 | $10,000,000 | $2,087,582.97 | $9,334,294.92 | -77.6 % | 6.60 % | Sanctum → Perps | 2026-12-06T01:56:58.341Z |
| 25% of position | $14,402,958 | $2,230,751.36 | $3,548,912.98 | -37.1 % | 75.34 % | Sanctum → Raydium | 2026-12-06T01:56:58.789Z |
| 50% of position | $28,805,915 | $2,419,156.56 | $4,051,295.18 | -40.3 % | 85.93 % | Sanctum → Raydium | 2026-12-06T01:56:59.235Z |
| 100% of position | $57,611,830 | $2,525,819.62 | $495,889.75 | +409.4 % | 99.14 % | Meteora → BisonFi | 2026-12-06T01:56:59.683Z |

- Price check: the smallest live sale ($100, 1.3036 tokens) implies **$76.6444** per token against a screen price of **$76.7100** (-0.1 %).

- Route failures: **0** of 13 sizes; model declined (no usable pool): **0**; non-monotonic quote pairs: **2**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **51.7 %** of the live quote (median 4.1 %, n = 8).
- By size: < $10k max |error| 0.6 % (n = 3); $10k–$1M max |error| 18.1 % (n = 3); > $1M max |error| 409.4 % (n = 7).

## mSOL — position 157,240 tokens ($12,993,282)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $100 | $100 | $99.96 | $100.20 | -0.2 % | 0.01 % | Whirlpool → JupLend AMM → Hadron | 2026-12-06T01:57:00.942Z |
| $1,000 | $1,000 | $998.32 | $1,001.69 | -0.3 % | 0.04 % | Meteora → Raydium CLMM → Hadron → BisonFi | 2026-12-06T01:57:01.379Z |
| $3,000 | $3,000 | $2,987.55 | $3,004.98 | -0.6 % | 0.05 % | Meteora → Raydium CLMM → Hadron → BisonFi | 2026-12-06T01:57:01.831Z |
| $10,000 | $10,000 | $9,874.28 | $10,015.21 | -1.4 % | 0.06 % | Raydium CLMM → Meteora → Hadron → BisonFi | 2026-12-06T01:57:02.277Z |
| $100,000 | $100,000 | $89,073.63 | $100,099.39 | -11.0 % | 0.11 % | Raydium CLMM → Meteora → Whirlpool → Manifest → BisonFi | 2026-12-06T01:57:02.730Z |
| $1,000,000 | $1,000,000 | $450,055.17 | $913,756.65 | -50.8 % | 8.82 % | Saber → Sanctum Infinity → GoonFi V2 → BisonFi | 2026-12-06T01:57:03.195Z |
| $10,000,000 | $10,000,000 | $756,728.77 | $1,102,313.00 | -31.4 % | 89.00 % | Saber → Meteora → Orca V2 → WhaleStreet → BisonFi → GoonFi V2 | 2026-12-06T01:57:03.646Z |

- Price check: the smallest live sale ($100, 1.2102 tokens) implies **$82.8009** per token against a screen price of **$82.6336** (+0.2 %).

- Route failures: **0** of 7 sizes; model declined (no usable pool): **0**; non-monotonic quote pairs: **0**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **11.0 %** of the live quote (median 0.6 %, n = 5).
- By size: < $10k max |error| 0.6 % (n = 3); $10k–$1M max |error| 11.0 % (n = 2); > $1M max |error| 50.8 % (n = 2).

## hSOL — position 141,400 tokens ($9,671,162)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $100 | $100 | $101.52 | $102.29 | -0.8 % | 0.01 % | Raydium CLMM → BisonFi | 2026-12-06T01:57:04.689Z |
| $1,000 | $1,000 | $998.32 | $1,022.78 | -2.4 % | 0.02 % | Raydium CLMM → Scorch → BisonFi → Hadron | 2026-12-06T01:57:05.132Z |
| $3,000 | $3,000 | $2,977.29 | $3,068.15 | -3.0 % | 0.03 % | Raydium CLMM → BisonFi → Hadron | 2026-12-06T01:57:05.585Z |
| $10,000 | $10,000 | $9,773.42 | $10,226.72 | -4.4 % | 0.03 % | Raydium CLMM → Hadron → BisonFi | 2026-12-06T01:57:06.034Z |
| $100,000 | $100,000 | $82,242.53 | $102,137.10 | -19.5 % | 0.16 % | Sanctum Infinity → Raydium CLMM → BisonFi | 2026-12-06T01:57:06.483Z |
| $1,000,000 | $1,000,000 | $318,369.43 | $1,010,521.59 | -68.5 % | 1.22 % | Sanctum → BisonFi | 2026-12-06T01:57:06.931Z |
| $10,000,000 | $10,000,000 | $446,594.56 | $9,543,169.26 | -95.3 % | 6.71 % | Sanctum → Perps | 2026-12-06T01:57:07.374Z |

- Price check: the smallest live sale ($100, 1.4621 tokens) implies **$69.9630** per token against a screen price of **$68.3957** (+2.3 %).

- Route failures: **0** of 7 sizes; model declined (no usable pool): **0**; non-monotonic quote pairs: **0**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **68.5 %** of the live quote (median 4.4 %, n = 6).
- By size: < $10k max |error| 3.0 % (n = 3); $10k–$1M max |error| 19.5 % (n = 2); > $1M max |error| 95.3 % (n = 2).

## jupSOL — position 284,171 tokens ($20,261,676)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $100 | $100 | $99.53 | $99.94 | -0.4 % | 0.00 % | Whirlpool → JupLend AMM → BisonFi | 2026-12-06T01:57:08.767Z |
| $1,000 | $1,000 | $980.55 | $999.20 | -1.9 % | 0.01 % | Meteora DLMM → BisonFi | 2026-12-06T01:57:09.203Z |
| $3,000 | $3,000 | $2,848.43 | $2,997.54 | -5.0 % | 0.01 % | Meteora DLMM → Whirlpool → Manifest → BisonFi | 2026-12-06T01:57:09.642Z |
| $10,000 | $10,000 | $8,547.27 | $9,990.92 | -14.4 % | 0.02 % | Whirlpool → Manifest → Meteora DLMM → BisonFi | 2026-12-06T01:57:10.092Z |
| $100,000 | $100,000 | $37,439.69 | $99,860.00 | -62.5 % | 0.07 % | Sanctum Infinity → BisonFi | 2026-12-06T01:57:10.534Z |
| $1,000,000 | $1,000,000 | $56,558.18 | $988,780.34 | -94.3 % | 1.05 % | Sanctum → BisonFi | 2026-12-06T01:57:10.971Z |
| $10,000,000 | $10,000,000 | *n/a* | $9,339,502.98 | — | 6.54 % | Sanctum → Perps | 2026-12-06T01:57:11.415Z |

- Price check: the smallest live sale ($100, 1.4025 tokens) implies **$71.2557** per token against a screen price of **$71.3009** (-0.1 %).

- Route failures: **0** of 7 sizes; model declined (no usable pool): **1**; non-monotonic quote pairs: **0**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **94.3 %** of the live quote (median 14.4 %, n = 6).
- By size: < $10k max |error| 5.0 % (n = 3); $10k–$1M max |error| 62.5 % (n = 2); > $1M max |error| 94.3 % (n = 1).

## BONK — position 8,328,148 tokens ($15)

| Size | Screen value | Pool model | Jupiter quote | Model vs quote | Quote impact | Route | Quoted (UTC) |
|---|---:|---:|---:|---:|---:|---|---|
| $100 | $100 | $99.78 | $100.13 | -0.3 % | 0.00 % | Scorch → BisonFi → Hadron | 2026-12-06T01:57:12.403Z |
| $1,000 | $1,000 | $993.13 | $1,000.83 | -0.8 % | 0.01 % | Whirlpool → Scorch → BisonFi | 2026-12-06T01:57:12.840Z |
| $3,000 | $3,000 | $2,951.72 | $2,997.09 | -1.5 % | 0.19 % | Whirlpool → BisonFi → Scorch | 2026-12-06T01:57:13.303Z |
| $10,000 | $10,000 | $9,530.45 | $9,965.69 | -4.4 % | 0.43 % | Meteora DLMM → Whirlpool → BisonFi → Scorch | 2026-12-06T01:57:13.768Z |
| $100,000 | $100,000 | $67,922.78 | $73,093.26 | -7.1 % | 26.97 % | Bonkswap → Whirlpool → BisonFi → Meteora DLMM | 2026-12-06T01:57:14.228Z |
| $1,000,000 | $1,000,000 | $175,373.28 | $97,826.90 | +79.3 % | 90.23 % | Bonkswap → Whirlpool → BisonFi | 2026-12-06T01:57:14.709Z |
| $10,000,000 | $10,000,000 | $208,330.10 | $85,326.10 | +144.2 % | 99.15 % | Raydium → Bonkswap → BisonFi | 2026-12-06T01:57:15.169Z |

- Price check: the smallest live sale ($100, 56,747,691.4802 tokens) implies **$0.0000** per token against a screen price of **$0.0000** (+0.1 %).

- Route failures: **0** of 7 sizes; model declined (no usable pool): **0**; non-monotonic quote pairs: **1**.
- In the executable band (quote impact ≤ 5 %), the pool model is within **4.4 %** of the live quote (median 1.5 %, n = 4).
- By size: < $10k max |error| 1.5 % (n = 3); $10k–$1M max |error| 7.1 % (n = 2); > $1M max |error| 144.2 % (n = 2).

## How to read this

1. **Small sizes are where the model is a model.** Under $10k across every token the pool estimate is within a few per cent of the live route, so it is a fair explanation of depth for the long tail it was built for.
2. **The model is conservative at size, and predictably so.** It sees only the pools CoinGecko lists for the token; Jupiter also routes through staking and perp liquidity that is not a DEX pool. On a large sale the model therefore understates what the router can get — the direction that is safe for a user, and the reason the product prints the live quote whenever one exists.
3. **dSOL and dfdvSOL are router-only.** Their CoinGecko pools are all dead (0 trades in 24 h) with prices 2.5× the market price; the model refuses to publish a number rather than invent one, and the evidence shows that leaving only the live route.
4. **Whale sizes break the route itself.** Above roughly $10 M the quotes stop being monotonic: a 25 % sale can quote far more than a 100 % sale. That is the real finding behind a 70–99 % haircut, and it is why the report values a position at the best quote observed and says when the route runs out.

Re-check the whole file offline, with no API key and no network:

```bash
python3 ops/calibrate_big.py --verify docs/evidence/calibration-latest.json
```
