"""Final-review isolation checks for the illustrative ACME organization registry (D-035) on the REAL canonical store.

Independent of the branch's own overlay tests: written by the coordinator during the integration review, with the
expected outcomes fixed before running:

1. Fictional attestations never enter a store: the canonical `.rl` bytes and logical snapshot are unchanged after every
   ACME operation (audit, project, find, simulate, lineage, certificate export), and no committed evidence carries an
   org-registry tag or `org_attestation` kind.
2. ACME cannot influence the genuine policies: strict-permissive and publisher-documented-origin results on every
   revision are identical before/after ACME evaluations AND while ACME attestations are physically present in the
   store (simulated leak inside a rolled-back transaction).
3. Opt-in: no request defaults to ACME; without its registry file the ACME policy is not selectable.
4. The public API cannot create attestations: no endpoint accepts registry/policy content; extra fields are refused.
5. Every ACME result discloses ILLUSTRATIVE status (policy id, policy summary, accepted-root reasons, certificates).
6. Native rollback restores the original graph (before == after, during differs).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.limits import Limits
from app.api.main import create_app
from app.evidence import org_registry
from app.graph.snapshot import logical_snapshot
from app.graph.store import GraphStore
from app.policy.overlay import apply_registry
from app.policy.profile import DEFAULT_POLICY_DIR, PolicyError, PolicyRegistry, load_policy
from app.policy.service import audit_revision

ROOT = Path(__file__).resolve().parents[3]
CANON = ROOT / "data" / "modelveto.rl"
MANIFEST = json.loads((ROOT / "data" / "modelveto.manifest.json").read_text(encoding="utf-8"))
ACME = "policy:acme-illustrative-strict@1"
GENUINE = ("policy:strict-permissive@1", "policy:publisher-documented-origin@1")
APPS = ("demo-local-assistant", "edge-summarizer", "research-notebook", "support-server", "visual-qa",
        "workstation-copilot")
SMOL135_GGUF = "hf:bartowski/SmolLM2-135M-Instruct-GGUF@09816acd5d99df7be770d85ea30822623dab342c"

pytestmark = pytest.mark.skipif(not CANON.exists(), reason="canonical store not present")


def _genuine_results(store: GraphStore, revs: list[str], *, messages: bool = True) -> str:
    out = {}
    for pid in GENUINE:
        pol = load_policy(pid)
        for rid in revs:
            r = audit_revision(store, rid, pol)
            out[f"{pid}|{rid}"] = [r.verdict.value, sorted((x.code.value, x.subject_id) + ((x.message,) if messages else ())
                                                           for x in r.reasons)]
    return json.dumps(out, sort_keys=True)


@pytest.fixture(scope="module")
def store_copy(tmp_path_factory) -> Path:
    d = tmp_path_factory.mktemp("iso")
    shutil.copyfile(CANON, d / "s.rl")
    return d / "s.rl"


def test_committed_store_has_no_registry_evidence_and_matches_manifest():
    with GraphStore(CANON, read_only=True) as st:
        assert logical_snapshot(st) == MANIFEST["logical_snapshot_sha256"]
        n = st.single("MATCH (e:SourceEvidence) WHERE e.source_kind = 'org_attestation' OR e.raw_value CONTAINS "
                      "'org-registry' RETURN count(e) AS n")["n"]
        assert n == 0


def test_genuine_policies_ignore_acme_even_when_its_attestations_are_present(store_copy):
    acme = load_policy(ACME)
    with GraphStore(store_copy) as st:
        before_snap = logical_snapshot(st)
        revs = [x["id"] for x in st.run("MATCH (r:ModelRevision) RETURN r.id AS id ORDER BY id")]
        baseline = _genuine_results(st, revs)
        baseline_codes = _genuine_results(st, revs, messages=False)
        # ACME evaluations on every revision (each in its own rolled-back overlay)
        acme_pass = [rid for rid in revs if audit_revision(st, rid, acme).verdict.value == "PASS"]
        assert acme_pass  # the overlay is actually exercised
        assert _genuine_results(st, revs) == baseline
        assert logical_snapshot(st) == before_snap
        # simulated leak: ACME attestations physically present while the genuine policies evaluate. Verdicts and
        # reason codes must not move; UNDECLARED_ROOT messages may additionally say the ACME attestation is NOT accepted.
        with st.rollback_only_transaction():
            assert apply_registry(st, "acme-illustrative") > 0
            assert logical_snapshot(st) != before_snap
            assert _genuine_results(st, revs, messages=False) == baseline_codes
        assert logical_snapshot(st) == before_snap


def test_acme_requires_its_registry_file_and_is_never_a_default(monkeypatch, tmp_path):
    assert PolicyRegistry(DEFAULT_POLICY_DIR).get(ACME).id == ACME  # selectable while its registry file exists
    real_load = org_registry.load_registry
    monkeypatch.setattr(org_registry, "load_registry", lambda rid, registry_dir=tmp_path: real_load(rid, tmp_path))
    reg = PolicyRegistry(DEFAULT_POLICY_DIR)
    with pytest.raises((PolicyError, KeyError, LookupError)):
        reg.get(ACME)
    for pid in GENUINE:
        assert reg.get(pid).id == pid


@pytest.fixture(scope="module")
def api(store_copy, tmp_path_factory):
    certs = tmp_path_factory.mktemp("certs")
    mans = tuple(str(ROOT / "data" / "manifests" / f"{a}.yaml") for a in APPS)
    app = create_app(str(store_copy), str(certs), cors_origins=["https://modelveto.example"], working_copy=True,
                     manifests=mans, public=True, limits=Limits())
    with TestClient(app) as c:
        yield c, certs


def test_public_api_acme_is_opt_in_disclosed_and_never_persisted(api, store_copy):
    c, certs = api
    canon_bytes = CANON.read_bytes()
    with GraphStore(store_copy, read_only=True) as st:
        source_snap = logical_snapshot(st)
    # opt-in: the default policy is strict-permissive
    default = c.post("/api/audit/model", json={"repo_id": SMOL135_GGUF[3:].split("@")[0],
                                               "revision": SMOL135_GGUF.split("@")[1]}).json()
    assert default["policy_id"] == "policy:strict-permissive@1" and default["verdict"] == "UNKNOWN"
    # disclosure in the policy catalogue
    pols = {p["id"]: p for p in c.get("/api/policies").json()}
    assert pols[ACME]["organization_registry"]["illustrative"] is True
    assert all(pols[p].get("organization_registry") is None for p in GENUINE)
    # no way to supply registry or policy content
    for body in ({"repo_id": "x/y", "organization_registry": "acme-illustrative"},
                 {"repo_id": "x/y", "policy": {"name": "p"}},
                 {"repo_id": "x/y", "attestations": [{"subject": SMOL135_GGUF}]}):
        r = c.post("/api/audit/model", json=body)
        assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_input"
    for pid in ("../data/policies/acme-illustrative-strict.yaml", "acme-illustrative-strict",
                "policy:acme-illustrative-strict@2", "data/org-registries/acme-illustrative.yaml"):
        r = c.post("/api/audit/model", json={"repo_id": "x/y", "policy_id": pid})
        assert r.status_code in (404, 422), (pid, r.status_code)
    # ACME results: every one names the illustrative policy; every accepted ACME root says ILLUSTRATIVE
    genuine_before = {pid: c.post("/api/audit/project", json={"application_id": f"app:{a}", "policy_id": pid}).json()
                      for pid in GENUINE for a in APPS}
    acme_pass = 0
    for a in APPS:
        proj = c.post("/api/audit/project", json={"application_id": f"app:{a}", "policy_id": ACME}).json()
        assert all(s["result"]["policy_id"] == ACME for s in proj["slots"])
        cands = c.post("/api/replacements/find", json={"application_id": f"app:{a}", "slot": proj["slots"][0]["slot_id"].rsplit("/", 1)[1],
                                                       "policy_id": ACME, "limit": 5}).json()
        for cand in cands:
            if cand["verdict"] == "PASS":
                acme_pass += 1
                sim = c.post("/api/replacements/simulate", json={
                    "application_id": f"app:{a}", "slot": proj["slots"][0]["slot_id"].rsplit("/", 1)[1],
                    "candidate_revision_id": cand["revision_id"], "policy_id": ACME}).json()
                assert "ILLUSTRATIVE organization registry 'acme-illustrative'" in json.dumps(sim["candidate"])
                rb = sim["rollback"]
                assert rb["before_sha256"] == rb["after_sha256"] != rb["during_sha256"] and rb["restored"]
                dec = next(s["result"]["decision_id"] for s in sim["candidate"]["slots"] if s["slot_id"] == sim["slot_id"])
                exp = c.post("/api/certificates/export", json={"decision_id": dec})
                assert exp.status_code == 200
                bundle = certs / exp.json()["bundle_path"]
                blob = "".join(p.read_text(encoding="utf-8", errors="replace") for p in bundle.rglob("*") if p.is_file())
                assert "ILLUSTRATIVE" in blob
                break
    assert acme_pass >= 1
    genuine_after = {pid: c.post("/api/audit/project", json={"application_id": f"app:{a}", "policy_id": pid}).json()
                     for pid in GENUINE for a in APPS}
    assert json.dumps(genuine_after, sort_keys=True) == json.dumps(genuine_before, sort_keys=True)
    # the served source store and the canonical store are untouched
    assert CANON.read_bytes() == canon_bytes
    with GraphStore(store_copy, read_only=True) as st:
        assert logical_snapshot(st) == source_snap
