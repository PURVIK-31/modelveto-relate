"""Network-facing policy selection is exact-id only (Codex release blocker 2026-12-06_1735, D-034). SYNTHETIC store.

Expected (written before running):
- REST (public and local mode), body `policy_id` and the lineage `policy_id` query: file paths (relative, absolute,
  Windows), bare names, ids without a version, unknown versions, uppercase or over-long ids -> 422 `policy_invalid`,
  and the response never contains the content of a file named by the selector (a sentinel file is used).
- Exact ids `policy:strict-permissive@1` and `policy:publisher-documented-origin@1` work; GET /api/policies lists exactly
  the registry.
- MCP over stdio: a path selector is rejected as a tool error and does not leak the sentinel; the exact id works.
  (Rate limits are disabled in the public-mode REST case so every selector reaches the policy check.)
- The trusted CLI loader keeps file-path support, but reads at most 64 KiB.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from app.api.limits import Limits
from app.api.main import create_app
from app.fixtures.synthetic import build_synthetic_dataset, rev_id
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter
from app.policy.profile import DEFAULT_POLICY_DIR, PolicyError, PolicyRegistry, load_policy
from tests.mcp.test_mcp_stdio import _session

SENTINEL = "TOPSECRET-SENTINEL-7f3a"


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    p = tmp_path_factory.mktemp("polsel") / "s.rl"
    with GraphStore(p) as s:
        GraphWriter(s).load_dataset(build_synthetic_dataset())
    return p


@pytest.fixture(scope="module")
def sentinel(tmp_path_factory):
    f = tmp_path_factory.mktemp("secret") / "secret.yaml"
    f.write_bytes(f"{SENTINEL}: [unbalanced\n".encode())
    return f


def _bad(sentinel) -> list[str]:
    return [str(sentinel), sentinel.as_posix(), "../../data/policies/strict-permissive.yaml",
            "data/policies/strict-permissive.yaml", "C:/Windows/win.ini", "/etc/hosts.txt", "strict-permissive",
            "policy:strict-permissive", "policy:strict-permissive@2", "policy:Strict-Permissive@1",
            "policy:strict-permissive@1.yaml", "policy:" + "a" * 90 + "@1", ""]


@pytest.mark.parametrize("public", [False, True])
def test_rest_rejects_every_non_id_selector(store, tmp_path, sentinel, public):
    kw = {"public": True, "cors_origins": ["https://ui.example"],
          "limits": replace(Limits.public_defaults(), rate_per_min=0, global_rate_per_min=0)} if public else {}
    rid = rev_id("helpful-chat-0.9b-GGUF")
    with TestClient(create_app(str(store), str(tmp_path / "c"), **kw)) as c:
        for bad in _bad(sentinel):
            r = c.post("/api/audit/model", json={"repo_id": rid, "policy_id": bad})
            assert r.status_code == 422 and SENTINEL not in r.text, (bad, r.text[:200])
            assert r.json()["error"]["code"] in ("policy_invalid", "invalid_input"), bad
            r = c.get(f"/api/lineage/{quote(rid, safe='')}?policy_id={quote(bad, safe='')}")
            assert r.status_code == 422 and SENTINEL not in r.text, (bad, r.text[:200])
        for good in ("policy:strict-permissive@1", "policy:publisher-documented-origin@1"):
            assert c.post("/api/audit/model", json={"repo_id": rid, "policy_id": good}).status_code == 200
        listed = sorted(p["id"] for p in c.get("/api/policies").json())
        assert listed == sorted(p.id for p in PolicyRegistry().policies())


def test_registry_and_cli_loader(tmp_path):
    reg = PolicyRegistry()
    assert reg.get("policy:strict-permissive@1").id == "policy:strict-permissive@1"
    with pytest.raises(PolicyError):
        reg.get(str(DEFAULT_POLICY_DIR / "strict-permissive.yaml"))
    assert load_policy(DEFAULT_POLICY_DIR / "strict-permissive.yaml").id == "policy:strict-permissive@1"
    big = tmp_path / "big.yaml"
    big.write_bytes(b"#" * (65 * 1024))
    with pytest.raises(PolicyError, match="exceeds"):
        load_policy(big)


def test_mcp_rejects_path_selector(store, tmp_path, sentinel):
    rid = rev_id("helpful-chat-0.9b-GGUF")

    async def flow(s):
        bad = await s.call_tool("audit_model", {"repo_id": rid, "policy_id": str(sentinel)})
        good = await s.call_tool("audit_model", {"repo_id": rid, "policy_id": "policy:strict-permissive@1"})
        return bad, good

    bad, good = asyncio.run(_session(store, flow, MODELVETO_CERT_DIR=str(tmp_path / "certs")))
    text = json.dumps([c.model_dump() for c in bad.content])
    assert bad.is_error, text[:300]
    assert SENTINEL not in text, text[:300]
    assert not good.is_error
