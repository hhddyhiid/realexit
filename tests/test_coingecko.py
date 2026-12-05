import json
import unittest
from pathlib import Path
from realexit.cache import TtlCache
from realexit.coingecko import CoinGeckoClient
from realexit.http import HttpError

FIXTURES = Path(__file__).parent / "fixtures"
def fixture(name): return json.loads((FIXTURES / name).read_text())

class FakeHttp:
    def __init__(self, mapping): self.mapping, self.calls = mapping, 0
    def get(self, url, headers=None):
        self.calls += 1
        for key, value in self.mapping.items():
            if key in url:
                if isinstance(value, Exception): raise value
                return value
        raise AssertionError("unexpected URL: " + url)

class CoinGeckoTests(unittest.TestCase):
    def test_multi_pool_orientation_info_and_holders_parse_recorded_fixtures(self):
        http = FakeHttp({"/multi/": fixture("tokens_multi.json"), "/pools?page=1": fixture("pools.json"),
                         "/info": fixture("token_info.json"), "/top_holders": fixture("top_holders.json")})
        client = CoinGeckoClient(http, TtlCache(":memory:"), api_key="test", base="https://pro/api/v3")
        multi = client.tokens_multi(["TokenMint111111111111111111111111111111111"])
        self.assertEqual(multi["TokenMint111111111111111111111111111111111"]["price_usd"], 1.25)
        self.assertEqual(multi["TokenMint111111111111111111111111111111111"]["symbol"], "TEST")
        pools = client.pools("TokenMint111111111111111111111111111111111")
        self.assertEqual(pools[0]["price_usd"], 1.25)  # requested token price, not quote token
        self.assertEqual(pools[0]["reserve_usd"], 20000)
        info = client.token_info("TokenMint111111111111111111111111111111111")
        self.assertIs(info["mint_authority"], True)
        self.assertEqual(info["top10_pct"], 60.8)
        self.assertEqual(client.top_holders("TokenMint111111111111111111111111111111111")[0]["address"], "Holder111")

    def test_top_holders_404_degrades_to_null(self):
        http = FakeHttp({"/top_holders": HttpError(404, "missing")})
        client = CoinGeckoClient(http, TtlCache(":memory:"), api_key="test", base="https://pro/api/v3")
        self.assertIsNone(client.top_holders("mint"))

    def test_geckoterminal_fallback_normalizes_shape_and_orientation(self):
        http = FakeHttp({"/networks/solana/tokens/tokenmint/pools": fixture("geckoterminal_pools.json")})
        client = CoinGeckoClient(http, TtlCache(":memory:"), api_key="", gecko_base="https://gt/api/v2")
        row = client.pools("tokenmint")[0]
        self.assertEqual(row["price_usd"], 1.2)
        self.assertEqual(row["reserve_usd"], 18000)
        self.assertEqual(row["volume_h24_usd"], 625)

    def test_upstream_429_remains_identifiable(self):
        http = FakeHttp({"/multi/": HttpError(429, "slow")})
        client = CoinGeckoClient(http, TtlCache(":memory:"), api_key="test", base="https://pro/api/v3")
        with self.assertRaises(HttpError) as caught:
            client.tokens_multi(["mint"])
        self.assertEqual(caught.exception.status, 429)


if __name__ == "__main__": unittest.main()
