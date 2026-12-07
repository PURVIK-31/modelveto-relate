"""Public-deployment resource limits (app.api.limits + REST wiring). SYNTHETIC tmp stores.

Expected (written before running):
- client_key: hops=0 -> TCP peer; hops=1 -> RIGHTMOST X-Forwarded-For entry, so addresses a client prepends never
  change the key; header shorter than the hop count, or a non-IP entry -> TCP peer.
- RateLimiter: burst N per client then rejected with Retry-After > 0; another client unaffected; tokens refill with
  time; the global bucket rejects across clients; tracked clients are bounded (LRU).
- REST public mode: after the burst -> 429 `rate_limited`, retryable, Retry-After header, CORS header present for an
  allowed origin; /api/health is never limited; varying a spoofed X-Forwarded-For prefix does not bypass the bucket.
- CORS: public mode without origins, with "*", or with a plain-http non-localhost origin refuses to start; a
  disallowed origin gets no Access-Control-Allow-Origin.
- Gate + deadline (max_inflight=1, op_timeout 0.5 s, op takes 1.5 s): first request -> 503 store_busy (execution
  limit); a request while the timed-out work is still running -> 503 store_busy (busy); after it finishes -> 200.
- Certificates: exporting one decision twice returns the same bundle (one directory); a count cap of 2 keeps at most
  2 bundles and the evicted one no longer verifies (422); an over-size bundle -> 422 and is deleted; expired bundles
  are swept; directories not named like exported bundles are never deleted.
- Verification honours the server byte cap (TAMPERED, "aggregate size cap").
- Public errors carry no filesystem paths (Windows or POSIX) but keep URLs and revision ids; internal errors return
  only the exception type; the public body cap is 64 KiB.
"""

from __future__ import annotations

import os
import time
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

import app.api.operations as ops
from app.api.limits import CertificateStore, Limits, RateLimiter, client_key
from app.api.main import create_app
from app.fixtures.synthetic import build_synthetic_dataset, rev_id
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter

ORIGIN = "https://ui.example"
APP_ID = "app:synthetic-support-bot"


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    p = tmp_path_factory.mktemp("limits") / "s.rl"
    with GraphStore(p) as s:
        GraphWriter(s).load_dataset(build_synthetic_dataset())
    return p


def _app(store, certs, **limits):
    lim = replace(Limits.public_defaults(), **limits)
    return create_app(str(store), str(certs), public=True, cors_origins=[ORIGIN], limits=lim)


def _scope(peer="10.0.0.9", xff=None):
    headers = [(b"x-forwarded-for", v.encode()) for v in ([xff] if isinstance(xff, str) else xff or [])]
    return {"client": (peer, 1234), "headers": headers}


# ------------------------------------------------------------------------------------------- unit
def test_client_key_ignores_client_written_forwarding_entries():
    assert client_key(_scope(xff="1.1.1.1"), 0) == "10.0.0.9"
    assert client_key(_scope(xff="6.6.6.6, 203.0.113.7"), 1) == "203.0.113.7"
    assert client_key(_scope(xff="9.9.9.9, 8.8.8.8, 203.0.113.7"), 1) == "203.0.113.7"
    assert client_key(_scope(xff=["9.9.9.9", "203.0.113.7"]), 1) == "203.0.113.7"
    assert client_key(_scope(xff="203.0.113.7, 10.1.1.1"), 2) == "203.0.113.7"
    assert client_key(_scope(), 1) == "10.0.0.9"
    assert client_key(_scope(xff="1.1.1.1"), 2) == "10.0.0.9"
    assert client_key(_scope(xff="not-an-ip"), 1) == "10.0.0.9"
    # Render layout measured 2026-12-06: <client-written...>, client, Cloudflare edge, Render internal LB (hops=3)
    render = ["198.51.100.20", "172.70.219.241", "10.30.53.220"]
    assert client_key(_scope("127.0.0.1", ", ".join(render)), 3) == "198.51.100.20"
    for spoof in (["6.6.6.6"], ["6.6.6.6", "7.7.7.7"]):
        assert client_key(_scope("127.0.0.1", ", ".join(spoof + render)), 3) == "198.51.100.20"


