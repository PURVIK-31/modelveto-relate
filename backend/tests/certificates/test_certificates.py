"""MV-012 export + MV-013 independent verifier, incl. CERTIFICATE_SPEC §6 adversarial cases. SYNTHETIC data only.

Expected statuses (from the spec, before running): untouched → VERIFIED · evidence byte modified → TAMPERED ·
evidence removed → MISSING_EVIDENCE · ancestor branch removed with consistent re-hashing → INCOMPLETE_CLOSURE ·
verdict edited to PASS with re-hashing → VERDICT_MISMATCH · policy swapped → TAMPERED, or VERDICT_MISMATCH when
re-hashed · format bumped → INVALID_VERSION · network disabled → still VERIFIED · verifier never imports relate.
"""

from __future__ import annotations

import json
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from app.certificates.export import export_audit, export_simulation
from app.certificates.verify import verify_bundle
from app.contracts.canonical import canonical_bytes, sha256_hex
from app.fixtures.synthetic import build_synthetic_dataset, rev_id
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter
from app.policy.profile import load_policy
from app.simulation.replace import simulate_replacement

POLICY = load_policy("policy:strict-permissive@1")
CREATED = "2026-12-06T12:00:00Z"
CHAT = "slot:synthetic-support-bot/chat"
BACKEND = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    p = tmp_path_factory.mktemp("cert") / "s.rl"
    with GraphStore(p) as s:
        GraphWriter(s).load_dataset(build_synthetic_dataset())
    return p


@pytest.fixture(scope="module")
def audit_bundle(store_path, tmp_path_factory):
    out = tmp_path_factory.mktemp("bundles") / "audit"
    with GraphStore(store_path, read_only=True) as s:
        info = export_audit(s, POLICY, out, created_at=CREATED, slot_id=CHAT)
    assert info["verdict"] == "BLOCK"
    return out


@pytest.fixture
def bundle(audit_bundle, tmp_path):
    dst = tmp_path / "b"
    shutil.copytree(audit_bundle, dst)
    return dst


def _load(p: Path):
    return json.loads(p.read_bytes())


def _dump(p: Path, obj) -> None:
    p.write_bytes(canonical_bytes(obj))


def rehash(b: Path) -> None:
    """Recompute every hash consistently, as a capable forger would."""
    cert = _load(b / "cert.json")
    cert["graph"]["sha256"] = sha256_hex((b / "graph.json").read_bytes())
    cert["policy"]["sha256"] = sha256_hex((b / "policy.yaml").read_bytes())
    present = {f"ev:{f.stem}": sha256_hex(f.read_bytes()) for f in (b / "evidence").iterdir()}
    cert["sources"] = [s | {"sha256": present[s["evidence_id"]]} for s in cert["sources"]
                       if s["evidence_id"] in present]
    cert["evidence_set_sha256"] = sha256_hex("\n".join(sorted(s["evidence_id"] for s in cert["sources"])))
    if "simulation" in cert:
        cert["simulation"]["sha256"] = sha256_hex((b / "simulation.json").read_bytes())
    cert.pop("bundle_sha256")
    cert["bundle_sha256"] = sha256_hex(canonical_bytes(cert))
    _dump(b / "cert.json", cert)


def test_untouched_bundle_verifies(audit_bundle):
    res = verify_bundle(audit_bundle)
    assert res.status.value == "VERIFIED", res.problems
    assert (res.claimed_verdict, res.recomputed_verdict) == ("BLOCK", "BLOCK")
    cert = _load(audit_bundle / "cert.json")
    assert cert["synthetic"] is True and cert["decision"]["approved"] is False
    assert all(s["url"].startswith("synthetic://") for s in cert["sources"])


def test_export_is_byte_deterministic(store_path, audit_bundle, tmp_path):
    with GraphStore(store_path, read_only=True) as s:
        export_audit(s, POLICY, tmp_path / "again", created_at=CREATED, slot_id=CHAT)
    files = sorted(p.relative_to(audit_bundle) for p in audit_bundle.rglob("*") if p.is_file())
    assert files == sorted(p.relative_to(tmp_path / "again") for p in (tmp_path / "again").rglob("*") if p.is_file())
    for f in files:
        assert (audit_bundle / f).read_bytes() == (tmp_path / "again" / f).read_bytes(), f


def test_modified_evidence_byte_is_tampered(bundle):
    f = min((bundle / "evidence").iterdir())
    data = bytearray(f.read_bytes())
    data[-3] ^= 0x01
    f.write_bytes(bytes(data))
    assert verify_bundle(bundle).status.value == "TAMPERED"


def test_removed_evidence_is_missing(bundle):
    cert = _load(bundle / "cert.json")
    target = next(s for s in cert["sources"] if s["field"] == "cardData.license")
    (bundle / "evidence" / f"{target['evidence_id'][3:]}.json").unlink()
    assert verify_bundle(bundle).status.value == "MISSING_EVIDENCE"


