"""Public-deployment resource limits for the REST API (single process, in memory, no extra infrastructure).

- `Limits`: every bound in one place; `Limits.from_env(public)` gives strict defaults in public mode and generous ones
  for local use (rate limiting is off locally).
- `client_key`: the address a request is charged to. Forwarding headers are untrusted: with `trusted_proxy_hops=N`
  the key is the N-th address from the RIGHT of X-Forwarded-For (the one appended by our own proxy chain), so
  addresses a client writes into the header itself are ignored. With N=0 the TCP peer is used.
- `RateLimiter`: token buckets per client key (bounded LRU of keys) plus one global bucket.
- `Gate`: global bound on expensive operations in flight (running + queued for the single graph worker). A slot is
  released when the work actually finishes, not when the request gives up waiting, so timed-out work still counts.
- `CertificateStore`: exported bundles are deduplicated per decision, expire after a TTL, are capped in count and size,
  and are swept on startup and on every export; only directories with the exporter's own name pattern are deleted.
"""

from __future__ import annotations

import ipaddress
import os
import re
import shutil
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

__all__ = ["CertificateStore", "Gate", "Limits", "RateLimiter", "client_key"]

BUNDLE_NAME = re.compile(r"^[0-9a-f]{24}-\d{8}T\d{6}Z$")  # operations.export_certificate naming


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    value = int(raw)
    if value < 0:
        raise ValueError(f"{name} must be >= 0")
    return value


@dataclass(frozen=True)
class Limits:
    rate_per_min: int = 0             # per client; 0 disables rate limiting
    rate_burst: int = 20
    global_rate_per_min: int = 0      # all clients together; 0 disables
    max_inflight: int = 16            # expensive operations running + queued
    op_timeout_s: float = 120.0       # request gives up waiting (the worker cannot interrupt a Relate query)
    trusted_proxy_hops: int = 0
    max_body_bytes: int = 256 * 1024
    cert_ttl_s: int = 24 * 3600
    cert_max_bundles: int = 256
    cert_max_bytes: int = 32 * 1024 * 1024       # one exported bundle
    verify_max_bytes: int = 192 * 1024 * 1024    # aggregate bytes read while verifying one bundle
    max_tracked_clients: int = 10_000

    @classmethod
    def from_env(cls, public: bool) -> Limits:
        d = cls.public_defaults() if public else cls()
        return cls(
            rate_per_min=_int("MODELVETO_RATE_PER_MIN", d.rate_per_min),
            rate_burst=_int("MODELVETO_RATE_BURST", d.rate_burst),
            global_rate_per_min=_int("MODELVETO_GLOBAL_RATE_PER_MIN", d.global_rate_per_min),
            max_inflight=max(1, _int("MODELVETO_MAX_INFLIGHT", d.max_inflight)),
            op_timeout_s=float(_int("MODELVETO_OP_TIMEOUT_S", int(d.op_timeout_s))),
            trusted_proxy_hops=_int("MODELVETO_TRUSTED_PROXY_HOPS", d.trusted_proxy_hops),
            max_body_bytes=_int("MODELVETO_MAX_BODY_BYTES", d.max_body_bytes),
            cert_ttl_s=_int("MODELVETO_CERT_TTL_S", d.cert_ttl_s),
            cert_max_bundles=max(1, _int("MODELVETO_CERT_MAX_BUNDLES", d.cert_max_bundles)),
            cert_max_bytes=_int("MODELVETO_CERT_MAX_BYTES", d.cert_max_bytes),
            verify_max_bytes=_int("MODELVETO_VERIFY_MAX_BYTES", d.verify_max_bytes),
        )

    @classmethod
    def public_defaults(cls) -> Limits:
        return cls(rate_per_min=60, rate_burst=20, global_rate_per_min=600, max_inflight=4, op_timeout_s=30.0,
                   trusted_proxy_hops=0, max_body_bytes=64 * 1024, cert_ttl_s=3600, cert_max_bundles=32,
                   cert_max_bytes=8 * 1024 * 1024, verify_max_bytes=16 * 1024 * 1024)


# ------------------------------------------------------------------------------------------- client identity
def _ip(value: str) -> str | None:
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def client_key(scope: dict, trusted_proxy_hops: int) -> str:
    peer = (scope.get("client") or ("unknown", 0))[0]
    if trusted_proxy_hops <= 0:
        return peer
    values = [v.decode("latin-1") for k, v in scope.get("headers") or [] if k == b"x-forwarded-for"]
    chain = [p.strip() for v in values for p in v.split(",") if p.strip()]
    if len(chain) < trusted_proxy_hops:
        return peer  # header missing or shorter than our own proxy chain: never trust it
    return _ip(chain[-trusted_proxy_hops]) or peer


# ------------------------------------------------------------------------------------------- rate limiting
class _Bucket:
    __slots__ = ("stamp", "tokens")

    def __init__(self, tokens: float, stamp: float) -> None:
        self.tokens, self.stamp = tokens, stamp