def test_rate_limiter_buckets():
    now = [100.0]
    rl = RateLimiter(per_min=60, burst=3, global_per_min=0, max_clients=2, clock=lambda: now[0])
    assert [rl.check("a") for _ in range(3)] == [0.0, 0.0, 0.0]
    assert rl.check("a") > 0
    assert rl.check("b") == 0.0
    now[0] += 1.0
    assert rl.check("a") == 0.0 and rl.check("a") > 0
    rl.check("c")
    assert len(rl._clients) == 2
    g = RateLimiter(per_min=0, burst=1, global_per_min=60, clock=lambda: now[0])  # global burst = 10
    assert all(g.check(f"k{i}") == 0.0 for i in range(10)) and g.check("other") > 0


def test_certificate_store_ttl_and_foreign_dirs(tmp_path):
    root = tmp_path / "certs"
    root.mkdir()
    (root / "keep-me").mkdir()
    old = root / ("a" * 24 + "-20260101T000000Z")
    old.mkdir()
    (old / "cert.json").write_bytes(b"{}")
    CertificateStore(root, ttl_s=60, max_bundles=4, max_bytes=0, clock=lambda: time.time() + 3600)
    assert not old.exists() and (root / "keep-me").is_dir()


# ------------------------------------------------------------------------------------------- REST
def test_rate_limit_429_cors_and_no_header_bypass(store, tmp_path):
    with TestClient(_app(store, tmp_path / "c", rate_burst=3, trusted_proxy_hops=1)) as c:
        h = {"Origin": ORIGIN}
        codes = [c.get("/api/policies", headers={**h, "X-Forwarded-For": f"9.9.9.{i}, 203.0.113.7"}).status_code
                 for i in range(5)]
        assert codes[:3] == [200, 200, 200] and codes[3:] == [429, 429]
        r = c.get("/api/policies", headers={**h, "X-Forwarded-For": "203.0.113.7"})
        body = r.json()["error"]
        assert r.status_code == 429 and body["code"] == "rate_limited" and body["retryable"] is True
        assert int(r.headers["retry-after"]) >= 1 and r.headers["access-control-allow-origin"] == ORIGIN
        assert c.get("/api/policies", headers={"X-Forwarded-For": "203.0.113.8"}).status_code == 200
        assert all(c.get("/api/health").status_code == 200 for _ in range(10))


@pytest.mark.parametrize("origins", [None, ["*"], ["http://ui.example"], ["https://ui.example/path"],
                                     ["http://localhost.evil.example"], ["http://127.0.0.1.evil.example:5173"]])
def test_public_cors_must_be_explicit(store, tmp_path, origins, monkeypatch):
    monkeypatch.delenv("MODELVETO_CORS_ORIGINS", raising=False)
    with pytest.raises(RuntimeError):
        create_app(str(store), str(tmp_path), public=True, cors_origins=origins)


def test_public_cors_accepts_https_and_loopback_http(store, tmp_path):
    ok = ["https://ui.example", "http://localhost:5173", "http://127.0.0.1:5173", "http://[::1]:5173"]
    create_app(str(store), str(tmp_path), public=True, cors_origins=ok)  # constructs without starting


