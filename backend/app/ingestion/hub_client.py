"""Anonymous, bounded Hugging Face metadata and evidence reads."""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote, urlencode, urljoin, urlsplit

import httpx

from .records import utc_now

HUB = "https://huggingface.co"
REPO_ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)?")
SHA = re.compile(r"[0-9a-f]{40}")
MAX_BODY = 2_000_000
FILE_CAP = 512_000
_REDIRECTS = {301, 302, 303, 307, 308}


def pinned_url(repo: str, sha: str, path: str) -> str:
    if not REPO_ID.fullmatch(repo) or not SHA.fullmatch(sha):
        raise ValueError("Invalid repository or revision")
    if any(not part or part in {".", ".."} for part in path.split("/")) or re.search(
        r"[\\%?#\x00-\x1f\x7f]", path
    ):
        raise ValueError("Unsafe repository path")
    return f"{HUB}/{repo}/resolve/{sha}/{quote(path)}"


def model_url(repo: str, sha: str | None = None) -> str:
    if not REPO_ID.fullmatch(repo) or sha is not None and not SHA.fullmatch(sha):
        raise ValueError("Invalid repository or revision")
    return f"{HUB}/api/models/{repo}" + (f"/revision/{sha}" if sha else "")


@dataclass(frozen=True)
class Capture:
    url: str
    retrieved_at: str
    status: str
    body: bytes | None = None
    http_status: int | None = None

    def json(self):
        return json.loads(self.body) if self.body is not None else None


