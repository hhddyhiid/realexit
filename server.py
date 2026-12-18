"""RealExit Flask service: a read-only Solana wallet exit estimate."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from realexit import ReportError, build_report
from realexit.cache import TtlCache
from realexit.coingecko import CoinGeckoClient
from realexit.config import (ANALYZE_MAX, BUILD_ID, CACHE_PATH, COINGECKO_API_KEY, HTTP_TIMEOUT,
                             JUPITER_BASE, JUPITER_MAX_TOKENS, POOLS_CHECK_MAX, ROOT, SOLANA_RPCS,
                             VERSION)
from realexit.demo import DEMO_WALLETS
from realexit.http import HttpError, JsonClient
from realexit.report import Dependencies
from realexit.solana import RpcClient

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(message)s")


def make_dependencies():
    cache = TtlCache(CACHE_PATH)
    http = JsonClient(timeout=HTTP_TIMEOUT)
    solana = RpcClient(SOLANA_RPCS, http)
    gecko = CoinGeckoClient(http, cache)
    return Dependencies(solana, gecko, http, cache, jupiter_base=JUPITER_BASE,
                        analyze_max=ANALYZE_MAX, jupiter_max=JUPITER_MAX_TOKENS,
                        pools_max=POOLS_CHECK_MAX)


deps = make_dependencies()
app = Flask(__name__, static_folder="static", static_url_path="")
# jsonify sorts keys by default, which reorders the calibration's size bands
# (an alphabetical "≤ $10k" lands last). The evidence is published in its own
# order so the page reads it the way it was measured.
app.json.sort_keys = False


def is_solana_address(value: str) -> bool:
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    if not 32 <= len(value) <= 44:
        return False
    number = 0
    for char in value:
        if char not in alphabet:
            return False
        number = number * 58 + alphabet.index(char)
    leading_zeroes = len(value) - len(value.lstrip("1"))
    return len(number.to_bytes((number.bit_length() + 7) // 8, "big")) + leading_zeroes == 32


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/health")
def health():
    return jsonify({"ok": True, "service": "realexit", "version": VERSION, "build": BUILD_ID,
                    "coingecko_key": bool(COINGECKO_API_KEY), "cache": deps.cache.stats()})


CALIBRATION_PATH = Path(os.getenv("CALIBRATION_PATH", str(ROOT / "docs" / "evidence" / "calibration-latest.json")))
SIMULATION_PATH = Path(os.getenv("SIMULATION_PATH", str(ROOT / "docs" / "evidence" / "exit-simulation-latest.json")))


@app.get("/validation")
def validation():
    return send_from_directory(app.static_folder, "validation.html")


@app.get("/blog")
@app.get("/blog/")
def blog():
    """The build-notes article (Long Tail Bonus Bounty entry). Assets live under static/blog/assets/."""
    return send_from_directory(os.path.join(app.static_folder, "blog"), "index.html")


@app.get("/api/validation")
def api_validation():
    """The published calibration run. Served as-is so the page and the README
    quote the same file, and the file itself is what `--verify` checks."""
    try:
        evidence = json.loads(CALIBRATION_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return jsonify({"ok": False, "error": {"code": "no_calibration",
                                               "message": "No calibration run is published in this build."}}), 404
    except (OSError, ValueError):
        app.logger.exception("calibration file unreadable")
        return jsonify({"ok": False, "error": {"code": "bad_calibration",
                                               "message": "The calibration evidence could not be read."}}), 500
    return jsonify({"ok": True, "evidence": evidence})


@app.get("/api/simulation")
def api_simulation():
    """The saved portfolio simulation, exactly as it was produced.

    `ops/simulate_exit.py --verify` replays this file without the app or a
    network, so the page and the README cannot quote a number the model does
    not reproduce.
    """
    try:
        evidence = json.loads(SIMULATION_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return jsonify({"ok": False, "error": {"code": "no_simulation",
                                                "message": "No exit simulation is published in this build."}}), 404
    except (OSError, ValueError):
        app.logger.exception("simulation file unreadable")
        return jsonify({"ok": False, "error": {"code": "bad_simulation",
                                                "message": "The simulation evidence could not be read."}}), 500
    return jsonify({"ok": True, "simulation": evidence})


@app.get("/api/demo")
def demo():
    return jsonify({"ok": True, "wallets": DEMO_WALLETS})


@app.get("/api/report")
def report():
    wallet = (request.args.get("wallet") or "").strip()
    if not is_solana_address(wallet):
        return jsonify({"ok": False, "error": {"code": "bad_wallet", "message": "Enter a valid Solana wallet address."}}), 400
    try:
        return jsonify(build_report(wallet, deps))
    except ReportError as exc:
        app.logger.warning("report failed wallet=%s code=%s", wallet[:6], exc.code, exc_info=True)
        status = {"bad_wallet": 400, "wallet_not_found": 404, "upstream_busy": 503,
                  "rate_limited": 429, "internal": 500}.get(exc.code, 500)
        return jsonify({"ok": False, "error": {"code": exc.code, "message": exc.message}}), status
    except HttpError as exc:
        code, status, message = (("rate_limited", 429, "A data provider is rate limited. Try again shortly.")
                                 if exc.status == 429 else ("upstream_busy", 503, "An upstream data provider is temporarily busy."))
        return jsonify({"ok": False, "error": {"code": code, "message": message}}), status
    except Exception:
        app.logger.exception("report failed wallet=%s", wallet[:6])
        return jsonify({"ok": False, "error": {"code": "internal", "message": "We could not build this report. Please try again."}}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8080")), debug=False)
