"""CoinGecko on-chain data adapter and public GeckoTerminal fallback."""
from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import quote

from .cache import TtlCache
from .config import CACHE_TTLS, COINGECKO_API_KEY, COINGECKO_BASE, GECKOTERMINAL_BASE
from .http import HttpError, JsonClient, url_with_query


def _number(value):
    try:
        return float(value) if value is not None else None
    except (ValueError, TypeError):
        return None


def _attributes(item):
    return item.get("attributes", {}) if isinstance(item, dict) else {}


class CoinGeckoClient:
    def __init__(self, client: JsonClient, cache: TtlCache, *, api_key=COINGECKO_API_KEY,
                 base=COINGECKO_BASE, gecko_base=GECKOTERMINAL_BASE):
        self.client, self.cache = client, cache
        self.api_key, self.base, self.gecko_base = api_key, base.rstrip("/"), gecko_base.rstrip("/")

    def _headers(self):
        return {"x-cg-pro-api-key": self.api_key} if self.api_key else {}

    def tokens_multi(self, mints):
        result = {}
        unique = list(dict.fromkeys(mints))
        for start in range(0, len(unique), 25):
            chunk = unique[start:start + 25]
            if not chunk:
                continue
            key = ("cg-multi", tuple(chunk))
            cached = self.cache.get(key)
            if cached is None:
                url = f"{self.base}/onchain/networks/solana/tokens/multi/{','.join(quote(x, safe='') for x in chunk)}"
                raw = self.client.get(url, headers=self._headers())
                cached = [self._parse_multi(row) for row in raw.get("data", [])]
                self.cache.set(key, cached, CACHE_TTLS["price"])
            for row in cached:
                if row.get("mint"):
                    result[row["mint"]] = row
        return result

    @staticmethod
    def _parse_multi(item):
        a = _attributes(item)
        return {
            "mint": a.get("address"), "price_usd": _number(a.get("price_usd")),
            "reserve_usd": _number(a.get("total_reserve_in_usd")),
            "volume_h24_usd": _number((a.get("volume_usd") or {}).get("h24")),
            "fdv_usd": _number(a.get("fdv_usd")), "symbol": a.get("symbol"),
            "name": a.get("name"), "logo": a.get("image_url"),
            "coingecko_coin_id": a.get("coingecko_coin_id"),
        }

    def pools(self, mint):
        key = ("pools", mint)
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        if self.api_key:
            url = f"{self.base}/onchain/networks/solana/tokens/{quote(mint, safe='')}/pools?page=1"
            try:
                raw = self.client.get(url, headers=self._headers())
                rows = [self._parse_cg_pool(item) for item in raw.get("data", [])]
                rows = [row for row in rows if row.get("price_usd") is not None and row["price_usd"] > 0]
                if not rows:
                    rows = self._gecko_pools(mint)
            except HttpError:
                rows = self._gecko_pools(mint)
        else:
            rows = self._gecko_pools(mint)
        rows.sort(key=lambda x: x.get("reserve_usd") or 0, reverse=True)
        self.cache.set(key, rows, CACHE_TTLS["pools"])
        return rows

    @staticmethod
    def _parse_cg_pool(item):
        a = _attributes(item)
        vol = a.get("volume_usd") or {}
        relationships = item.get("relationships") or {}
        base_id = ((relationships.get("base_token") or {}).get("data") or {}).get("id", "")
        quote_id = ((relationships.get("quote_token") or {}).get("data") or {}).get("id", "")
        return {
            "address": a.get("address"), "name": a.get("name"),
            "reserve_usd": _number(a.get("reserve_in_usd")),
            "volume_h24_usd": _number(vol.get("h24")),
            "price_usd": _number(a.get("token_price_usd")),
            "created_at": a.get("pool_created_at"),
            "base_mint": base_id.split("_", 1)[-1] if base_id else None,
            "quote_mint": quote_id.split("_", 1)[-1] if quote_id else None,
            "base_price_usd": _number(a.get("base_token_price_usd")),
            "quote_price_usd": _number(a.get("quote_token_price_usd")),
        }

    def _gecko_pools(self, mint):
        url = f"{self.gecko_base}/networks/solana/tokens/{quote(mint, safe='')}/pools"
        raw = self.client.get(url)
        included = {item.get("id"): _attributes(item) for item in raw.get("included", []) if isinstance(item, dict)}
        rows = []
        for item in raw.get("data", []):
            a = _attributes(item)
            relationships = item.get("relationships") or {}
            base_data = (relationships.get("base_token") or {}).get("data") or {}
            quote_data = (relationships.get("quote_token") or {}).get("data") or {}
            base_id, quote_id = base_data.get("id", ""), quote_data.get("id", "")
            if base_id.endswith(mint):
                price = _number(a.get("base_token_price_usd"))
            elif quote_id.endswith(mint):
                price = _number(a.get("quote_token_price_usd"))
            else:
                # The public endpoint does not provide token_price_usd. If
                # orientation is missing, don't guess which side is the mint.
                price = _number(a.get("token_price_usd"))
            vol = a.get("volume_usd") or {}
            rows.append({
                "address": a.get("address"), "name": a.get("name") or included.get(item.get("id"), {}).get("name"),
                "reserve_usd": _number(a.get("reserve_in_usd")),
                "volume_h24_usd": _number(vol.get("h24")), "price_usd": price,
                "created_at": a.get("pool_created_at"),
                "base_mint": base_id.split("_", 1)[-1] if base_id else None,
                "quote_mint": quote_id.split("_", 1)[-1] if quote_id else None,
                "base_price_usd": _number(a.get("base_token_price_usd")),
                "quote_price_usd": _number(a.get("quote_token_price_usd")),
            })
        return [row for row in rows if row.get("price_usd") is not None and row["price_usd"] > 0]

    def token_meta_public(self, mint):
        """Symbol / name / logo from GeckoTerminal when no CoinGecko key is set.

        The batch price endpoint needs a key, so without one every row would read
        "UNKNOWN" — which looks broken. This is one call per analyzed token, so
        only call it for tokens that reach the analysis set.
        """
        key = ("gt-token", mint)
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        if getattr(self, "_gt_meta_disabled", False):
            return None
        try:
            raw = self.client.get(f"{self.gecko_base}/networks/solana/tokens/{quote(mint, safe='')}")
        except HttpError as exc:
            if exc.status == 429:  # public API allows ~30 calls a minute
                self._gt_meta_disabled = True
            return None
        a = _attributes(raw.get("data", {}))
        result = {"mint": a.get("address") or mint, "symbol": a.get("symbol"), "name": a.get("name"),
                  "price_usd": _number(a.get("price_usd")), "logo": a.get("image_url")}
        self.cache.set(key, result, CACHE_TTLS["info"])
        return result

    def token_info(self, mint):
        key = ("info", mint)
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        if not self.api_key:
            return None
        try:
            raw = self.client.get(f"{self.base}/onchain/networks/solana/tokens/{quote(mint, safe='')}/info", headers=self._headers())
        except HttpError:
            return None
        a = _attributes(raw.get("data", {}))
        holders = a.get("holders") or {}
        distribution = holders.get("distribution_percentage") or {}
        image = a.get("image") or {}
        result = {
            "mint_authority": _yes_no(a.get("mint_authority")),
            "freeze_authority": _yes_no(a.get("freeze_authority")),
            "top10_pct": _number(distribution.get("top_10")),
            "holders": _integer(holders.get("count")),
            "honeypot": a.get("is_honeypot") or "unknown",
            "gt_score": _number(a.get("gt_score")), "logo": image.get("small"),
        }
        self.cache.set(key, result, CACHE_TTLS["info"])
        return result

    def top_holders(self, mint):
        key = ("holders", mint)
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        if not self.api_key:
            return None
        try:
            raw = self.client.get(f"{self.base}/onchain/networks/solana/tokens/{quote(mint, safe='')}/top_holders", headers=self._headers())
        except HttpError as exc:
            if exc.status == 404:
                return None
            return None
        rows = []
        for item in raw.get("data", []):
            a = _attributes(item)
            rows.extend(a.get("holders") or [])
        result = rows or None
        self.cache.set(key, result, CACHE_TTLS["holders"])
        return result

    def simple_price(self, ids, currencies=("usd",)):
        ids = sorted({x for x in ids if x})
        if not ids:
            return {}
        key = ("simple-price", tuple(ids), tuple(currencies))
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        url = url_with_query(f"{self.base}/simple/price", {"ids": ",".join(ids), "vs_currencies": ",".join(currencies)})
        result = self.client.get(url, headers=self._headers())
        self.cache.set(key, result, CACHE_TTLS["price"])
        return result


def _yes_no(value):
    if value in ("yes", True):
        return True
    if value in ("no", False):
        return False
    return None


def _integer(value):
    try:
        return int(value) if value is not None else None
    except (ValueError, TypeError):
        return None


def pool_age_days(created_at, now=None):
    if not created_at:
        return None
    try:
        created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        now = now or datetime.now(timezone.utc)
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        return max(0, (now - created).total_seconds() / 86400)
    except (ValueError, TypeError):
        return None
