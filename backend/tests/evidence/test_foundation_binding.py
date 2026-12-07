"""Foundation-origin evidence → claims (POLICY_SPEC §4.3 binding rule) and the reviewed publisher capture.

Expected (written before running), for root R = hf:pub/base@<A>:
- publisher doc = R's own README at commit A, content hash present → pretraining_declared / exact_revision
- R's README at another commit B (revision mismatch)                → unbound
- versioned arXiv doc + citation record from R's card at A           → cited_by_exact_revision
- versioned arXiv doc without citation / citation from commit B      → unbound
- unversioned arXiv URL, or no content hash                          → unbound
- unknown or `attested_root` class from a publisher                  → training_mentioned (never a root attestation)
- `foundation_root` from model_card / hub_api (unsupported kinds)    → no claim
- the committed real SmolLM2 records                                 → 4 claims, all pretraining_declared and bound
- capture refuses: excerpt not verbatim; card does not cite the external document; unpinned URL
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.contracts.ids import new_evidence_record
from app.contracts.models import EvidenceRecord
from app.evidence.foundation import CITATION_FIELD, foundation_claims
from app.evidence.publisher import DeclarationError, capture
from app.evidence.reconcile import ReconcileContext, derive

A, B_ = "a" * 40, "b" * 40
R = f"hf:pub/base@{A}"
ROOT = Path(__file__).resolve().parents[3]


def doc(url: str, *, kind: str = "publisher_documentation", cls: str | None = "pretraining_declared",
        sha: str | None = A, content: str | None = "c" * 64, field: str = "foundation_root",
        raw: str = "we trained base on 2T tokens") -> EvidenceRecord:
    return new_evidence_record(source_kind=kind, url=url, revision_sha=sha, subject_id=R, field=field, raw_value=raw,
                               normalized_value=cls, content_sha256=content, retrieved_at="2026-12-06T00:00:00Z",
                               parser="test", parser_version="1", status="ok")


def card(sha: str = A) -> str:
    return f"https://huggingface.co/pub/base/resolve/{sha}/README.md"


def cite(sha: str = A) -> EvidenceRecord:
    return doc(card(sha), kind="model_card", cls="https://arxiv.org/abs/2502.00001", field=CITATION_FIELD,
               raw="arxiv:2502.00001", sha=sha)


def one(*records):
    out = [(c.asserted_by.value, c.assertion.value, c.binding.value) for c in foundation_claims(R, records)]
    return out


def test_exact_revision_binding_and_revision_mismatch():
    assert one(doc(card())) == [("publisher_documentation", "pretraining_declared", "exact_revision")]
    assert one(doc(card(B_), sha=B_)) == [("publisher_documentation", "pretraining_declared", "unbound")]
    assert one(doc(card(B_), sha=A)) == [("publisher_documentation", "pretraining_declared", "unbound")]


def test_external_versioned_document_requires_citation_from_the_pinned_card():
    arxiv = "https://arxiv.org/html/2502.00001v1"
    assert one(doc(arxiv, sha=None), cite())[0][2] == "cited_by_exact_revision"
    assert one(doc(arxiv, sha=None))[0][2] == "unbound"
    assert one(doc(arxiv, sha=None), cite(B_))[0][2] == "unbound"
    assert one(doc("https://arxiv.org/abs/2502.00001", sha=None), cite())[0][2] == "unbound"  # unversioned
    assert one(doc(arxiv, sha=None, content=None), cite())[0][2] == "unbound"


def test_assertion_vocabulary_is_closed_and_publishers_cannot_attest():
    assert one(doc(card(), cls="from_scratch_trust_me"))[0][1] == "training_mentioned"
    assert one(doc(card(), cls="attested_root"))[0][1] == "training_mentioned"
    assert one(doc(card(), cls=None))[0][1] == "training_mentioned"
    assert one(doc(card(), cls="derivation_declared"))[0][1] == "derivation_declared"


def test_unsupported_source_kinds_never_yield_foundation_claims():
    assert one(doc(card(), kind="model_card"), doc(card(), kind="hub_api")) == []


def test_derive_emits_foundation_claims_for_revisions():
    d = derive([doc(card())], ReconcileContext(revisions={R: "pub/base"}))
    assert [(c.subject_id, c.binding.value) for c in d.foundation_claims] == [(R, "exact_revision")]


def test_committed_real_publisher_records_bind_to_exact_smollm2_roots():
    recs = [EvidenceRecord.model_validate(r) for r in json.loads(
        (ROOT / "data/evidence/publisher-origin/records-2026-12-06.json").read_bytes())]
    roots = sorted({r.subject_id for r in recs})
    assert roots == ["hf:HuggingFaceTB/SmolLM2-135M@93efa2f097d58c2a74874c7e644dbc9b0cee75a2",
                     "hf:HuggingFaceTB/SmolLM2-360M@f8027fd0eaeea54caa13c31d31b9fdc459c38b49"]
    claims = [c for root in roots for c in foundation_claims(root, recs)]
    assert sorted((c.assertion.value, c.binding.value) for c in claims) == [
        ("pretraining_declared", "cited_by_exact_revision"), ("pretraining_declared", "cited_by_exact_revision"),
        ("pretraining_declared", "exact_revision"), ("pretraining_declared", "exact_revision")]
    assert all(not r.synthetic and r.source_kind.value != "org_attestation" for r in recs)


# ------------------------------------------------------------------ capture (fake fetcher, no network)
CARD = b"---\nlicense: apache-2.0\n---\nMore details in our paper: https://arxiv.org/abs/2502.00001\n" \
       b"The base model was trained on 2 trillion tokens from scratch data mix.\n"
PAPER = b"<!DOCTYPE html><html><body><p>we also trained <b>base</b> (trained on 2T tokens)</p></body></html>"


def write_decl(tmp_path: Path, docs: list[dict]) -> Path:
    import yaml

    p = tmp_path / "d.yaml"
    p.write_text(yaml.safe_dump({"format": "mv-publisher-origin/1", "reviewed_by": "test",
                                 "declarations": [{"subject": R, "documents": docs}]}), encoding="utf-8")
    return p


def fake(pages: dict[str, bytes]):
    return lambda url: (200, pages[url]) if url in pages else (404, b"")


def test_capture_emits_bound_records(tmp_path):
    arxiv = "https://arxiv.org/html/2502.00001v1"
    decl = write_decl(tmp_path, [
        {"url": card(), "assertion": "pretraining_declared",
         "excerpts": ["The base model was trained on 2 trillion tokens"]},
        {"url": arxiv, "family": "arxiv:2502.00001", "cited_by_card_as": "https://arxiv.org/abs/2502.00001",
         "assertion": "pretraining_declared", "excerpts": ["we also trained base (trained on 2T tokens)"]}])
    recs = capture(decl, fake({card(): CARD, arxiv: PAPER}), retrieved_at="2026-12-06T00:00:00Z")
    assert sorted(c.binding.value for c in foundation_claims(R, recs)) == ["cited_by_exact_revision",
                                                                           "exact_revision"]


@pytest.mark.parametrize("entry,pages", [
    ({"url": card(), "assertion": "pretraining_declared", "excerpts": ["The base model was trained from nothing"]},
     {card(): CARD}),
    ({"url": "https://arxiv.org/html/2502.00002v1", "family": "arxiv:2502.00002",
      "cited_by_card_as": "https://arxiv.org/abs/2502.00002", "assertion": "pretraining_declared",
      "excerpts": ["we also trained base (trained on 2T tokens)"]},
     {"https://arxiv.org/html/2502.00002v1": PAPER, card(): CARD}),
    ({"url": "https://huggingface.co/pub/base/resolve/main/README.md", "assertion": "pretraining_declared",
      "excerpts": ["The base model was trained on 2 trillion tokens"]}, {}),
    ({"url": card(), "assertion": "attested_root", "excerpts": ["The base model was trained on 2 trillion tokens"]},
     {card(): CARD}),
])
def test_capture_refuses_unverifiable_declarations(tmp_path, entry, pages):
    with pytest.raises(DeclarationError):
        capture(write_decl(tmp_path, [entry]), fake(pages))
