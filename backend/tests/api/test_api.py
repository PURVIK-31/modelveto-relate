"""MV-019 REST API on a SYNTHETIC tmp store. Expected outcomes follow app/fixtures/synthetic.py's scenario."""

from __future__ import annotations

from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.fixtures.synthetic import build_synthetic_dataset, rev_id
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter

GG = rev_id("helpful-chat-0.9b-GGUF")


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    d = tmp_path_factory.mktemp("api")
    with GraphStore(d / "s.rl") as s:
        GraphWriter(s).load_dataset(build_synthetic_dataset())
    with TestClient(create_app(str(d / "s.rl"), str(d / "certs"))) as c:
        yield c


def test_health_policies_and_openapi(client):
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and h["corpus"] == "synthetic" and h["store_counts"]["revisions"] == 14
    pols = client.get("/api/policies").json()
    assert [p["id"] for p in pols] == [
        "policy:acme-illustrative-strict@1", "policy:publisher-documented-origin@1", "policy:strict-permissive@1"]
    # D-035: the illustrative policy discloses its fictional registry; genuine policies name none
    by_id = {p["id"]: p for p in pols}
    assert by_id["policy:acme-illustrative-strict@1"]["organization_registry"]["illustrative"] is True
    assert by_id["policy:strict-permissive@1"]["organization_registry"] is None
    assert by_id["policy:publisher-documented-origin@1"]["organization_registry"] is None
    paths = client.get("/openapi.json").json()["paths"]
    for p in ("/api/audit/model", "/api/audit/project", "/api/replacements/find", "/api/replacements/simulate",
              "/api/certificates/export", "/api/certificates/verify", "/api/models/{revision_id}",
              "/api/lineage/{revision_id}", "/api/evidence/{evidence_id}"):
        assert p in paths, p


def test_audit_model_pinned_and_head(client):
    repo, sha = GG.removeprefix("hf:").split("@")
    for body in ({"repo_id": repo, "revision": sha}, {"repo_id": repo}):
        r = client.post("/api/audit/model", json=body | {"policy_id": "policy:strict-permissive@1"}).json()
        assert r["verdict"] == "BLOCK" and r["approved"] is False and r["synthetic"] is True
    adhoc = client.post("/api/audit/model", json={"repo_id": rev_id("open-chat-0.5b-GGUF"),
                                                  "slot_requirements": {"max_params": 100}}).json()
    assert adhoc["verdict"] == "BLOCK"  # 500M params > 100


def test_explain_endpoints(client):
    d = client.get(f"/api/models/{quote(GG, safe='')}").json()
    assert d["revision_id"] == GG and d["claims"] and d["ancestry_claims"] and d["evidence"]
    ev = d["claims"][0]["evidence_ids"][0]
    assert client.get(f"/api/evidence/{ev}").json()["id"] == ev
    lin = client.get(f"/api/lineage/{quote(GG, safe='')}?depth=12").json()
    assert {n["id"] for n in lin["nodes"] if n["label"] == "ModelRevision"} == {
        GG, rev_id("helpful-chat-0.9b"), rev_id("restricted-base-0.9b")}
    imp = client.get(f"/api/impact/{quote(rev_id('restricted-base-0.9b'), safe='')}").json()
    assert {i["slot_id"] for i in imp} == {"slot:synthetic-support-bot/chat", "slot:synthetic-research-tool/merge"}


def test_project_audit_and_inline_manifest_is_not_persisted(client):
    r = client.post("/api/audit/project", json={"application_id": "app:synthetic-support-bot"}).json()
    assert r["verdict"] == "BLOCK"
    manifest = {"application": {"id": "app:inline-check", "name": "inline", "synthetic": True},
                "slots": [{"name": "chat", "model": {"repo_id": "synthetic-org/open-chat-0.5b-GGUF"}}]}
    r = client.post("/api/audit/project", json={"manifest": manifest}).json()
    assert r["application_id"] == "app:inline-check" and r["verdict"] == "PASS"
    again = client.post("/api/audit/project", json={"application_id": "app:inline-check"})
    assert again.status_code == 404 and again.json()["error"]["code"] == "not_found"