class RateLimiter:
    def __init__(self, per_min: int, burst: int, global_per_min: int, max_clients: int = 10_000,
                 clock=time.monotonic) -> None:
        self.rate, self.burst = per_min / 60.0, max(1, burst)
        self.global_rate = global_per_min / 60.0
        self.global_burst = max(1, global_per_min // 6)  # ten seconds' worth
        self._clients: OrderedDict[str, _Bucket] = OrderedDict()
        self._global = _Bucket(float(self.global_burst), clock())
        self._max, self._clock, self._lock = max_clients, clock, threading.Lock()

    @property
    def enabled(self) -> bool:
        return self.rate > 0 or self.global_rate > 0

    @staticmethod
    def _take(b: _Bucket, rate: float, burst: int, now: float) -> float:
        """Take one token; return 0 on success, else seconds until a token is available."""
        b.tokens = min(float(burst), b.tokens + (now - b.stamp) * rate)
        b.stamp = now
        if b.tokens >= 1.0:
            b.tokens -= 1.0
            return 0.0
        return (1.0 - b.tokens) / rate

    def check(self, key: str) -> float:
        """0 when allowed; otherwise the Retry-After in seconds. A rejected request consumes nothing."""
        now = self._clock()
        with self._lock:
            if self.rate > 0:
                b = self._clients.get(key)
                if b is None:
                    b = self._clients[key] = _Bucket(float(self.burst), now)
                    while len(self._clients) > self._max:
                        self._clients.popitem(last=False)
                self._clients.move_to_end(key)
                b.tokens = min(float(self.burst), b.tokens + (now - b.stamp) * self.rate)
                b.stamp = now
                if b.tokens < 1.0:
                    return (1.0 - b.tokens) / self.rate
            if self.global_rate > 0:
                wait = self._take(self._global, self.global_rate, self.global_burst, now)
                if wait:
                    return wait
            if self.rate > 0:
                self._clients[key].tokens -= 1.0
            return 0.0


# ------------------------------------------------------------------------------------------- concurrency
class Gate:
    def __init__(self, limit: int) -> None:
        self.limit, self.inflight, self._lock = limit, 0, threading.Lock()

    def try_acquire(self) -> bool:
        with self._lock:
            if self.inflight >= self.limit:
                return False
            self.inflight += 1
            return True

    def release(self) -> None:
        with self._lock:
            self.inflight = max(0, self.inflight - 1)


# ------------------------------------------------------------------------------------------- certificates
def _dir_bytes(path: Path) -> int:
    total = 0
    for p in path.rglob("*"):
        if p.is_file() and not p.is_symlink():
            total += p.stat().st_size
    return total


@dataclass
class _Entry:
    name: str
    created: float
    info: dict


class CertificateStore:
    """Bounded on-disk retention of bundles exported by this process (thread-safe)."""

    def __init__(self, root: Path, *, ttl_s: int, max_bundles: int, max_bytes: int, clock=time.time) -> None:
        self.root, self.ttl, self.max_bundles, self.max_bytes = Path(root), ttl_s, max_bundles, max_bytes
        self._by_decision: OrderedDict[str, _Entry] = OrderedDict()
        self._clock, self._lock = clock, threading.Lock()
        self.root.mkdir(parents=True, exist_ok=True)
        self.sweep()

    def _owned(self) -> list[Path]:
        return [d for d in self.root.iterdir() if d.is_dir() and not d.is_symlink() and BUNDLE_NAME.match(d.name)]

    def sweep(self) -> int:
        """Delete expired bundles (by mtime, including ones left by earlier processes) and forget them."""
        now, removed = self._clock(), 0
        with self._lock:
            for d in self._owned():
                try:
                    if self.ttl and now - d.stat().st_mtime > self.ttl:
                        shutil.rmtree(d, ignore_errors=True)
                        removed += 1
                except OSError:
                    continue
            for k in [k for k, e in self._by_decision.items() if not (self.root / e.name).is_dir()]:
                del self._by_decision[k]
        return removed

    def cached(self, decision_id: str) -> dict | None:
        with self._lock:
            e = self._by_decision.get(decision_id)
            if e and (self.root / e.name).is_dir() and (not self.ttl or self._clock() - e.created <= self.ttl):
                return dict(e.info)
        return None

    def admit(self, decision_id: str, bundle: Path, info: dict) -> dict:
        """Record a freshly exported bundle; enforce the size cap and evict the oldest beyond the count cap."""
        bundle = Path(bundle)
        size = _dir_bytes(bundle)
        if self.max_bytes and size > self.max_bytes:
            shutil.rmtree(bundle, ignore_errors=True)
            raise ValueError(f"certificate bundle exceeds the server's size limit ({self.max_bytes} bytes)")
        with self._lock:
            old = self._by_decision.pop(decision_id, None)
            if old and old.name != bundle.name:
                shutil.rmtree(self.root / old.name, ignore_errors=True)
            self._by_decision[decision_id] = _Entry(bundle.name, self._clock(), dict(info))
            owned = self._owned()  # bundles left by earlier runs count toward the cap too; they are evicted first
            excess = len(owned) - self.max_bundles
            known = {e.name for e in self._by_decision.values()}
            for d in sorted((d for d in owned if d.name not in known), key=lambda d: d.stat().st_mtime):
                if excess <= 0:
                    break
                shutil.rmtree(d, ignore_errors=True)
                excess -= 1
            while excess > 0 and len(self._by_decision) > 1:
                _, e = self._by_decision.popitem(last=False)
                shutil.rmtree(self.root / e.name, ignore_errors=True)
                excess -= 1
        return dict(info)

    def count(self) -> int:
        return len(self._owned())
