"""Foundation-origin evidence → FoundationClaims (POLICY_SPEC §4.3). Pure; used by `reconcile.derive`.

A FoundationClaim records what a source asserts about a revision being a foundation-model root and how that source is
bound to the exact revision. Whether the claim *establishes* a root is decided by the policy (engine), never here.

Supported source kinds (anything else never yields a claim, so the root stays UNDECLARED_ROOT):
- `org_attestation`: the organization's own registry statement about an exact revision id → `attested_root`,
  binding `org_asserted`. Never manufactured by ModelVeto; only an organization supplies it.
- `publisher_documentation`: a publisher-authored document with a verbatim excerpt and a content hash. The reviewed
  assertion class is the record's `normalized_value` (closed vocabulary, `FoundationAssertion`); anything else is
  treated as the weak `training_mentioned`. Binding (general rule, not model-specific):
    * `exact_revision`: the document is a file of the subject's own repository at the subject's commit
      (`https://huggingface.co/<repo>/resolve/<sha>/<path>`, and `revision_sha == sha`);
    * `cited_by_exact_revision`: the document is an external VERSIONED document (supported: arXiv `<id>v<N>`) whose
      identifier is cited by the subject's pinned model card, recorded as a `model_card` evidence record with field
      `publisher_documentation.citation` at the same commit;
    * otherwise `unbound` (revision mismatch, unversioned or unsupported locator, missing content hash, no citation).
Publisher documentation is publisher-DECLARED evidence, not an independent guarantee of training provenance.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from app.contracts.ids import foundation_claim_id
from app.contracts.models import (
    ClaimSource,
    EvidenceRecord,
    EvidenceStatus,
    FoundationAssertion,
    FoundationBinding,
    FoundationClaim,
)

__all__ = ["CITATION_FIELD", "FOUNDATION_FIELD", "document_family", "foundation_claims", "pinned_file"]

FOUNDATION_FIELD = "foundation_root"
CITATION_FIELD = "publisher_documentation.citation"
_HF_FILE = re.compile(r"^https://huggingface\.co/(?P<repo>[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*)"
                      r"/resolve/(?P<sha>[0-9a-f]{40})/(?P<path>[A-Za-z0-9_.\-/]+)$")
_ARXIV = re.compile(r"^https://arxiv\.org/(?:abs|html|pdf)/(?P<id>\d{4}\.\d{4,5})v(?P<v>[1-9]\d{0,2})$")
_PUBLISHER_ASSERTIONS = {FoundationAssertion.PRETRAINING_DECLARED, FoundationAssertion.TRAINING_MENTIONED,
                         FoundationAssertion.DERIVATION_DECLARED}


def pinned_file(url: str) -> tuple[str, str, str] | None:
    """(repo, sha, path) when `url` is a commit-pinned Hugging Face file URL; else None."""
    m = _HF_FILE.match(url)
    return (m.group("repo"), m.group("sha"), m.group("path")) if m else None


def document_family(url: str) -> str | None:
    """Stable identifier of a supported external versioned document (e.g. 'arxiv:2502.02737'); else None."""
    m = _ARXIV.match(url)
    return f"arxiv:{m.group('id')}" if m else None


def _split(rev: str) -> tuple[str, str]:
    repo, sha = rev.removeprefix("hf:").rsplit("@", 1)
    return repo, sha


def _own_pinned(r: EvidenceRecord, repo: str, sha: str) -> bool:
    pf = pinned_file(r.url)
    return pf is not None and pf[0].casefold() == repo.casefold() and pf[1] == sha and r.revision_sha == sha


def _binding(r: EvidenceRecord, repo: str, sha: str, citations: set[str]) -> FoundationBinding:
    if r.content_sha256 is None:
        return FoundationBinding.UNBOUND
    if pinned_file(r.url) is not None:
        return FoundationBinding.EXACT_REVISION if _own_pinned(r, repo, sha) else FoundationBinding.UNBOUND
    fam = document_family(r.url)
    return FoundationBinding.CITED_BY_EXACT_REVISION if fam and fam in citations else FoundationBinding.UNBOUND


def foundation_claims(rev: str, own: Iterable[EvidenceRecord]) -> list[FoundationClaim]:
    """Foundation claims for revision `rev` from its own evidence records (status ok, field `foundation_root`)."""
    repo, sha = _split(rev)
    recs = [r for r in own if r.subject_id == rev and r.status is EvidenceStatus.OK and r.raw_value is not None]
    citations = {r.raw_value.strip() for r in recs
                 if r.source_kind.value == "model_card" and r.field == CITATION_FIELD and _own_pinned(r, repo, sha)}
    out = []
    for r in recs:
        if r.field != FOUNDATION_FIELD:
            continue
        kind = r.source_kind.value
        if kind == "org_attestation":
            src, assertion, binding = ClaimSource.ORG_ATTESTATION, FoundationAssertion.ATTESTED_ROOT, \
                FoundationBinding.ORG_ASSERTED
        elif kind == "publisher_documentation":
            src = ClaimSource.PUBLISHER_DOCUMENTATION
            try:
                assertion = FoundationAssertion(r.normalized_value or "")
            except ValueError:
                assertion = FoundationAssertion.TRAINING_MENTIONED
            if assertion not in _PUBLISHER_ASSERTIONS:  # a publisher can never self-issue an org attestation
                assertion = FoundationAssertion.TRAINING_MENTIONED
            binding = _binding(r, repo, sha, citations)
        else:
            continue  # unsupported source kind: no foundation claim (root remains undeclared)
        basis = r.raw_value[:512]
        out.append(FoundationClaim(
            id=foundation_claim_id(rev, src.value, assertion.value, binding.value, basis, [r.id]), subject_id=rev,
            asserted_by=src, assertion=assertion, binding=binding, basis=basis, evidence_ids=[r.id]))
    return out
