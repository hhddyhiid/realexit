# Calibration — how far the pool model is from a real quote

Measured 2026-12-05 23:5x UTC+8 with `ops/calibrate.py`. Method: for one sell size,
compare

- **pool model** — hop-by-hop constant product across up to three usable CoinGecko
  pools, 30 bps fee, at most 30 % of a pool's current token-side reserve per hop, 40 hops
  maximum (`realexit/exit_model.py`), and
- **router** — Jupiter lite `quote` for the same exact raw amount into USDC.

Amounts use the token's real decimals from the chain / GeckoTerminal metadata (a
decimals guess makes every later number meaningless — one test token is 9, not 6).

## $500 sell

| Token | Pool model | Jupiter quote | Model vs router | Route |
|---|---|---|---|---|
| BONK | $498.50 | $501.17 | **−0.5 %** | Scorch → Raydium CLMM |
| JitoSOL | $498.78 | $501.90 | **−0.6 %** | JupLend AMM → Hadron |
| STONK | $501.44 | $504.62 | **−0.6 %** | Meteora DLMM → BisonFi → Deriverse |
| SPCX | $499.81 | $501.21 | **−0.3 %** | GoonFi V2 |

## $25,000 sell — where the model starts to matter

| Token | Pool model | Jupiter quote | Model vs router |
|---|---|---|---|
| BONK | $21,874 | $24,871 | **−12.1 %** |
| JitoSOL | $24,659 | $25,117 | **−1.8 %** |

## What this changed in the product

1. On small sells the model is inside ~1 %, which is good enough to explain depth.
2. At size the model is **conservative**: it can be 12 % below what a router finds,
   because a router splits an order across venues and pool types the model does not see.
3. So `realizable_usd` uses the **live router quote** when quotes exist for all three
   ladder sizes and falls back to the pool model only when they do not
   (`method` = `router` / `pool-model` per row, `mixed` in the headline). The pool data
   still drives the depth story, the verdict, the reasons and the fallback estimate.
4. The same testing produced the data-hygiene rules in the code: ignore pools above a
   $1 bn TVL ceiling, do not count pools that pay out in another speculative token, and
   refuse to publish an estimate when the two CoinGecko price sources disagree by more
   than half.

## Reproduce

```bash
python3 ops/calibrate.py --symbols BONK,JitoSOL --usd 500
python3 ops/calibrate.py --symbols BONK,JitoSOL --usd 25000
```

Public endpoints only; set `COINGECKO_API_KEY` to use the Analyst endpoints for pools.
The numbers move with the market; this table is a snapshot, not a fixture.