def test_disallowed_origin_gets_no_cors_header(store, tmp_path):
    with TestClient(_app(store, tmp_path / "c")) as c:
        r = c.options("/api/policies", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
        assert "access-control-allow-origin" not in r.headers


def test_gate_and_execution_deadline(store, tmp_path, monkeypatch):
    real = ops.model_detail

    def slow(s, rid):
        time.sleep(1.5)
        return real(s, rid)

    monkeypatch.setattr(ops, "model_detail", slow)
    rid = "/api/models/" + rev_id("helpful-chat-0.9b-GGUF")
    with TestClient(_app(store, tmp_path / "c", max_inflight=1, op_timeout_s=0.5, rate_per_min=0,
                         global_rate_per_min=0)) as c:
        r1 = c.get(rid)
        assert r1.status_code == 503 and "execution limit" in r1.json()["error"]["message"]
        r2 = c.get("/api/policies")  # not gated (no graph work)
        r3 = c.get(rid)
        assert r2.status_code == 200
        assert r3.status_code == 503 and "busy" in r3.json()["error"]["message"] and r3.json()["error"]["retryable"]
        time.sleep(1.3)
        monkeypatch.setattr(ops, "model_detail", real)
        assert c.get(rid).status_code == 200


def _decision(c, name):
    return c.post("/api/audit/model", json={"repo_id": rev_id(name)}).json()["decision_id"]


def test_certificate_dedupe_count_cap_and_size_cap(store, tmp_path):
    certs = tmp_path / "c"
    with TestClient(_app(store, certs, cert_max_bundles=2, rate_per_min=0, global_rate_per_min=0)) as c:
        d1 = _decision(c, "helpful-chat-0.9b-GGUF")
        e1 = c.post("/api/certificates/export", json={"decision_id": d1}).json()
        e1b = c.post("/api/certificates/export", json={"decision_id": d1}).json()
        assert e1 == e1b and len(os.listdir(certs)) == 1
        assert c.post("/api/certificates/verify", json={"bundle_path": e1["bundle_path"]}).json()["status"] == "VERIFIED"
        for name in ("open-chat-0.5b-GGUF", "open-embed-0.1b"):
            c.post("/api/certificates/export", json={"decision_id": _decision(c, name)})
        assert len(os.listdir(certs)) == 2
        gone = c.post("/api/certificates/verify", json={"bundle_path": e1["bundle_path"]})
        assert gone.status_code == 422
    with TestClient(_app(store, tmp_path / "small", cert_max_bytes=1000, rate_per_min=0,
                         global_rate_per_min=0)) as c:
        r = c.post("/api/certificates/export", json={"decision_id": _decision(c, "helpful-chat-0.9b-GGUF")})
        assert r.status_code == 422 and "size limit" in r.json()["error"]["message"]
        assert os.listdir(tmp_path / "small") == []


def test_verify_byte_cap(store, tmp_path):
    with TestClient(_app(store, tmp_path / "c", verify_max_bytes=2000, rate_per_min=0, global_rate_per_min=0)) as c:
        e = c.post("/api/certificates/export", json={"decision_id": _decision(c, "helpful-chat-0.9b-GGUF")}).json()
        v = c.post("/api/certificates/verify", json={"bundle_path": e["bundle_path"]}).json()
        assert v["status"] == "TAMPERED" and any("aggregate size cap" in p for p in v["problems"])


def test_public_errors_never_carry_paths(store, tmp_path, monkeypatch):
    def leaky(s, rid):
        raise ops.OperationError("not_found", f"no store at {tmp_path / 'x.rl'} or C:\\Users\\bob\\x.rl or "
                                              "/srv/modelveto/.tmp/work/x.rl; see https://huggingface.co/a/b "
                                              "for hf:org/repo@abc")

    def boom(s, rid):
        raise RuntimeError(f"secret {tmp_path}")

    rid = "/api/models/" + rev_id("helpful-chat-0.9b-GGUF")
    with TestClient(_app(store, tmp_path / "c", rate_per_min=0, global_rate_per_min=0)) as c:
        monkeypatch.setattr(ops, "model_detail", leaky)
        msg = c.get(rid).json()["error"]["message"]
        assert str(tmp_path) not in msg and "Users" not in msg and "/srv/" not in msg, msg
        assert "https://huggingface.co/a/b" in msg and "hf:org/repo@abc" in msg
        big = c.post("/api/audit/model", json={"repo_id": "x", "slot_requirements": {"p": "a" * 70_000}})
        assert big.status_code == 413
    with TestClient(_app(store, tmp_path / "c2", rate_per_min=0, global_rate_per_min=0),
                    raise_server_exceptions=False) as c:
        monkeypatch.setattr(ops, "model_detail", boom)
        r = c.get(rid)
        assert r.status_code == 500 and r.json()["error"]["message"] == "RuntimeError"
