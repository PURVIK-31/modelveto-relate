"""Opt-in organization-registry overlay through native Relate (D-035). SYNTHETIC store, test registry.

Expected outcomes, written before running:
- under a policy naming the test registry, synthetic `mystery-base-0.4b` (undeclared root, MIT) is PASS via the
  registry attestation; under strict-permissive it stays UNKNOWN {UNDECLARED_ROOT} before AND after that evaluation;
- the store's logical snapshot is identical before and after every registry-policy operation (audit, candidates,
  simulation, export): registry data is never committed;
- a replacement simulation to mystery-base under the registry policy: chat slot BLOCK → PASS, rollback verified; the
  project stays UNKNOWN because the app's embed slot relies on an UNTAGGED synthetic attestation, which a policy
  trusting only its own registry does not accept (registry scoping works in both directions);
- its certificate contains the registry attestation evidence, verifies offline (VERIFIED) and replays natively;
- a strict-permissive certificate for the same model contains NO org-registry evidence;
- a read-only store cannot apply the overlay (clear error); nested application is refused.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.certificates.export import export_audit, export_simulation
from app.certificates.replay import replay_bundle
from app.certificates.verify import verify_bundle
from app.evidence import org_registry
from app.fixtures.synthetic import build_synthetic_dataset, rev_id
from app.graph.snapshot import logical_snapshot
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter
from app.policy import overlay
from app.policy.overlay import OverlayError, organization_overlay
from app.policy.profile import load_policy, parse_policy
from app.policy.service import audit_revision
from app.simulation.replace import find_candidates, simulate_replacement

STRICT = load_policy("policy:strict-permissive@1")
REG_POLICY = parse_policy(b"""
name: test-org-strict
version: 1
rules:
  - {key: license-allowlist, kind: license_allowlist, allow: [apache-2.0, mit, bsd-3-clause]}
  - {key: ancestry-complete, kind: ancestry_completeness, accepted_foundation_sources: [org_attestation],
     organization_registry: test-org}
  - {key: traversal-bounds, kind: traversal_limits, max_depth: 12, max_nodes: 500}
  - {key: slot-fit, kind: slot_requirements}
""")
MYSTERY = rev_id("mystery-base-0.4b")
APP, CHAT = "app:synthetic-support-bot", "slot:synthetic-support-bot/chat"
CREATED = "2026-12-06T00:00:00Z"


@pytest.fixture
def store(tmp_path, monkeypatch):
    reg_dir = tmp_path / "registries"
    reg_dir.mkdir()
    (reg_dir / "test-org.yaml").write_text(f"""
format: mv-org-registry/1
registry_id: test-org
illustrative: true
organization: Test Org (fictional)
effective_date: "2026-12-06"
notice: Fictional test registry.
authority: Test governance board.
entries:
  - subject: {MYSTERY}
    decision: accepted_foundation_root
    approved_by_role: Board
    rationale: Reviewed for the test.
""", encoding="utf-8")
    monkeypatch.setattr(overlay, "load_registry", lambda rid: org_registry.load_registry(rid, reg_dir))
    with GraphStore(tmp_path / "s.rl") as s:
        GraphWriter(s).load_dataset(build_synthetic_dataset())
        yield s


def test_registry_policy_passes_and_genuine_policy_is_unchanged(store):
    base = logical_snapshot(store)
    assert audit_revision(store, MYSTERY, STRICT).verdict.value == "UNKNOWN"
    res = audit_revision(store, MYSTERY, REG_POLICY)
    assert (res.verdict.value, res.approved) == ("PASS", True)
    assert any("ILLUSTRATIVE" in r.message for r in res.reasons if r.code.value == "FOUNDATION_ROOT_EVIDENCED")
    strict_after = audit_revision(store, MYSTERY, STRICT)
    assert strict_after.verdict.value == "UNKNOWN"
    assert {r.code.value for r in strict_after.reasons} == {"UNDECLARED_ROOT"}
    assert logical_snapshot(store) == base and not store.in_transaction


def test_candidates_and_simulation_under_registry_policy_roll_back(store, tmp_path):
    base = logical_snapshot(store)
    cands = find_candidates(store, CHAT, REG_POLICY, limit=20)
    assert next(c for c in cands if c.revision_id == MYSTERY).status == "approved"
    sim = simulate_replacement(store, APP, CHAT, MYSTERY, REG_POLICY)
    slots = {s.slot_id: s.result for s in sim.candidate.slots}
    assert slots[CHAT].verdict.value == "PASS"
    assert next(s.result for s in sim.original.slots if s.slot_id == CHAT).verdict.value == "BLOCK"
    embed = slots["slot:synthetic-support-bot/embed"]
    assert embed.verdict.value == "UNKNOWN" and {r.code.value for r in embed.reasons} == {"UNDECLARED_ROOT"}
    assert sim.candidate.verdict.value == "UNKNOWN"
    assert sim.rollback.restored and sim.rollback.intermediate_differed
    assert logical_snapshot(store) == base
    out = tmp_path / "cert-reg"
    info = export_simulation(store, REG_POLICY, out, sim, created_at=CREATED)
    assert info["verdict"] == "PASS" and logical_snapshot(store) == base  # the bundle certifies the chat slot
    bundled = [p.read_text(encoding="utf-8") for p in (out / "evidence").glob("*.json")]
    assert any("org-registry://test-org" in t and "ILLUSTRATIVE" in t for t in bundled)
    v = verify_bundle(out)
    assert v.status.value == "VERIFIED", v.problems
    rep = replay_bundle(out, tmp_path / "replay.rl")
    assert rep["ok"] and rep["verification"] == "VERIFIED", rep


def test_genuine_policy_certificates_never_contain_registry_evidence(store, tmp_path):
    out = tmp_path / "cert-strict"
    export_audit(store, STRICT, out, created_at=CREATED, revision_id=MYSTERY)
    assert not any("org-registry://" in p.read_text(encoding="utf-8") for p in (out / "evidence").glob("*.json"))
    assert verify_bundle(out).status.value == "VERIFIED"


def test_overlay_needs_a_writable_store_and_is_not_nested(store, tmp_path):
    with (organization_overlay(store, REG_POLICY), pytest.raises(OverlayError, match="names no organization"),
          organization_overlay(store, STRICT)):
        pass
    assert not store.in_transaction
    store.close()
    with GraphStore(tmp_path / "s.rl", read_only=True) as ro, pytest.raises(OverlayError, match="writable"):
        audit_revision(ro, MYSTERY, REG_POLICY)


def test_committed_stores_never_contain_registry_data():
    root = Path(__file__).resolve().parents[3]
    snap = (root / "data/evidence/canonical").glob("*.json")
    for f in snap:
        assert b"org-registry://" not in f.read_bytes(), f


