import unittest

from realexit.config import SOL_MINT, USDC_MINT
from realexit.exit_model import (POOL_TVL_CEILING_USD, counts_as_usd, exit_into_pool, haircut, ladder,
                                 quote_asset, realise, reasons, select_pools, verdict)


def pool(name="TEST / SOL", reserve=20_000, price=1.0, volume=1_000, quote=SOL_MINT, created=None):
    return {"name": name, "reserve_usd": reserve, "price_usd": price, "volume_h24_usd": volume,
            "quote_mint": quote, "created_at": created}


class QuoteAssetTests(unittest.TestCase):
    def test_stable_and_sol_are_dollar_exits(self):
        self.assertEqual(quote_asset(pool(quote=USDC_MINT)), "stable")
        self.assertEqual(quote_asset(pool(quote=SOL_MINT)), "sol")
        self.assertTrue(counts_as_usd(pool(quote=USDC_MINT)))

    def test_a_swap_into_another_token_is_not_cash(self):
        other = pool(name="xBTC / uniBTC", quote="uniBtcMint1111111111111111111111111111111")
        self.assertEqual(quote_asset(other), "other")
        self.assertFalse(counts_as_usd(other))

    def test_name_is_used_when_the_pair_relationship_is_missing(self):
        self.assertEqual(quote_asset({"name": "BONK / USDC"}), "stable")
        self.assertEqual(quote_asset({"name": "BONK / SOL"}), "sol")
        self.assertEqual(quote_asset({"name": "BONK / WIF"}), "other")
        self.assertEqual(quote_asset({"name": "BONK"}), "unknown")
        self.assertFalse(counts_as_usd({"name": "BONK"}))  # fail closed on an unknown counterparty

    def test_a_pool_without_pair_information_is_not_counted(self):
        self.assertEqual(quote_asset({"name": "Mystery pool"}), "unknown")
        self.assertFalse(counts_as_usd({"name": "Mystery pool"}))


class ExitMathTests(unittest.TestCase):
    def test_small_sell_is_spot_less_fee_and_tiny_impact(self):
        result = exit_into_pool(100, pool(reserve=3_000_000, price=2))
        self.assertGreater(result["out_usd"], 199.3)
        self.assertLess(result["impact_pct"], .5)

    def test_full_dump_into_a_thin_pool_takes_the_quote_reserve_not_more(self):
        # $1,000 of depth means ~$500 of quote currency; a sale far larger than
        # the pool can only return that, at a catastrophic average price.
        thin = pool(name="thin / SOL", reserve=1_000, price=.001)
        result = realise(1_000_000, [thin])
        self.assertLessEqual(result["out_usd"], 510)
        self.assertEqual(result["unsold_tokens"], 0)          # the whole bag does sell
        self.assertGreater(haircut(1_000, result["out_usd"]), 45)

    def test_a_position_bigger_than_liquidity_is_mostly_paper(self):
        deep = pool(reserve=10_000, price=1)
        result = realise(1_000_000, [deep])
        self.assertGreater(haircut(1_000_000, result["out_usd"]), 99)

    def test_a_larger_sale_earns_less_per_token_on_the_same_curve(self):
        single = pool(reserve=100_000, price=1, volume=50_000)
        small = realise(1_000, [single])
        large = realise(80_000, [single])
        self.assertLess(small["impact_pct"], large["impact_pct"])
        self.assertGreater(small["out_usd"] / 1_000, large["out_usd"] / 80_000)
        self.assertEqual(large["unsold_tokens"], 0)

    def test_the_whole_pool_quote_reserve_is_reachable_in_the_limit(self):
        # $200k of depth is ~$100k of quote currency; selling 100x the token
        # reserve must approach that ceiling, not a fraction of it chosen by a
        # hop limit.
        deep = pool(reserve=200_000, price=1, volume=50_000)
        huge = realise(50_000_000, [deep])
        self.assertGreater(huge["out_usd"], 99_000)
        self.assertLessEqual(huge["out_usd"], 100_000)

    def test_sells_through_the_deepest_three_pools(self):
        pools = [pool(name=str(i), reserve=10_000 - i * 1_000, price=1) for i in range(4)]
        result = realise(10_000, pools)
        self.assertEqual({route["pool"] for route in result["routes"]}, {"0", "1", "2"})
        self.assertEqual(result["pools_used"], 3)
        self.assertGreater(result["out_usd"], 0)

    def test_non_usd_pair_is_not_priced(self):
        result = realise(100, [pool(name="x / uniBTC", reserve=5_000_000, price=1,
                                    quote="uniBtcMint1111111111111111111111111111111")])
        self.assertEqual(result["out_usd"], 0)
        self.assertEqual(result["routes"], [])


class PoolSelectionTests(unittest.TestCase):
    def test_ignores_pools_above_the_tvl_ceiling(self):
        absurd = pool(reserve=POOL_TVL_CEILING_USD * 8, price=1)
        normal = pool(reserve=50_000, price=1)
        self.assertEqual([p["reserve_usd"] for p in select_pools([absurd, normal])], [50_000])

    def test_prefers_a_pool_that_traded_today(self):
        quiet = pool(name="quiet", reserve=100_000, volume=0)
        traded = pool(name="traded", reserve=60_000, volume=9_000)
        self.assertEqual([p["name"] for p in select_pools([quiet, traded])], ["traded"])

    def test_keeps_the_deep_pool_when_no_side_pool_is_comparable(self):
        deep = pool(name="deep", reserve=1_000_000, volume=0)
        dust = pool(name="dust", reserve=800, volume=5)
        self.assertIn("deep", [p["name"] for p in select_pools([deep, dust])])

    def test_a_zero_price_pool_is_never_selected(self):
        self.assertEqual(select_pools([pool(price=0)]), [])

    def test_a_pool_quoting_far_off_the_market_price_is_ignored(self):
        sane = pool(name="sane", reserve=20_000, price=1.2)
        crazy = pool(name="crazy", reserve=1_000, price=40.0)
        chosen = select_pools([crazy, sane], reference_price=1.0)
        self.assertEqual([p["name"] for p in chosen], ["sane"])
        self.assertEqual(len(select_pools([crazy, sane])), 2)


