"""Bounded HTTPS fetcher for evidence re-validation and publisher-document capture (NETWORK).

Allowlist: Hugging Face hosts, plus `arxiv.org` restricted to versioned `/abs|html|pdf/<id>v<N>` paths (publisher
technical reports). HTTPS only, ≤5 redirects re-checked against the allowlist, per-response byte cap, per-run request
budget, timeouts. Never executes or interprets fetched content; callers hash and compare bytes.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Self
from urllib.parse import urlsplit

import httpx

__all__ = ["BoundedFetcher", "FetchError", "Fetcher", "allowed_url"]

_HF = re.compile(r"^(huggingface\.co|([a-z0-9-]+\.)*hf\.co|([a-z0-9-]+\.)*huggingface\.co)$")
_ARXIV_PATH = re.compile(r"^/(abs|html|pdf)/\d{4}\.\d{4,5}v[1-9]\d{0,2}/?$")
Fetcher = Callable[[str], tuple[int, bytes]]


class FetchError(Exception):
    pass


def allowed_url(url: str) -> bool:
    u = urlsplit(url)
    host = (u.hostname or "").lower()
    if u.scheme != "https" or u.username or u.password or u.port not in (None, 443):
        return False
    return bool(_HF.match(host)) or (host == "arxiv.org" and bool(_ARXIV_PATH.match(u.path)))


@dataclass
class BoundedFetcher:
    max_bytes: int = 4_000_000
    max_requests: int = 200
    timeout_s: float = 20.0
    requests: int = 0
    bytes_read: int = 0
    _client: httpx.Client | None = field(default=None, repr=False)

    def __enter__(self) -> Self:
        self._client = httpx.Client(timeout=httpx.Timeout(self.timeout_s), follow_redirects=False,
                                    headers={"User-Agent": "modelveto-verify/0.3", "Accept-Encoding": "identity"})
        return self

    def __exit__(self, *exc: object) -> None:
        if self._client is not None:
            self._client.close()

    def __call__(self, url: str) -> tuple[int, bytes]:
        assert self._client is not None, "use as a context manager"
        for _ in range(6):
            if not allowed_url(url):
                raise FetchError(f"refusing URL outside the allowlist: {url[:200]}")
            if self.requests >= self.max_requests:
                raise FetchError("request budget exhausted")
            self.requests += 1
            with self._client.stream("GET", url) as r:
                if r.status_code in (301, 302, 303, 307, 308):
                    url = str(httpx.URL(url).join(r.headers.get("location", "")))
                    continue
                body = bytearray()
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) > self.max_bytes:
                        raise FetchError(f"byte cap exceeded for {url[:200]}")
                self.bytes_read += len(body)
                return r.status_code, bytes(body)
        raise FetchError("too many redirects")
