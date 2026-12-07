"""Integrated frontend ↔ REST contract check (B-006 / MV-017). Reads Antigravity's TypeScript contract and client
without modifying them, and exercises the REAL FastAPI app (synthetic tmp store) the way the client calls it.

Expected (written before running):
- every string-union value and interface field the frontend declares exists in the backend contract (a frontend
  field the backend never sends would render `undefined`) → no TS-only items;
- backend additions not yet in the TS contract are exactly KNOWN_PENDING (recorded for Antigravity); anything else
  is unreviewed drift and fails;
- every path the client requests exists in OpenAPI with the right method;
- revision ids encoded with encodeURIComponent (`hf%3Aorg%2Frepo%40sha`) resolve on /api/models and /api/lineage;
- live JSON responses contain every field the TS interface requires.
"""

from __future__ import annotations

import re
import typing
from enum import Enum
from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

import app.contracts.models as M
from app.api.main import create_app
from app.fixtures.synthetic import build_synthetic_dataset, rev_id
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter

FRONTEND = Path(__file__).resolve().parents[3] / "frontend" / "src"
TS = (FRONTEND / "contracts" / "models.ts").read_text(encoding="utf-8")
CLIENT = (FRONTEND / "api" / "client.ts").read_text(encoding="utf-8")

# Backend contract additions awaiting a frontend update. The frontend has adopted mv-api/0.3 and rate_limited.
KNOWN_PENDING: set[tuple[str, str, str]] = set()


def _unions() -> dict[str, set[str]]:
    return {m.group(1): set(re.findall(r'"([^"]+)"', m.group(2)))
            for m in re.finditer(r"export type (\w+) =([^;]+);", TS)}


def _ifaces() -> dict[str, dict[str, bool]]:
    return {m.group(1): {f.group(1): f.group(2) == "?" for f in re.finditer(r"^\s+(\w+)(\??):", m.group(2), re.MULTILINE)}
            for m in re.finditer(r"export interface (\w+) \{(.*?)\n\}", TS, re.DOTALL)}


def _backend_enum(name: str) -> set[str] | None:
    if name == "ErrorCode":
        return set(typing.get_args(M.ErrorBody.model_fields["code"].annotation))
    e = getattr(M, name, None)
    return {x.value for x in e} if isinstance(e, type) and issubclass(e, Enum) else None


def test_typescript_contract_matches_backend():
    ts_only, pending = [], set()
    for name, values in _unions().items():
        backend = _backend_enum(name)
        if backend is None:
            continue
        ts_only += [f"{name}.{v}" for v in sorted(values - backend)]
        pending |= {("enum", name, v) for v in backend - values}
    for name, fields in _ifaces().items():
        model = getattr(M, name, None)
        if not (isinstance(model, type) and issubclass(model, BaseModel)):
            continue
        ts_only += [f"{name}.{f}" for f in sorted(set(fields) - set(model.model_fields))]
        pending |= {("field", name, f) for f in set(model.model_fields) - set(fields)}
    assert ts_only == [], f"frontend declares fields/values the backend never sends: {ts_only}"
    assert pending - KNOWN_PENDING == set(), f"unreviewed backend contract drift: {sorted(pending - KNOWN_PENDING)}"
    assert KNOWN_PENDING - pending == set(), f"frontend adopted these; remove from KNOWN_PENDING: " \
                                             f"{sorted(KNOWN_PENDING - pending)}"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    d = tmp_path_factory.mktemp("fc")
    with GraphStore(d / "s.rl") as s:
        GraphWriter(s).load_dataset(build_synthetic_dataset())
    with TestClient(create_app(str(d / "s.rl"), str(d / "certs"))) as c:
        yield c


def test_client_paths_exist_in_openapi(client):
    paths = client.get("/openapi.json").json()["paths"]
    calls = re.findall(r'request<\w+(?:\[\])?>\(\s*[`"](/[a-z/]+)', CLIENT)
    assert len(calls) >= 10, calls
    for p in calls:
        api = "/api" + p.rstrip("/")
        match = [k for k in paths if k == api or k.startswith(api + "/{")]
        assert match, f"frontend calls {api}, which the API does not serve"


def _required(name: str) -> set[str]:
    return {f for f, optional in _ifaces()[name].items() if not optional}


def test_encoded_revision_ids_and_live_shapes(client):
    rid = rev_id("helpful-chat-0.9b-GGUF")
    enc = quote(rid, safe="")  # what encodeURIComponent produces
    assert "%2F" in enc and "%3A" in enc
    detail = client.get(f"/api/models/{enc}")
    lineage = client.get(f"/api/lineage/{enc}?depth=12")
    assert detail.status_code == lineage.status_code == 200, (detail.text[:200], lineage.text[:200])
    assert _required("ModelDetailResponse") <= set(detail.json())
    assert _required("LineageGraph") <= set(lineage.json())
    health = client.get("/api/health").json()
    assert _required("HealthResponse") <= set(health)
    audit = client.post("/api/audit/model", json={"repo_id": rid}).json()
    assert _required("AuditResult") <= set(audit) and _required("Reason") <= set(audit["reasons"][0])
    project = client.post("/api/audit/project", json={"application_id": "app:synthetic-support-bot"}).json()
    assert _required("ProjectAuditResult") <= set(project)
    cands = client.post("/api/replacements/find", json={"application_id": "app:synthetic-support-bot",
                                                        "slot": "chat"}).json()
    assert _required("ReplacementCandidate") <= set(cands[0])
    err = client.get("/api/models/hf%3Anobody%2Fnothing%40" + "0" * 40)
    assert err.status_code == 404 and _required("ErrorBody") <= set(err.json()["error"])
