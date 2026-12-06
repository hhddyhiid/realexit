import unittest

from realexit.cache import TtlCache
from realexit.config import SOL_MINT, USDC_MINT
from realexit.http import HttpError
from realexit.report import Dependencies, ReportError, build_report

WALLET = "11111111111111111111111111111111"


class FakeRpc:
    def __init__(self, balances, sol=None, error=None):
        self.balances, self.sol, self.error = balances, sol, error

    def token_balances(self, wallet):
        if self.error:
            raise self.error
        return list(self.balances)

    def sol_balance(self, wallet):
        return self.sol


class FakeGecko:
    def __init__(self, market, fail=None):
        self.market, self.fail = market, fail
        self.public_lookups = 0

    def tokens_multi(self, mints):
        return {mint: {"mint": mint, **data} for mint, data in self.market.items() if mint in mints}

    def pools(self, mint):
        if self.fail == mint:
            raise HttpError(503, "offline")
        if self.market.get(mint, {}).get("reserve_usd") == 0:
            return []
        # A $100k pool quoted in SOL and priced at the token's own price.
        return [{"name": mint + " / SOL", "address": mint, "reserve_usd": 100_000,
                 "price_usd": self.market[mint].get("price_usd"), "volume_h24_usd": 10_000,
                 "created_at": None, "quote_mint": SOL_MINT}]

    def token_info(self, mint):
        return {"mint_authority": False, "freeze_authority": False, "top10_pct": 20,
                "holders": 500, "honeypot": "unknown"}

    def top_holders(self, mint):
        return None

    def simple_price(self, ids, currencies):
        return {}

    def token_meta_public(self, mint):
        self.public_lookups += 1
        return {"symbol": "PUB", "name": "Public", "price_usd": None}


class FakeHttp:
    calls = 0

    def __init__(self, quote_for=("MintA",), sizes=(25, 50, 100), share=0.95, collapse_above=None,
                 collapse_share=0.05):
        self.quote_for, self.sizes = set(quote_for), sizes
        self.share, self.collapse_above, self.collapse_share = share, collapse_above, collapse_share

    def get(self, url, headers=None):
        self.calls += 1
        if any(mint in url for mint in self.quote_for):
            amount = int(url.rsplit("amount=", 1)[-1].split("&")[0])
            share = (self.collapse_share if self.collapse_above is not None
                     and amount > self.collapse_above else self.share)
            return {"outAmount": str(int(amount * share)), "priceImpactPct": "0.01",
                    "routePlan": [{"swapInfo": {"label": "Example"}}]}
        raise HttpError(503, "offline")


def make_deps(balances, market, *, cap=12, jup=6, fail=None, sol_amount=1, http=None):
    cache = TtlCache(":memory:")
    return Dependencies(FakeRpc(balances, {"mint": SOL_MINT, "amount": sol_amount, "decimals": 9, "program": "native"}),
                        FakeGecko(market, fail), http or FakeHttp(), cache,
                        jupiter_base="https://jup.test", analyze_max=cap, jupiter_max=jup)


def token(mint, amount=1, **extra):
    return {"mint": mint, "amount": amount, "decimals": 6, "program": "spl-token", **extra}


