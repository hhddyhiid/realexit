"""Offline tests for the portfolio exit simulation (no network, no wallet)."""
import unittest

from realexit.simulate import PRICE_FLOOR_PCT, build_simulation, max_sellable

USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
SOL = "So11111111111111111111111111111111111111112"


def pool(address, reserve, price, quote=USDC, name=None):
    return {"address": address, "name": name or address, "reserve_usd": reserve,
            "price_usd": price, "volume_h24_usd": 1000, "quote_mint": quote}


def row(symbol, mint, amount, price, pools, *, quote=None, pct=100, method="pool-model"):
    return {"symbol": symbol, "mint": mint, "amount": amount, "price_usd": price,
            "nominal_usd": amount * price,
            "realizable_usd": quote if quote is not None else (
                None if method == "router" else amount * price * 0.99),
            "sellable_pct": pct, "method": method, "pools": pools}


class SharedPoolTests(unittest.TestCase):
    def test_two_positions_in_one_pool_do_not_both_get_the_full_pool(self):
        # One $10m pool, two $4m positions that both list it.
        shared = pool("shared", 10_000_000, 1.0)
        rows = [row("AAA", "mint-a", 4_000_000, 1.0, [shared]),
                row("BBB", "mint-b", 4_000_000, 1.0, [shared])]
        sim = build_simulation(rows)
        self.assertEqual([step["symbol"] for step in sim["steps"]], ["AAA", "BBB"])
        second = sim["steps"][1]
        self.assertTrue(second["shared_pool"])
        # The second sale is priced off what the first one left, so it must pay
        # strictly less than the same sale on an untouched pool.
        self.assertLess(second["proceeds_usd"], second["standalone_usd"])
        self.assertLess(sim["proceeds_usd"], sim["independent_usd"])

    def test_each_position_is_sold_largest_first(self):
        rows = [row("SMALL", "m1", 1_000, 1.0, [pool("p1", 100_000, 1.0)]),
                row("BIG", "m2", 100_000, 1.0, [pool("p2", 10_000_000, 1.0)])]
        sim = build_simulation(rows)
        self.assertEqual([step["symbol"] for step in sim["steps"]], ["BIG", "SMALL"])
        self.assertEqual([step["order"] for step in sim["steps"]], [1, 2])


class FloorTests(unittest.TestCase):
    def test_a_sale_stops_at_the_price_floor_and_leaves_inventory(self):
        # A $100k pool cannot absorb 10m tokens at half price.
        rows = [row("THIN", "mint", 10_000_000, 1.0, [pool("thin", 100_000, 1.0)])]
        sim = build_simulation(rows)
        step = sim["steps"][0]
        self.assertLess(step["sold_tokens"], 10_000_000)
        self.assertGreater(step["residual_nominal_usd"], 0)
        self.assertIsNotNone(step["stopped"])
        average = step["proceeds_usd"] / (step["sold_tokens"] * 1.0)
        self.assertGreaterEqual(average, PRICE_FLOOR_PCT / 100 - 1e-6)
        self.assertAlmostEqual(step["sold_nominal_usd"] + step["residual_nominal_usd"],
                               step["nominal_usd"], places=4)

    def test_max_sellable_is_the_largest_sale_above_the_floor(self):
        items = [{"tokens": 1_000_000.0, "usd": 1_000_000.0}]
        sold = max_sellable(items, 1.0, 1_000_000.0, 50.0)
        self.assertLess(sold, 1_000_000.0)
        self.assertGreater(sold, 0)
        # A tiny sale clears at spot, so the floor never refuses everything.
        self.assertGreater(max_sellable(items, 1.0, 1.0, 50.0), 0.9)