class HubClient:
    def __init__(
        self, cache: Path, *, offline: bool = False, transport=None, min_interval: float = 0.12,
        max_requests: int = 2_500, max_body_bytes: int = 40_000_000,
    ):
        self.cache = cache
        self.offline = offline
        self.http = httpx.Client(
            timeout=httpx.Timeout(12), follow_redirects=False, trust_env=False, transport=transport,
            limits=httpx.Limits(max_connections=4), headers={"Accept-Encoding": "identity"},
        )
        self._min_interval = min_interval
        self._max_requests = max_requests
        self._max_body_bytes = max_body_bytes
        self._lock = threading.Lock()
        self._next_request = 0.0
        self.requests = 0
        self.transferred = 0
        self.cache_hits = 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.http.close()

    def discovery(self, **params: str | int) -> Capture:
        return self._get(f"{HUB}/api/models?{urlencode(params)}", None, MAX_BODY)

    def model(self, repo: str, sha: str | None = None) -> Capture:
        return self._get(model_url(repo, sha), sha, MAX_BODY)

    def remember_revision(self, repo: str, sha: str, capture: Capture):
        if not self.offline and capture.url == model_url(repo):
            self._save(self._cache_path(model_url(repo, sha), sha), capture)

    def file(self, repo: str, sha: str, path: str) -> Capture:
        is_license = "/" not in path and re.fullmatch(r"(?:LICENSE|LICENCE|COPYING)(?:\.[a-zA-Z0-9]+)?", path)
        if path not in {"README.md", "config.json", "adapter_config.json"} and not is_license:
            raise ValueError("Only approved metadata sources can be read")
        cache_path = f"/api/resolve-cache/models/{repo}/{sha}/{quote(path)}"
        return self._get(pinned_url(repo, sha, path), sha, FILE_CAP, cache_path)

    def _cache_path(self, url: str, sha: str | None) -> Path:
        key = hashlib.sha256(f"{url}\0{sha or ''}".encode()).hexdigest()
        return self.cache / f"{key}.json"

    def _save(self, destination: Path, result: Capture):
        self.cache.mkdir(parents=True, exist_ok=True)
        saved = vars(result) | {"body": result.body.hex() if result.body is not None else None}
        with NamedTemporaryFile(dir=self.cache, delete=False) as handle:
            handle.write(json.dumps(saved).encode())
        Path(handle.name).replace(destination)

    def _get(self, url: str, sha: str | None, cap: int, cache_path: str | None = None) -> Capture:
        destination = self._cache_path(url, sha)
        if destination.exists():
            saved = json.loads(destination.read_bytes())
            with self._lock:
                self.cache_hits += 1
            body = saved.pop("body")
            return Capture(**saved, body=bytes.fromhex(body) if body is not None else None)
        if self.offline:
            return Capture(url, utc_now(), "cache_miss")
        result = self._request(url, sha, cap, cache_path)
        if result.status in {"ok", "missing", "gated", "byte_cap_exceeded", "invalid_encoding"}:
            self._save(destination, result)
        return result

    def _request(self, url: str, sha: str | None, cap: int, cache_path: str | None) -> Capture:
        target = url
        retries = redirects = 0
        deadline = time.monotonic() + 40
        retrieved_at = utc_now()
        while time.monotonic() < deadline:
            with self._lock:
                if self.requests >= self._max_requests or self.transferred >= self._max_body_bytes:
                    return Capture(url, retrieved_at, "run_budget_exceeded")
                time.sleep(max(0, self._next_request - time.monotonic()))
                if time.monotonic() >= deadline:
                    return Capture(url, retrieved_at, "timeout")
                self._next_request = time.monotonic() + self._min_interval
                self.requests += 1
            try:
                with self.http.stream("GET", target) as response:
                    status = response.status_code
                    returned_sha = response.headers.get("x-repo-commit")
                    if sha and returned_sha is not None and returned_sha != sha:
                        return Capture(url, retrieved_at, "revision_mismatch", http_status=status)
                    if status in _REDIRECTS:
                        location = response.headers.get("location")
                        next_url = urlsplit(urljoin(target, location)) if location else None
                        if (
                            not next_url or next_url.scheme != "https" or next_url.netloc != "huggingface.co"
                            or next_url.fragment or next_url.path not in {urlsplit(url).path, cache_path}
                            or redirects >= 3
                        ):
                            return Capture(url, retrieved_at, "redirect_refused", http_status=status)
                        target = next_url.geturl()
                        redirects += 1
                        continue
                    if status == 200:
                        outcome, body = self._read_body(response, cap, deadline)
                        return Capture(url, retrieved_at, outcome, body, status)
                    if status in {401, 403, 404, 410}:
                        outcome = "gated" if status in {401, 403} else "missing"
                        return Capture(url, retrieved_at, outcome, http_status=status)
                    if (status == 429 or status >= 500) and retries < 2:
                        delay = self._retry_delay(response.headers.get("retry-after"), retries)
                        if delay is not None and time.monotonic() + delay < deadline:
                            retries += 1
                            if status == 429:
                                with self._lock:
                                    self._next_request = max(self._next_request, time.monotonic() + delay)
                            time.sleep(delay)
                            continue
                    if status == 429:
                        # Stop issuing new requests from this run when the server asks us to pause longer.
                        with self._lock:
                            self._max_requests = self.requests
                        return Capture(url, retrieved_at, "rate_limited", http_status=status)
                    return Capture(url, retrieved_at, "http_error", http_status=status)
            except httpx.TimeoutException:
                return Capture(url, retrieved_at, "timeout")
            except (httpx.HTTPError, ValueError):
                return Capture(url, retrieved_at, "http_error")
        return Capture(url, retrieved_at, "timeout")

    @staticmethod
    def _retry_delay(value: str | None, retries: int) -> float | None:
        if not value:
            return 0.5 * 2**retries
        try:
            delay = int(value) if value.isdecimal() else parsedate_to_datetime(value).timestamp() - time.time()
        except (OverflowError, ValueError, TypeError):
            return None
        return max(0.25, delay)

    def _read_body(self, response: httpx.Response, cap: int, deadline: float) -> tuple[str, bytes | None]:
        if response.headers.get("content-encoding", "identity").lower() != "identity":
            return "invalid_encoding", None
        length = response.headers.get("content-length")
        if length is not None and (not length.isascii() or not length.isdecimal() or int(length) > cap):
            return "byte_cap_exceeded", None
        body = bytearray()
        for chunk in response.iter_bytes():
            with self._lock:
                self.transferred += len(chunk)
                if self.transferred > self._max_body_bytes:
                    return "run_budget_exceeded", None
            if len(chunk) > cap - len(body):
                return "byte_cap_exceeded", None
            if time.monotonic() >= deadline:
                return "timeout", None
            body.extend(chunk)
        return "ok", bytes(body)