class LadderTests(unittest.TestCase):
    def test_ladder_haircut_increases_with_sell_size(self):
        legs = ladder(10_000, 1, [pool(name="pool", reserve=20_000, price=1)])
        values = [row["haircut_pct"] for row in legs]
        self.assertLessEqual(values[0], values[1])
        self.assertLessEqual(values[1], values[2])
        self.assertEqual([row["sell_pct"] for row in legs], [25, 50, 100])
        self.assertTrue(all(row["method"] == "pool-model" for row in legs))

    def test_live_quotes_win_when_all_three_sizes_have_one(self):
        quotes = {25: {"out_usd": 250}, 50: {"out_usd": 480}, 100: {"out_usd": 900}}
        legs = ladder(1_000, 1, [pool()], quotes)
        self.assertEqual([row["out_usd"] for row in legs], [250, 480, 900])
        self.assertTrue(all(row["method"] == "router" for row in legs))

    def test_each_rung_uses_the_best_evidence_and_says_which(self):
        legs = ladder(1_000, 1, [pool()], {100: {"out_usd": 900}})
        self.assertEqual([row["method"] for row in legs], ["pool-model", "pool-model", "router"])
        self.assertEqual(legs[-1]["out_usd"], 900)

    def test_a_collapsed_large_quote_is_reported_at_the_best_quote_seen(self):
        # A whale-size quote can come back below a much smaller sale: Jupiter's
        # only remaining route past that size is thin. The ladder must not throw
        # the smaller quote away (that understates the position by 50x on dSOL),
        # and it must not claim the whole sale fills at the better price either.
        quotes = {25: {"out_usd": 5_000}, 50: {"out_usd": 6_000}, 100: {"out_usd": 900}}
        legs = ladder(10_000, 1, [pool()], quotes)
        self.assertEqual([row["out_usd"] for row in legs], [5_000, 6_000, 6_000])
        self.assertEqual(legs[-1]["floored_by_pct"], 50)
        self.assertIsNone(legs[1]["floored_by_pct"])
        self.assertAlmostEqual(legs[-1]["haircut_pct"], 40.0, places=1)

    def test_the_ladder_is_never_decreasing_and_never_claims_more_than_the_best_quote(self):
        quotes = {25: {"out_usd": 900}, 50: {"out_usd": 800}, 100: {"out_usd": 100}}
        legs = ladder(1_000, 1, [pool()], quotes)
        outs = [row["out_usd"] for row in legs]
        self.assertEqual(outs, [900, 900, 900])
        self.assertEqual([row["floored_by_pct"] for row in legs], [None, 25, 25])

    def test_a_pool_quoting_more_than_25_percent_off_the_market_is_ignored(self):
        stale = pool(name="stale", reserve=600_000, price=2.5)
        fresh = pool(name="fresh", reserve=20_000, price=1.0)
        self.assertEqual([p["name"] for p in select_pools([stale, fresh], reference_price=1.0)], ["fresh"])


class VerdictAndReasonTests(unittest.TestCase):
    def test_verdict_thresholds(self):
        self.assertEqual(verdict([], 0, 100), "no-market")
        thin = [pool(reserve=4_000, volume=100)]
        self.assertEqual(verdict(thin, 90, 100), "thin")
        self.assertEqual(verdict([pool(reserve=20_000, volume=1_000)], 70, 100), "trapped")
        self.assertEqual(verdict([pool(reserve=20_000, volume=1_000)], 99, 100), "liquid")
        self.assertEqual(verdict([], 50, 100, has_route=True), "trapped")
        self.assertEqual(verdict([], 50, 100, has_route=True), "trapped")
        self.assertEqual(verdict([pool()], 50, 100, has_route=True, unsold_tokens=5), "trapped")

    def test_reasons_are_evidence_based(self):
        empty = reasons([], {}, 0, False)
        self.assertEqual([reason["code"] for reason in empty], ["no_pool"])
        self.assertIn("stablecoin", empty[0]["text"])
        thin = [pool(reserve=4_000, volume=100)]
        modelled = {reason["code"] for reason in reasons(thin, {"mint_authority": True, "top10_pct": 80}, 0, False)}
        self.assertTrue({"thin_pool", "single_pool", "low_volume", "mint_authority", "top10_concentration", "router_missing"} <= modelled)
        routed = {reason["code"] for reason in reasons(thin, {"mint_authority": True}, 0, True)}
        self.assertNotIn("router_missing", routed)
        # A live route means the pool volume is not the last word on liquidity.
        self.assertNotIn("low_volume", routed)

    def test_ignored_non_usd_pools_are_explained(self):
        codes = {reason["code"] for reason in reasons([pool()], {}, 0, True, ignored_pools=2)}
        self.assertIn("non_usd_pool", codes)


if __name__ == "__main__":
    unittest.main()