class HeadlineTests(unittest.TestCase):
    def test_mixed_methods_sol_row_haircut_and_headline_sentence(self):
        a, b = "MintA", "MintB"
        balances = [token(a), token(b, 2)]
        market = {a: {"symbol": "A", "name": "Token A", "price_usd": 1},
                  b: {"symbol": "B", "name": "Token B", "price_usd": 2},
                  SOL_MINT: {"symbol": "SOL", "name": "Solana", "price_usd": 150}}
        report = build_report(WALLET, make_deps(balances, market))
        self.assertEqual(report["token_count"], 3)
        self.assertEqual(report["headline"]["method"], "mixed")
        self.assertIn("$", report["headline"]["sentence"])
        row_a = next(row for row in report["rows"] if row["mint"] == a)
        self.assertEqual(row_a["method"], "router")
        # 5% below spot: the fake quote returns 95% of the sold amount.
        self.assertAlmostEqual(row_a["haircut_pct"], 5, places=1)
        self.assertEqual(row_a["realizable_usd"], row_a["ladder"][-1]["out_usd"])
        self.assertEqual(next(r for r in report["rows"] if r["mint"] == SOL_MINT)["symbol"], "SOL")

    def test_row_exit_equals_the_last_rung_of_its_own_ladder(self):
        market = {"MintB": {"symbol": "B", "name": "B", "price_usd": 1}}
        report = build_report(WALLET, make_deps([token("MintB", 100)], market, sol_amount=0), )
        row = report["rows"][0]
        self.assertEqual(row["realizable_usd"], row["ladder"][-1]["out_usd"])
        self.assertEqual(row["ladder"][-1]["sell_pct"], 100)

    def test_ladder_is_monotonic_even_when_the_router_disagrees_with_the_model(self):
        market = {"MintA": {"symbol": "A", "name": "A", "price_usd": 1}}
        # A router that returns less for a bigger sale than the pool model does.
        report = build_report(WALLET, make_deps([token("MintA", 1_000)], market, sol_amount=0))
        outs = [leg["out_usd"] for leg in report["rows"][0]["ladder"]]
        self.assertLessEqual(outs[0], outs[1])
        self.assertLessEqual(outs[1], outs[2])

    def test_headline_covers_the_whole_wallet_including_the_tail(self):
        balances = [{"mint": f"M{i}", "amount": 1, "decimals": 6, "program": "spl-token"} for i in range(3)]
        market = {f"M{i}": {"symbol": f"T{i}", "name": f"T{i}", "price_usd": 100,
                            "reserve_usd": 1_000_000, "volume_h24_usd": 50_000} for i in range(3)}
        report = build_report(WALLET, make_deps(balances, market, cap=1, jup=0, sol_amount=0))
        self.assertEqual(report["analyzed_count"], 1)
        # Every priced position is pool-checked now, so the two small tokens are
        # rows too and nothing priced is left outside the headline.
        self.assertEqual(len(report["rows"]), 4)  # three tokens plus the native SOL row
        self.assertAlmostEqual(report["headline"]["nominal_usd"], 300, places=2)
        self.assertTrue(all(row["realizable_usd"] is not None for row in report["rows"] if row["price_usd"] is not None))

    def test_a_priced_position_with_no_pool_is_excluded_not_counted_as_zero(self):
        balances = [token("MintA", 1), token("MintB", 1)]
        market = {"MintA": {"symbol": "A", "name": "A", "price_usd": 100},
                  "MintB": {"symbol": "B", "name": "B", "price_usd": 50, "reserve_usd": 0}}
        report = build_report(WALLET, make_deps(balances, market, cap=1, jup=0, sol_amount=0))
        coverage = report["headline"]["coverage"]
        self.assertEqual(coverage["excluded_count"], 1)  # MintB only: the SOL row is unpriced, not excluded
        self.assertAlmostEqual(coverage["excluded_nominal_usd"], 50)
        self.assertAlmostEqual(report["headline"]["nominal_usd"], 100)
        self.assertIn("could not be estimated", report["headline"]["sentence"])
        self.assertTrue(report["incomplete"])

    def test_unknown_prices_are_reported_not_zeroed(self):
        market = {"MintA": {"symbol": "A", "name": "A", "price_usd": None}}
        report = build_report(WALLET, make_deps([token("MintA")], market, sol_amount=0))
        self.assertEqual(report["headline"]["nominal_usd"], 0)
        self.assertEqual(report["headline"]["coverage"]["unpriced_count"], 2)  # the token and the SOL row
        self.assertTrue(report["incomplete"])


