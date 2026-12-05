"""Read-only Solana RPC adapter with endpoint rotation."""
from __future__ import annotations

from .config import SOL_MINT, TOKEN_PROGRAMS
from .http import HttpError


class RpcClient:
    def __init__(self, endpoints, client):
        self.endpoints = tuple(endpoints)
        self.client = client

    def _call(self, method, params):
        last = None
        for endpoint in self.endpoints:
            try:
                data = self.client.post(endpoint, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
                if data.get("error"):
                    err = data["error"]
                    raise HttpError(err.get("code"), str(err.get("message", "RPC error")), "Solana RPC request failed")
                if "result" not in data:
                    raise HttpError(None, "missing result", "Solana RPC returned an invalid response")
                return data["result"]
            except Exception as exc:
                last = exc
        if last:
            raise last
        raise HttpError(None, "no RPC endpoints configured", "Solana RPC is unavailable")

    def token_balances(self, wallet, programs=TOKEN_PROGRAMS):
        combined = {}
        for program_id, label in programs:
            result = self._call("getTokenAccountsByOwner", [wallet, {"programId": program_id}, {"encoding": "jsonParsed"}])
            for account in result.get("value", []):
                try:
                    info = account["account"]["data"]["parsed"]["info"]
                    token_amount = info["tokenAmount"]
                    amount = float(token_amount.get("uiAmountString") or 0)
                    mint = info["mint"]
                    if amount <= 0:
                        continue
                    row = combined.setdefault(mint, {"mint": mint, "amount": 0.0, "decimals": int(token_amount["decimals"]), "program": label})
                    row["amount"] += amount
                except (KeyError, TypeError, ValueError):
                    continue
        return list(combined.values())

    def sol_balance(self, wallet):
        result = self._call("getBalance", [wallet, {"commitment": "confirmed"}])
        lamports = result.get("value")
        if lamports is None:
            return None
        return {"mint": SOL_MINT, "amount": int(lamports) / 1_000_000_000, "decimals": 9, "program": "native"}
