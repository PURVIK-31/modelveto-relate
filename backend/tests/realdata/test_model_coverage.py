"""Expanded REAL model coverage (2026-12-06): registry integrity, verdict regressions, isolation, certificates.

Expected outcomes, derived from the reviewed evidence and POLICY_SPEC before running:
- every reviewed declaration names a revision in the canonical snapshot, cites only files pinned to that exact commit
  (or a cited versioned arXiv document), and every captured record binds (`exact_revision`/`cited_by_exact_revision`);
  rejected candidates carry no declaration;
- strict-permissive: no PASS anywhere (no organization attestations in real data);
- publisher-documented-origin: Qwen3-8B-GGUF and OLMo-2-1B-Instruct GGUF PASS through their declared roots;
  after the final evidence review (2026-12-06) Phi-3.5-mini GGUF and Mistral-7B-v0.1 GGUF are UNKNOWN (UNDECLARED_ROOT:
  Phi-3.5 withdrawn for an undeclared predecessor; Mistral reclassified training_mentioned, which is not accepted); TinyLlama-Chat GGUF UNKNOWN (UNDECLARED_ROOT: its publisher declares derivation, not a
  pretraining run); Qwen2.5-3B-Instruct GGUF UNKNOWN (UNSUPPORTED_LICENSE_EXPRESSION: license `other`);
  OLMo-2-7B-Instruct GGUF UNKNOWN (renamed parent, redirect refused); Mistral-7B-Instruct-v0.2 GGUF UNKNOWN
  (UNDECLARED_ROOT); Doey stays BLOCK;
- illustrative ACME policy: SmolLM2-135M GGUF PASS with ILLUSTRATIVE disclosure; Mistral-7B-v0.1 GGUF UNKNOWN (ACME
  never approved it); evaluating it changes no strict-permissive verdict and leaves the logical snapshot unchanged;
- committed scenario certificates verify offline; real ones contain no org-registry evidence, the illustrative one does.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from app.certificates.verify import verify_bundle
from app.evidence.corpus import finalize, load_evidence_snapshot
from app.evidence.foundation import document_family, foundation_claims, pinned_file
from app.graph.snapshot import logical_snapshot
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter
from app.policy.profile import load_policy
from app.policy.service import audit_revision

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = json.loads((ROOT / "data" / "modelveto.manifest.json").read_bytes())
SNAPSHOT = ROOT / MANIFEST["built_from"]["evidence_snapshot"]
DECL = yaml.safe_load((ROOT / "data/evidence/publisher-origin/declarations.yaml").read_bytes())
REJECTED = yaml.safe_load((ROOT / "data/evidence/publisher-origin/rejected.yaml").read_bytes())
RECORDS = [r for f in sorted((ROOT / "data/evidence/publisher-origin").glob("records-*.json"))
           for r in json.loads(f.read_bytes())]
STRICT = load_policy("policy:strict-permissive@1")
PUB = load_policy("policy:publisher-documented-origin@1")
ACME = load_policy("policy:acme-illustrative-strict@1")
R = {
    "qwen3_8b": "hf:Qwen/Qwen3-8B-GGUF@7c41481f57cb95916b40956ab2f0b139b296d974",
    "phi35": "hf:bartowski/Phi-3.5-mini-instruct-GGUF@6d70da17e749a471ccb62ade694486011a75cda3",
    "olmo1b": "hf:allenai/OLMo-2-0425-1B-Instruct-GGUF@62f8c199538474c3e33ed5d7e0580abd66686a27",
    "mistral": "hf:TheBloke/Mistral-7B-v0.1-GGUF@d4ae605152c8de0d6570cf624c083fa57dd0d551",
    "tinyllama_chat": "hf:TheBloke/TinyLlama-1.1B-Chat-v1.0-GGUF@52e7645ba7c309695bec7ac98f4f005b139cf465",
    "qwen25_3b": "hf:Qwen/Qwen2.5-3B-Instruct-GGUF@7dabda4d13d513e3e842b20f0d435c732f172cbe",
    "olmo7b": "hf:bartowski/OLMo-2-1124-7B-Instruct-GGUF@01a56cca7da47f11851889af56ec36a9e75ceac8",
    "mistral_instr": "hf:TheBloke/Mistral-7B-Instruct-v0.2-GGUF@3a6fbf4a41a1d52e415a4958cde6856d34b2db93",
    "doey": "hf:DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF@a943905f9d0fe4bb21beaca5702b9e75cd9e16ba",
    "s135": "hf:bartowski/SmolLM2-135M-Instruct-GGUF@09816acd5d99df7be770d85ea30822623dab342c",
}


@pytest.fixture(scope="module")
def build():
    return load_evidence_snapshot(SNAPSHOT)


@pytest.fixture(scope="module")
def store_path(tmp_path_factory, build):
    p = tmp_path_factory.mktemp("cov") / "real.rl"
    ds, _ = finalize(build)
    with GraphStore(p) as s:
        GraphWriter(s).load_dataset(ds)
        GraphWriter(s).record_cycle_gaps()
    return p


def _full(prefix_id: str, build) -> str:
    """Resolve the fixed ids above against the snapshot (they are full 40-char ids; fail loudly otherwise)."""
    assert prefix_id in build.revisions, prefix_id
    return prefix_id


def test_declarations_are_bound_to_exact_revisions_in_the_snapshot(build):
    decls = DECL["declarations"]
    assert len(decls) == 23 and len({d["subject"] for d in decls}) == 23  # 25 - 2 withdrawn (final review)
    for d in decls:
        assert d["subject"] in build.revisions, d["subject"]
        sha = d["subject"].rsplit("@", 1)[1]
        for doc in d["documents"]:
            pf = pinned_file(doc["url"])
            assert (pf is not None and pf[1] == sha) or document_family(doc["url"]) is not None, doc["url"]
            assert doc["assertion"] in ("pretraining_declared", "training_mentioned")
    by_subject: dict[str, list] = {}
    for r in RECORDS:
        by_subject.setdefault(r["subject_id"], []).append(r)
    assert set(by_subject) == {d["subject"] for d in decls}
    from app.contracts.models import EvidenceRecord
    for subject, recs in by_subject.items():
        claims = foundation_claims(subject, [EvidenceRecord.model_validate(r) for r in recs])
        assert claims and all(c.binding.value in ("exact_revision", "cited_by_exact_revision") for c in claims)


def test_rejected_candidates_have_no_declaration():
    declared = {d["subject"] for d in DECL["declarations"]}
    for r in REJECTED["rejections"]:
        assert r["subject"] not in declared and r["reason"] and r["detail"]


def _codes(res):
    return {r.code.value for r in res.reasons if r.severity.value != "INFO"}


def test_expanded_real_verdicts(store_path, build):
    with GraphStore(store_path, read_only=True) as s:
        for key, root in (("qwen3_8b", "Qwen/Qwen3-8B-Base"), ("olmo1b", "allenai/OLMo-2-0425-1B")):
            res = audit_revision(s, _full(R[key], build), PUB)
            assert (res.verdict.value, res.approved) == ("PASS", True), key
            info = [r for r in res.reasons if r.code.value == "FOUNDATION_ROOT_EVIDENCED"]
            assert any(r.subject_id.startswith(f"hf:{root}@") and "publisher-declared" in r.message for r in info)
        expect = {"tinyllama_chat": {"UNDECLARED_ROOT"}, "qwen25_3b": {"UNSUPPORTED_LICENSE_EXPRESSION"},
                  "mistral_instr": {"UNDECLARED_ROOT"}, "phi35": {"UNDECLARED_ROOT"}, "mistral": {"UNDECLARED_ROOT"}}
        for key, codes in expect.items():
            res = audit_revision(s, _full(R[key], build), PUB)
            assert res.verdict.value == "UNKNOWN" and codes <= _codes(res), (key, _codes(res))
        olmo7 = audit_revision(s, _full(R["olmo7b"], build), PUB)
        assert olmo7.verdict.value == "UNKNOWN" and _codes(olmo7) & {"INACCESSIBLE_PARENT", "UNRESOLVED_PARENT"}
        assert audit_revision(s, R["doey"], PUB).verdict.value == "BLOCK"
        ids = [r["id"] for r in s.run("MATCH (v:ModelRevision) RETURN v.id AS id")]
        assert not [i for i in ids if audit_revision(s, i, STRICT).verdict.value == "PASS"]


def test_illustrative_registry_is_isolated_from_genuine_policies(store_path, tmp_path):
    work = tmp_path / "work.rl"
    work.write_bytes(store_path.read_bytes())
    with GraphStore(work) as s:
        ids = [r["id"] for r in s.run("MATCH (v:ModelRevision) RETURN v.id AS id ORDER BY id")]
        before = {i: audit_revision(s, i, STRICT).model_dump_json() for i in ids}
        snap = logical_snapshot(s)
        acme = audit_revision(s, R["s135"], ACME)
        assert acme.verdict.value == "PASS"
        assert any("ILLUSTRATIVE" in r.message for r in acme.reasons if r.code.value == "FOUNDATION_ROOT_EVIDENCED")
        assert audit_revision(s, R["mistral"], ACME).verdict.value == "UNKNOWN"  # ACME never approved Mistral
        assert logical_snapshot(s) == snap
        after = {i: audit_revision(s, i, STRICT).model_dump_json() for i in ids}
    assert after == before  # byte-identical strict-permissive results


@pytest.mark.parametrize("bundle", sorted((ROOT / "data/certificates/real/scenarios").iterdir()), ids=lambda p: p.name)
def test_committed_real_scenario_certificates_verify(bundle):
    v = verify_bundle(bundle)
    assert v.status.value == "VERIFIED" and v.recomputed_verdict == "PASS", v.problems
    assert not any("org-registry://" in p.read_text(encoding="utf-8") for p in (bundle / "evidence").glob("*.json"))


def test_committed_illustrative_certificate_verifies_and_discloses():
    bundle = ROOT / "data/certificates/illustrative/demo-local-assistant--acme-illustrative-strict"
    v = verify_bundle(bundle)
    assert v.status.value == "VERIFIED" and v.recomputed_verdict == "PASS", v.problems
    texts = [p.read_text(encoding="utf-8") for p in (bundle / "evidence").glob("*.json")]
    assert any("org-registry://acme-illustrative" in t and "ILLUSTRATIVE" in t for t in texts)
    assert "acme-illustrative-strict" in (bundle / "cert.json").read_text(encoding="utf-8")