class WalletShapeTests(unittest.TestCase):
    def test_token_cap_chooses_highest_nominal_and_counts_remainder(self):
        balances = [token(f"M{i}") for i in range(3)]
        market = {f"M{i}": {"symbol": f"T{i}", "name": f"T{i}", "price_usd": i + 1} for i in range(3)}
        report = build_report(WALLET, make_deps(balances, market, cap=2, jup=0, sol_amount=0))
        self.assertEqual(report["analyzed_count"], 2)
        self.assertEqual(report["not_estimated"]["count"], 0)
        self.assertEqual(report["headline"]["coverage"]["unpriced_count"], 1)  # the native SOL row
        self.assertEqual({row["mint"] for row in report["rows"]}, {"M2", "M1", "M0", SOL_MINT})

    def test_huge_wallet_is_capped_not_hung(self):
        balances = [token(f"M{i}") for i in range(400)]
        market = {f"M{i}": {"symbol": f"T{i}", "name": f"T{i}", "price_usd": 1} for i in range(400)}
        report = build_report(WALLET, make_deps(balances, market, cap=2, jup=0, sol_amount=0))
        self.assertEqual(report["token_count"], 401)  # 400 token accounts plus native SOL row
        self.assertTrue(report["truncated"])
        self.assertGreater(report["not_estimated"]["skipped"], 0)

    def test_zero_token_wallet_is_a_valid_report(self):
        report = build_report(WALLET, make_deps([], {}, sol_amount=0))
        self.assertTrue(report["ok"])
        self.assertEqual(report["headline"]["nominal_usd"], 0)
        self.assertEqual(report["rows"], [])

    def test_one_market_failure_does_not_fail_entire_report(self):
        market = {"MintB": {"symbol": "B", "name": "B", "price_usd": 1}}
        report = build_report(WALLET, make_deps([token("MintB")], market, jup=0, fail="MintB"))
        self.assertEqual(report["rows"][0]["verdict"], "no-market")

    def test_rpc_failure_maps_to_upstream_busy(self):
        deps = make_deps([], {})
        deps.solana.error = HttpError(503, "down")
        with self.assertRaises(ReportError) as caught:
            build_report(WALLET, deps)
        self.assertEqual(caught.exception.code, "upstream_busy")

    def test_solana_429_maps_to_rate_limited(self):
        deps = make_deps([], {})
        deps.solana.error = HttpError(429, "slow down")
        with self.assertRaises(ReportError) as caught:
            build_report(WALLET, deps)
        self.assertEqual(caught.exception.code, "rate_limited")


class PriceSanityTests(unittest.TestCase):
    def test_two_coingecko_price_sources_that_disagree_are_not_turned_into_a_gain(self):
        class DisagreeingGecko(FakeGecko):
            def pools(self, mint):
                rows = super().pools(mint)
                rows[0]["price_usd"] = self.market[mint]["price_usd"] * 10
                return rows

        market = {"MintB": {"symbol": "B", "name": "B", "price_usd": 1}}
        deps = make_deps([token("MintB", 100)], market, sol_amount=0, http=FakeHttp(quote_for=()))
        deps.coingecko.__class__ = DisagreeingGecko
        report = build_report(WALLET, deps)
        row = report["rows"][0]
        self.assertIsNone(row["realizable_usd"])
        self.assertEqual(row["verdict"], "unknown")
        self.assertIn("price_disagreement", [reason["code"] for reason in row["reasons"]])
        # The disputed token is excluded; the unpriced SOL row is counted as
        # unpriced rather than as an excluded estimate.
        self.assertEqual(report["headline"]["coverage"]["excluded_count"], 1)
        self.assertEqual(report["headline"]["coverage"]["unpriced_count"], 1)
        self.assertEqual(report["headline"]["realizable_usd"], 0)


