"""Thread-safe memory + SQLite TTL cache with hashed keys."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from pathlib import Path


_instances = 0
_instances_lock = threading.Lock()


class TtlCache:
    def __init__(self, path: str | Path = ":memory:", clock=time.time):
        self.path, self.clock = str(path), clock
        self.uri = self.path == ":memory:"
        if self.uri:
            # A counter, not id(self): CPython reuses ids, and a reused id would
            # silently share one in-memory cache between two "independent"
            # instances (it made a test read another test's cached quotes).
            global _instances
            with _instances_lock:
                _instances += 1
                self.path = f"file:realexit-{_instances}?mode=memory&cache=shared"
        self.lock = threading.RLock()
        self.memory: dict[str, tuple[float, object]] = {}
        self.hits = self.misses = 0
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._anchor = self._connect() if self.uri else None
        with self._connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, expires REAL NOT NULL, value TEXT NOT NULL)")

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10, check_same_thread=False, uri=self.uri)
        db.execute("PRAGMA journal_mode=WAL")
        return db

    @staticmethod
    def _key(key) -> str:
        raw = json.dumps(key, sort_keys=True, separators=(",", ":"), default=str).encode()
        return hashlib.sha256(raw).hexdigest()

    def get(self, key):
        hashed, now = self._key(key), self.clock()
        with self.lock:
            item = self.memory.get(hashed)
            if item:
                if item[0] > now:
                    self.hits += 1
                    return item[1]
                self.memory.pop(hashed, None)
            with self._connect() as db:
                row = db.execute("SELECT expires,value FROM cache WHERE key=?", (hashed,)).fetchone()
            if row and row[0] > now:
                value = json.loads(row[1])
                self.memory[hashed] = (row[0], value)
                self.hits += 1
                return value
            if row:
                with self._connect() as db:
                    db.execute("DELETE FROM cache WHERE key=?", (hashed,))
            self.misses += 1
            return None

    def set(self, key, value, ttl: float):
        hashed, expires = self._key(key), self.clock() + max(0, ttl)
        encoded = json.dumps(value, separators=(",", ":"), default=str)
        with self.lock:
            self.memory[hashed] = (expires, value)
            with self._connect() as db:
                db.execute("INSERT OR REPLACE INTO cache(key,expires,value) VALUES(?,?,?)", (hashed, expires, encoded))

    def stats(self):
        with self.lock:
            return {"hits": self.hits, "misses": self.misses}