def _drop_ancestor(bundle: Path, name: str, *, drop_claim: bool) -> None:
    graph = _load(bundle / "graph.json")
    victim = rev_id(name)
    inp = graph["evaluations"][0]["input"]
    inp["revisions"] = [r for r in inp["revisions"] if r["id"] != victim]
    inp["license_claims"] = [c for c in inp["license_claims"] if c["subject_id"] != victim]
    inp["foundation_claims"] = [c for c in inp["foundation_claims"] if c["subject_id"] != victim]
    if drop_claim:
        inp["ancestry_claims"] = [c for c in inp["ancestry_claims"] if c.get("parent_revision_id") != victim]
    for f in (bundle / "evidence").iterdir():
        if json.loads(f.read_bytes())["subject_id"] == victim:
            f.unlink()
    _dump(bundle / "graph.json", graph)
    rehash(bundle)


def test_ancestor_branch_removed_is_incomplete_closure(bundle):
    _drop_ancestor(bundle, "restricted-base-0.9b", drop_claim=False)
    res = verify_bundle(bundle)
    assert res.status.value == "INCOMPLETE_CLOSURE", res.problems


def test_ancestor_and_claim_removed_but_evidence_kept_is_incomplete_closure(bundle):
    _drop_ancestor(bundle, "restricted-base-0.9b", drop_claim=True)
    res = verify_bundle(bundle)
    assert res.status.value == "INCOMPLETE_CLOSURE"
    assert any("declares parent" in p for p in res.problems)


def test_verdict_edited_to_pass_is_mismatch(bundle):
    cert = _load(bundle / "cert.json")
    cert["decision"] |= {"verdict": "PASS", "approved": True, "reasons": []}
    _dump(bundle / "cert.json", cert)
    graph = _load(bundle / "graph.json")
    graph["evaluations"][0]["result"] |= {"verdict": "PASS", "approved": True, "reasons": []}
    _dump(bundle / "graph.json", graph)
    rehash(bundle)
    res = verify_bundle(bundle)
    assert res.status.value == "VERDICT_MISMATCH"
    assert (res.claimed_verdict, res.recomputed_verdict) == ("PASS", "BLOCK")


def test_policy_swapped(bundle):
    lax = (bundle / "policy.yaml").read_bytes().replace(b"allow: [apache-2.0, mit, bsd-3-clause]",
                                                        b"allow: [apache-2.0, mit, bsd-3-clause, llama3]")
    (bundle / "policy.yaml").write_bytes(lax)
    assert verify_bundle(bundle).status.value == "TAMPERED"
    rehash(bundle)
    assert verify_bundle(bundle).status.value == "VERDICT_MISMATCH"


def test_format_version_bump_is_invalid_version(bundle):
    cert = _load(bundle / "cert.json")
    cert["format"] = "mv-cert/1.0"
    _dump(bundle / "cert.json", cert)
    rehash(bundle)
    assert verify_bundle(bundle).status.value == "INVALID_VERSION"


def test_verifier_runs_with_network_disabled(audit_bundle, monkeypatch):
    def no_network(*a, **k):
        raise OSError("network disabled by test")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    assert verify_bundle(audit_bundle).status.value == "VERIFIED"


def test_verifier_is_independent_of_relate(audit_bundle):
    code = (
        "import sys; sys.modules['relate'] = None\n"
        "from app.certificates.verify import verify_bundle\n"
        f"r = verify_bundle({str(audit_bundle)!r})\n"
        "assert not any(m.startswith('app.graph') for m in sys.modules), 'graph layer imported'\n"
        "print(r.status.value)\n"
    )
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, timeout=60,
                         check=False)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "VERIFIED"


def test_simulation_bundle_verifies_and_detects_forged_rollback(store_path, tmp_path):
    work = tmp_path / "w.rl"
    shutil.copy(store_path, work)
    with GraphStore(work) as s:
        sim = simulate_replacement(s, "app:synthetic-support-bot", CHAT, rev_id("open-chat-0.5b-GGUF"), POLICY)
        info = export_simulation(s, POLICY, tmp_path / "sim", sim, created_at=CREATED)
    assert info["verdict"] == "PASS"
    res = verify_bundle(tmp_path / "sim")
    assert res.status.value == "VERIFIED", res.problems
    sim_doc = _load(tmp_path / "sim" / "simulation.json")
    sim_doc["rollback"]["restored"] = False
    _dump(tmp_path / "sim" / "simulation.json", sim_doc)
    rehash(tmp_path / "sim")
    assert verify_bundle(tmp_path / "sim").status.value == "VERDICT_MISMATCH"