class RouteAndPriceTests(unittest.TestCase):
    def test_a_collapsed_whale_quote_floors_the_position_at_the_best_quote(self):
        market = {"MintA": {"symbol": "A", "name": "A", "price_usd": 1}}
        http = FakeHttp(collapse_above=400_000_000_000)  # 25% quote fills, 50% and 100% do not
        report = build_report(WALLET, make_deps([token("MintA", 1_000_000)], market, sol_amount=0, http=http))
        row = report["rows"][0]
        outs = [leg["out_usd"] for leg in row["ladder"]]
        self.assertEqual(outs[0], outs[1])
        self.assertEqual(outs[1], outs[2])
        self.assertTrue(row["route_limited"])
        self.assertEqual(row["best_size_pct"], 25)
        self.assertEqual(row["realizable_usd"], outs[0])
        self.assertIn("route_limited", [reason["code"] for reason in row["reasons"]])

    def test_the_finer_quote_grid_can_value_the_position_above_every_ladder_rung(self):
        market = {"MintA": {"symbol": "A", "name": "A", "price_usd": 1}}
        # 10% fills, 25% and above collapse: quoting only the ladder sizes would
        # have valued this position at the collapsed 100% quote.
        http = FakeHttp(collapse_above=200_000_000, collapse_share=0.01)
        report = build_report(WALLET, make_deps([token("MintA", 1_000)], market, sol_amount=0, http=http))
        row = report["rows"][0]
        self.assertEqual(row["best_size_pct"], 10)
        self.assertTrue(row["route_limited"])
        self.assertAlmostEqual(row["realizable_usd"], 95.0, places=2)
        # The 100 % rung carries the confirmed best sale; the smaller rung keeps
        # its own (worse) quote rather than being invented upward.
        self.assertEqual(row["ladder"][-1]["floored_by_pct"], 10)
        self.assertEqual(row["ladder"][0]["out_usd"], 2.5)

    def test_a_screen_price_far_above_a_live_small_sale_is_flagged(self):
        market = {"MintA": {"symbol": "A", "name": "A", "price_usd": 1}}
        # Every quote returns half the screen value: the price, not only the exit, is wrong.
        report = build_report(WALLET, make_deps([token("MintA", 10_000)], market, sol_amount=0,
                                                http=FakeHttp(share=0.5)))
        row = report["rows"][0]
        self.assertTrue(row["price_suspect"])
        self.assertAlmostEqual(row["probe"]["price_usd"], 0.5, places=2)
        self.assertIn("price_suspect", [reason["code"] for reason in row["reasons"]])
        self.assertEqual(row["price_source"], "market")

    def test_a_price_taken_from_a_pool_is_labelled(self):
        market = {"MintA": {"symbol": "A", "name": "A", "price_usd": None}}  # no batch price at all
        deps = make_deps([token("MintA", 100)], market, sol_amount=0, jup=0)
        deps.coingecko.pools = lambda mint: [{"name": "A / SOL", "reserve_usd": 50_000, "price_usd": 1,
                                              "volume_h24_usd": 1_000, "quote_mint": SOL_MINT}]
        report = build_report(WALLET, deps)
        row = report["rows"][0]
        self.assertEqual(row["price_source"], "pool")
        self.assertEqual(row["price_usd"], 1)  # the pool's own quote


class QuoteBudgetTests(unittest.TestCase):
    def test_only_the_largest_holdings_are_quoted(self):
        balances = [token(f"M{i}", 10) for i in range(5)]
        market = {f"M{i}": {"symbol": f"T{i}", "name": f"T{i}", "price_usd": i + 1} for i in range(5)}
        http = FakeHttp(quote_for=[f"M{i}" for i in range(5)])
        report = build_report(WALLET, make_deps(balances, market, cap=5, jup=2, sol_amount=0, http=http))
        quoted = {row["mint"] for row in report["rows"] if row["router"]}
        self.assertEqual(len(quoted), 2)
        self.assertEqual({row["mint"] for row in report["rows"] if row["method"] == "router"}, quoted)


