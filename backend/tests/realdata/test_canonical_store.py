"""Canonical REAL store reproducibility and real verdict regression (no cache, no network, tmp stores only).

Expected (from the pinned evidence and POLICY_SPEC; written before running):
- rebuilding from the committed evidence snapshot gives exactly the counts and logical snapshot recorded in
  data/modelveto.manifest.json, with zero invariant violations;
- Doey V1 GGUF: BLOCK (LICENSE_NOT_ALLOWED at meta-llama/Llama-3.2-1B-Instruct) under both policies;
- bartowski/SmolLM2-135M-Instruct-GGUF: UNKNOWN (UNDECLARED_ROOT) under strict-permissive, PASS under
  publisher-documented-origin (root accepted from bound publisher documentation);
- demo slot (illustrative wiring) under publisher-documented-origin: Doey → 135M is BLOCK → PASS with the original
  graph restored; Doey → SmolLM2-360M-Instruct-GGUF is BLOCK → UNKNOWN because the 360M GGUF revision declares no
  Hub task (MISSING_SLOT_METADATA), not because of its lineage;
- the committed real certificates verify offline: audit BLOCK, simulation PASS.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.certificates.verify import verify_bundle
from app.evidence.corpus import finalize, load_evidence_snapshot
from app.graph.invariants import check_invariants
from app.graph.snapshot import logical_snapshot
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter
from app.policy.manifest import apply_manifest, parse_manifest
from app.policy.profile import load_policy
from app.policy.service import audit_revision
from app.simulation.replace import simulate_replacement

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = json.loads((ROOT / "data" / "modelveto.manifest.json").read_bytes())
DOEY = "hf:DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF@a943905f9d0fe4bb21beaca5702b9e75cd9e16ba"
S135 = "hf:bartowski/SmolLM2-135M-Instruct-GGUF@09816acd5d99df7be770d85ea30822623dab342c"
S360 = "hf:HuggingFaceTB/SmolLM2-360M-Instruct-GGUF@593b5a2e04c8f3e4ee880263f93e0bd2901ad47f"
META = "hf:meta-llama/Llama-3.2-1B-Instruct@9213176726f574b556790deb65791e0c5aa438b6"
STRICT = load_policy("policy:strict-permissive@1")
PUB = load_policy("policy:publisher-documented-origin@1")


@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    p = tmp_path_factory.mktemp("canon") / "real.rl"
    ds, _ = finalize(load_evidence_snapshot(ROOT / MANIFEST["built_from"]["evidence_snapshot"]))
    with GraphStore(p) as s:
        counts = GraphWriter(s).load_dataset(ds)
        GraphWriter(s).record_cycle_gaps()
        assert check_invariants(s) == []
    assert {k: counts[k] for k in MANIFEST["counts"]} == MANIFEST["counts"]
    return p


def test_rebuild_matches_recorded_logical_snapshot(store_path):
    with GraphStore(store_path, read_only=True) as s:
        assert logical_snapshot(s) == MANIFEST["logical_snapshot_sha256"]


def _codes(res):
    return {r.code.value for r in res.reasons if r.severity.value != "INFO"}


def test_real_model_verdicts(store_path):
    with GraphStore(store_path, read_only=True) as s:
        for pol in (STRICT, PUB):
            doey = audit_revision(s, DOEY, pol)
            assert doey.verdict.value == "BLOCK"
            assert any(r.code.value == "LICENSE_NOT_ALLOWED" and r.subject_id == META for r in doey.reasons)
        strict, pub = audit_revision(s, S135, STRICT), audit_revision(s, S135, PUB)
    assert (strict.verdict.value, _codes(strict)) == ("UNKNOWN", {"UNDECLARED_ROOT"})
    assert (pub.verdict.value, pub.approved) == ("PASS", True)
    assert any(r.code.value == "FOUNDATION_ROOT_EVIDENCED" for r in pub.reasons)


def test_real_replacement_simulations(store_path, tmp_path):
    work = tmp_path / "work.rl"
    work.write_bytes(store_path.read_bytes())
    with GraphStore(work) as s:
        apply_manifest(s, parse_manifest((ROOT / "data/manifests/demo-local-assistant.yaml").read_bytes()))
        slot = "slot:demo-local-assistant/chat"
        ok = simulate_replacement(s, "app:demo-local-assistant", slot, S135, PUB)
        bad = simulate_replacement(s, "app:demo-local-assistant", slot, S360, PUB)
    assert (ok.original.verdict.value, ok.candidate.verdict.value) == ("BLOCK", "PASS")
    assert ok.rollback.restored and ok.rollback.before_sha256 == ok.rollback.after_sha256
    cand = next(x.result for x in bad.candidate.slots if x.slot_id == slot)
    assert (bad.candidate.verdict.value, _codes(cand)) == ("UNKNOWN", {"MISSING_SLOT_METADATA"})


@pytest.mark.parametrize("bundle,verdict", [("audit-doey-strict-permissive", "BLOCK"),
                                            ("simulate-doey-to-smollm2-135m-publisher-origin", "PASS")])
def test_committed_real_certificates_verify(bundle, verdict):
    r = verify_bundle(ROOT / "data" / "certificates" / "real" / bundle)
    assert (r.status.value, r.recomputed_verdict, r.claimed_verdict) == ("VERIFIED", verdict, verdict)
