# Calibration — how far the estimate is from a real quote

Two measurements live here:

- **`docs/CALIBRATION-BIG.md`** — the large-position benchmark (dSOL, dfdvSOL,
  JitoSOL and four controls, 53 sizes from $1 k to the whole position), with the
  quote slot and timestamp of every row. Regenerate with `ops/calibrate_big.py`,
  re-check offline with `--verify`. This is the file to read.
- the small-size check below, kept because it is what first proved the pool model
  is close enough to be worth publishing for long-tail tokens.

## Small sizes (the original check)

Measured 2026-12-05 23:0x HKT. Method: for a **$500 sell** of each token, compare

- **pool model** — constant product across the three deepest CoinGecko pools,
  30 bps fee, the optimal split across pools (`realexit/exit_model.py`), and
- **router** — Jupiter lite `quote` for the same exact raw amount into USDC.

Amounts use the token's **on-chain decimals read from Solana RPC** (a wrong
decimals guess makes every later number meaningless — STONK is 9, not 6).

| Token | Pool model out | Router out | Model vs router | Route |
|---|---|---|---|---|
| BONK | $493.68 | $494.95 | **−0.3 %** | Scorch → Byreal |
| JitoSOL | $500.37 | $495.91 | **+0.9 %** | Manifest → BisonFi |
| SPCX | $496.21 | $496.62 | **−0.1 %** | Raydium CLMM |
| STONK | $451.81 | $494.10 | **−8.6 %** | Whirlpool → BisonFi → Deriverse |
| POOSTANK | $454.19 | $399.97 | **+13.6 %** | Raydium CP → Meteora DLMM |

### What this changed in the product

1. On deep pools the model is inside ±1 %, which is good enough to explain depth.
2. On a single thin pool it can be off by ~14 % **in either direction** — the
   TVL÷2 assumption is too crude to be the headline number for exactly the
   long-tail tokens this product is about.
3. So `realizable_usd` uses the **live router quote** when one exists and falls back
   to the pool model when it does not (`method` = `router` / `pool-model` per row,
   `mixed` in the headline). The pool data still drives the price, the depth story,
   the verdict, the reasons and the partial-sell ladder.
4. Data-hygiene rules came out of the same testing, all visible in the code:

   - pools whose `reserve_in_usd` exceeds $1 bn are ignored (CoinGecko inflates TVL
     when one side is a fake-priced token — we saw an “$8bn MONERO / USDC pool”);
   - pools with zero 24 h volume are only used when no tradeable pool is a serious
     fraction of the deepest one (dSOL lists its deep pool with 0 volume while a
     $830 side pool carries all the trades);
   - a pool quoting more than **25 %** away from the market price is treated as
     stale. The large-position run is why the band is 25 % and not 50 %: dSOL's
     deepest pools are frozen at a 2025 SOL price (2.5× today), and a 50 % band
     let a dust pool price a $116 m position.

## Reproduce

```bash
python3 ops/calibrate.py --symbols BONK,JitoSOL --usd 500      # small sizes
python3 ops/calibrate_big.py --json out.json --md out.md       # full benchmark
python3 ops/calibrate_big.py --verify out.json                 # offline re-check
```

The numbers move with the market; every table is a timestamped snapshot, not a
fixture.