def test_replace_then_verify_flow(client):
    cands = client.post("/api/replacements/find", json={"application_id": "app:synthetic-support-bot",
                                                        "slot": "chat", "limit": 3}).json()
    assert cands[0]["verdict"] == "PASS"
    sim = client.post("/api/replacements/simulate", json={
        "application_id": "app:synthetic-support-bot", "slot": "chat",
        "candidate_revision_id": rev_id("open-chat-0.5b-GGUF")}).json()
    assert (sim["original"]["verdict"], sim["candidate"]["verdict"]) == ("BLOCK", "PASS")
    assert sim["rollback"]["restored"] is True and sim["persisted_changes"] is False
    dec = next(s["result"]["decision_id"] for s in sim["candidate"]["slots"] if s["slot_id"].endswith("/chat"))
    exp = client.post("/api/certificates/export", json={"decision_id": dec}).json()
    assert exp["verdict"] == "PASS" and exp["decision_id"] == dec
    ver = client.post("/api/certificates/verify", json={"bundle_path": exp["bundle_path"]}).json()
    assert ver["status"] == "VERIFIED"


def test_error_envelopes(client, tmp_path):
    cases = [
        (client.post("/api/audit/model", json={"repo_id": "synthetic-org/nope"}), 404, "not_found"),
        (client.post("/api/audit/model", json={"repo_id": "x/y", "policy_id": "nope"}), 422, "policy_invalid"),
        (client.post("/api/audit/model", json={"repo": "x"}), 422, "invalid_input"),
        (client.post("/api/certificates/verify", json={"bundle_path": str(tmp_path)}), 422, "invalid_input"),
        (client.post("/api/certificates/export", json={"decision_id": "dec:" + "0" * 64}), 404, "not_found"),
    ]
    for resp, status, code in cases:
        assert resp.status_code == status and resp.json()["error"]["code"] == code, resp.text


ACME_ID = "policy:acme-illustrative-strict@1"


def test_illustrative_policy_over_rest_is_scoped_and_never_persisted(client):
    """D-035 over REST on the SYNTHETIC store (ACME's real subjects are absent). Expected before running: the ACME
    policy trusts only its own registry, so the synthetic roots' untagged attestations are NOT accepted: support-bot
    stays BLOCK (license), an inline manifest is UNKNOWN (no nested-transaction error), no candidate is approved,
    lineage works, and the strict-permissive results are unchanged afterwards."""
    strict_before = client.post("/api/audit/project", json={"application_id": "app:synthetic-support-bot"}).json()
    r = client.post("/api/audit/project", json={"application_id": "app:synthetic-support-bot", "policy_id": ACME_ID})
    assert r.status_code == 200 and r.json()["verdict"] == "BLOCK" and r.json()["slots"][0]["result"]["policy_id"] == ACME_ID
    manifest = {"application": {"id": "app:inline-acme", "name": "inline", "synthetic": True},
                "slots": [{"name": "chat", "model": {"repo_id": "synthetic-org/open-chat-0.5b-GGUF"}}]}
    r = client.post("/api/audit/project", json={"manifest": manifest, "policy_id": ACME_ID})
    assert r.status_code == 200 and r.json()["verdict"] == "UNKNOWN"
    cands = client.post("/api/replacements/find", json={"application_id": "app:synthetic-support-bot", "slot": "chat",
                                                        "limit": 5, "policy_id": ACME_ID}).json()
    assert cands and all(c["verdict"] != "PASS" and c["status"] != "approved" for c in cands)
    assert any("missing_foundation_evidence" in c["failed_constraints"] for c in cands)  # untagged roots not trusted
    lin = client.get(f"/api/lineage/{quote(GG, safe='')}", params={"policy_id": ACME_ID})
    assert lin.status_code == 200
    strict_after = client.post("/api/audit/project", json={"application_id": "app:synthetic-support-bot"}).json()
    assert strict_after == strict_before
