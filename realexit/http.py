"""Small injectable JSON HTTP client with bounded retries."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from urllib.parse import urlencode


class HttpError(RuntimeError):
    def __init__(self, status: int | None, body: str = "", message: str | None = None):
        self.status = status
        self.body = body[:1000]
        super().__init__(message or f"upstream HTTP {status or 'error'}")


class JsonClient:
    def __init__(self, timeout: float = 12, opener=None, retries: int = 2, sleeper=time.sleep):
        self.timeout, self.opener, self.retries, self.sleeper = timeout, opener or urllib.request.urlopen, retries, sleeper
        self.calls = 0

    def request(self, method: str, url: str, *, headers=None, json_body=None):
        payload = None if json_body is None else json.dumps(json_body).encode("utf-8")
        base_headers = {"accept": "application/json", "user-agent": "RealExit/0.2 (+https://coingecko.com)"}
        if payload is not None:
            base_headers["content-type"] = "application/json"
        base_headers.update(headers or {})
        last = None
        for attempt in range(self.retries + 1):
            self.calls += 1
            req = urllib.request.Request(url, data=payload, headers=base_headers, method=method.upper())
            try:
                with self.opener(req, timeout=self.timeout) as response:
                    raw = response.read()
                try:
                    return json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise HttpError(None, raw.decode("utf-8", "replace"), "upstream returned invalid JSON") from exc
            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", "replace")
                last = HttpError(exc.code, body)
                if exc.code != 429 and not (500 <= exc.code <= 599):
                    raise last from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last = HttpError(None, str(exc), "upstream connection failed")
            if attempt < self.retries:
                self.sleeper(0.15 * (2 ** attempt))
        raise last or HttpError(None)

    def get(self, url: str, *, headers=None):
        return self.request("GET", url, headers=headers)

    def post(self, url: str, body: dict, *, headers=None):
        return self.request("POST", url, headers=headers, json_body=body)


def url_with_query(url: str, params: dict) -> str:
    return url + ("&" if "?" in url else "?") + urlencode(params)