if __name__ == "__main__":
    unittest.main()


class PortfolioSimulationTests(unittest.TestCase):
    def test_every_covered_row_has_a_simulation_step_and_the_totals_balance(self):
        balances = [token("MintA", 1_000), token("MintB", 2_000)]
        market = {"MintA": {"symbol": "A", "name": "A", "price_usd": 1},
                  "MintB": {"symbol": "B", "name": "B", "price_usd": 2, "reserve_usd": 800_000}}
        report = build_report(WALLET, make_deps(balances, market, sol_amount=0))
        sim = report["simulation"]
        self.assertEqual(sim["kind"], "realexit-exit-simulation")
        covered = [row for row in report["rows"] if row["realizable_usd"] is not None]
        self.assertEqual(len(sim["steps"]), len(covered))
        self.assertEqual(sim["covered_rows"], len(covered))
        self.assertTrue(all(row.get("simulation") for row in covered))
        nominal = sum(step["nominal_usd"] for step in sim["steps"])
        self.assertAlmostEqual(sim["sold_nominal_usd"] + sim["residual_nominal_usd"], nominal, places=2)
        self.assertAlmostEqual(report["headline"]["portfolio_usd"], sim["proceeds_usd"], places=2)
        self.assertLessEqual(sim["proceeds_usd"], sim["sold_nominal_usd"] + 1e-6)
        self.assertEqual([step["order"] for step in sim["steps"]],
                         list(range(1, len(sim["steps"]) + 1)))

    def test_the_sequence_never_pays_more_than_selling_each_position_alone(self):
        # Both rows name the same pool: selling them one after another must not
        # hand each of them the full pool.
        shared = {"name": "SHARED / USDC", "address": "shared", "reserve_usd": 200_000,
                  "price_usd": 1, "volume_h24_usd": 10_000, "created_at": None, "quote_mint": USDC_MINT}
        class SharedGecko(FakeGecko):
            def pools(self, mint):
                if mint == SOL_MINT:
                    return []
                return [dict(shared, price_usd=self.market.get(mint, {}).get("price_usd"))]
        balances = [token("MintA", 50_000), token("MintB", 50_000)]
        market = {"MintA": {"symbol": "A", "name": "A", "price_usd": 1, "reserve_usd": 200_000},
                  "MintB": {"symbol": "B", "name": "B", "price_usd": 1, "reserve_usd": 200_000}}
        deps = Dependencies(FakeRpc(balances, {"mint": SOL_MINT, "amount": 0, "decimals": 9, "program": "native"}),
                            SharedGecko(market), FakeHttp(quote_for=()), TtlCache(":memory:"),
                            jupiter_base="https://jup.test", analyze_max=12, jupiter_max=0)
        report = build_report(WALLET, deps)
        sim = report["simulation"]
        self.assertLess(sim["proceeds_usd"], sim["independent_usd"])
        self.assertTrue(any(step["shared_pool"] for step in sim["steps"]))


class SimulationBreakdownTests(unittest.TestCase):
    def test_the_headline_gap_is_its_parts(self):
        balances = [token("MintA", 1_000), token("MintB", 2_000)]
        market = {"MintA": {"symbol": "A", "name": "A", "price_usd": 1},
                  "MintB": {"symbol": "B", "name": "B", "price_usd": 2, "reserve_usd": 800_000}}
        report = build_report(WALLET, make_deps(balances, market, sol_amount=0))
        headline, sim = report["headline"], report["simulation"]
        parts = (headline["method_gap_usd"] + headline["sequencing_cost_usd"]
                 + (sim.get("unconverted_usd") or 0))
        self.assertAlmostEqual(parts, headline["portfolio_gap_usd"], delta=1.0)
        self.assertTrue(sim.get("caveat"))
        self.assertIn("does not establish", sim["caveat"])