class SettlementTests(unittest.TestCase):
    def test_sol_payouts_share_one_settlement_market(self):
        sol_pool = pool("sol-usdc", 2_000_000, 100.0, USDC, name="SOL / USDC")
        rows = [row("LSTA", "a", 5_000, 100.0, [pool("lsta-sol", 4_000_000, 100.0, SOL)]),
                row("LSTB", "b", 5_000, 100.0, [pool("lstb-sol", 4_000_000, 100.0, SOL)])]
        sim = build_simulation(rows, sol_pools=[sol_pool])
        self.assertIsNotNone(sim["settlement"])
        self.assertGreater(sim["settlement"]["cost_usd"], 0)
        # Every SOL-paid step records what the hop cost it.
        self.assertTrue(all(step["settlement_cost_usd"] is not None for step in sim["steps"]))
        self.assertGreater(sim["sequencing_cost_usd"], 0)

    def test_sol_payout_without_a_settlement_pool_is_disclosed_not_invented(self):
        rows = [row("LST", "a", 5_000, 100.0, [pool("lst-sol", 4_000_000, 100.0, SOL)])]
        sim = build_simulation(rows, sol_pools=[])
        self.assertIsNone(sim["settlement"]["name"])
        self.assertIsNone(sim["steps"][0]["settlement_cost_usd"])

    def test_stablecoin_is_not_swapped_through_a_pool(self):
        rows = [row("USDC", USDC, 1_000_000, 1.0, [pool("o-usdc", 5_000_000, 1.0)],
                    quote=1_000_000, method="router")]
        sim = build_simulation(rows)
        step = sim["steps"][0]
        self.assertEqual(step["proceeds_usd"], 1_000_000)
        self.assertEqual(step["basis"], "live quote")
        self.assertEqual(step["settlement_cost_usd"], 0.0)


class QuoteTests(unittest.TestCase):
    def test_a_live_quote_is_used_as_published(self):
        rows = [row("TOK", "mint", 10_000, 1.0, [pool("p", 1_000_000, 1.0)],
                    quote=4_500, pct=50, method="router")]
        sim = build_simulation(rows)
        step = sim["steps"][0]
        self.assertEqual(step["proceeds_usd"], 4_500)
        self.assertEqual(step["sold_tokens"], 5_000)
        self.assertAlmostEqual(step["residual_nominal_usd"], 5_000)

    def test_totals_balance(self):
        rows = [row("AAA", "a", 1_000, 2.0, [pool("p1", 500_000, 2.0)]),
                row("BBB", "b", 2_000, 1.0, [pool("p2", 2_000_000, 1.0)], quote=1_900,
                    pct=100, method="router")]
        sim = build_simulation(rows)
        covered = sum(step["nominal_usd"] for step in sim["steps"])
        self.assertAlmostEqual(sim["sold_nominal_usd"] + sim["residual_nominal_usd"], covered, places=2)
        self.assertAlmostEqual(sim["proceeds_usd"], sum(step["proceeds_usd"] for step in sim["steps"]), places=2)
        self.assertLessEqual(sim["proceeds_usd"], sim["sold_nominal_usd"])


if __name__ == "__main__":
    unittest.main()


class ComponentTests(unittest.TestCase):
    def test_independent_value_is_proceeds_plus_cost(self):
        sol_pool = pool("sol-usdc", 2_000_000, 100.0, USDC, name="SOL / USDC")
        rows = [row("LSTA", "a", 5_000, 100.0, [pool("lsta-sol", 4_000_000, 100.0, SOL)]),
                row("LSTB", "b", 5_000, 100.0, [pool("lstb-sol", 4_000_000, 100.0, SOL)])]
        sim = build_simulation(rows, sol_pools=[sol_pool])
        self.assertAlmostEqual(sim["proceeds_usd"] + sim["sequencing_cost_usd"],
                               sim["independent_usd"], places=1)
        self.assertLess(sim["sequencing_cost_usd"], sim["settlement_cost_usd"])
        # Both the sequence and the standalone benchmark pay the settlement hop,
        # so what is left as sequencing cost is sharing, not settling.
        self.assertGreater(sim["settlement_cost_usd"], 0)
        self.assertGreater(sim["sequencing_cost_usd"], 0)
