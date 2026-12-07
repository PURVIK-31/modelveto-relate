"""Tiny builder for SYNTHETIC evaluation inputs used by pure policy-engine tests.

All repos are `syn/<name>`; SHAs are derived from the name; every record is flagged synthetic.
"""

from __future__ import annotations

import hashlib

from app.contracts.canonical import evidence_id
from app.contracts.ids import ancestry_claim_id, foundation_claim_id, gap_id, license_claim_id
from app.contracts.models import EvidenceGap, FoundationClaim, LicenseClaim
from app.policy.input import (
    AncestryClaimInput,
    ArtifactInfo,
    EvaluationInput,
    RepositoryInfo,
    RevisionInfo,
    SlotInfo,
)


def sha(name: str) -> str:
    return hashlib.sha1(name.encode()).hexdigest()


def rid(name: str) -> str:
    return f"hf:syn/{name}@{sha(name)}"


def ev(subject: str, field: str, value: str) -> str:
    return evidence_id({"subject_id": subject, "field": field, "raw_value": value, "synthetic": True})


class B:
    def __init__(self) -> None:
        self.revs: dict[str, RevisionInfo] = {}
        self.arts: list[ArtifactInfo] = []
        self.repos: dict[str, RepositoryInfo] = {}
        self.lcs: list[LicenseClaim] = []
        self.acs: list[AncestryClaimInput] = []
        self.fcs: list[FoundationClaim] = []
        self.gaps: list[EvidenceGap] = []

    def rev(self, name: str, *licenses: tuple[str, str] | str, root: str | None = None, **props) -> B:
        r = rid(name)
        self.revs[r] = RevisionInfo(id=r, repo_id=f"syn/{name}", revision_sha=sha(name), synthetic=True, **props)
        for lic in licenses:
            src, val = ("model_card", lic) if isinstance(lic, str) else lic
            self.license(r, src, val)
        if root:
            self.foundation(r, root)
        return self

    def license(self, subject: str, src: str, value: str) -> B:
        e = [ev(subject, f"{src}.license", value)]
        self.lcs.append(LicenseClaim(id=license_claim_id(subject, src, value, e), subject_id=subject,
                                     asserted_by=src, value_raw=value, recognized=True, status="ok",
                                     evidence_ids=e))
        return self

    def foundation(self, subject: str, src: str = "org_attestation", *, assertion: str | None = None,
                   binding: str | None = None, basis: str = "test") -> B:
        assertion = assertion or ("attested_root" if src == "org_attestation" else "pretraining_declared")
        binding = binding or ("org_asserted" if src == "org_attestation" else "exact_revision")
        e = [ev(subject, f"{src}.foundation.{assertion}.{binding}", "foundation")]
        self.fcs.append(FoundationClaim(
            id=foundation_claim_id(subject, src, assertion, binding, basis, e), subject_id=subject,
            asserted_by=src, assertion=assertion, binding=binding, basis=basis, evidence_ids=e))
        return self

    def parent(self, child: str, parent: str, relation: str = "finetune", *, resolved: bool = True,
               fetch_status: str = "ok", basis: str = "pinned_by_source") -> B:
        c = rid(child)
        repo = f"syn/{parent}"
        e = [ev(c, "cardData.base_model", repo)]
        self.acs.append(AncestryClaimInput(
            id=ancestry_claim_id(c, repo, relation, e), child_id=c, parent_repo_id=repo, relation=relation,
            asserted_by="model_card", parent_basis=basis, evidence_ids=e,
            parent_revision_id=rid(parent) if resolved else None,
        ))
        self.repos[repo] = RepositoryInfo(id=f"hf:{repo}", repo_id=repo, fetch_status=fetch_status,
                                          gated=fetch_status == "gated")
        return self

    def gap(self, name: str, kind: str, detail: str = "synthetic gap") -> B:
        s = rid(name)
        self.gaps.append(EvidenceGap(id=gap_id(s, kind, detail), subject_id=s, kind=kind, detail=detail))
        return self

    def artifact(self, rev: str, path: str, fmt: str = "gguf", *licenses: tuple[str, str]) -> str:
        a = f"art:syn/{rev}@{sha(rev)}/{path}"
        self.arts.append(ArtifactInfo(id=a, revision_id=rid(rev), path=path, format=fmt, header_status="ok",
                                      synthetic=True))
        for src, val in licenses:
            self.license(a, src, val)
        return a

    def build(self, target: str, slot: SlotInfo | None = None, frontier: list[str] | None = None) -> EvaluationInput:
        return EvaluationInput(
            target_revision_id=rid(target), slot=slot, revisions=list(self.revs.values()), artifacts=self.arts,
            repositories=list(self.repos.values()), license_claims=self.lcs, ancestry_claims=self.acs,
            foundation_claims=self.fcs, gaps=self.gaps, frontier_ids=frontier or [],
        ).normalized()


def slot(**req) -> SlotInfo:
    return SlotInfo(id="slot:syn-app/chat", application_id="app:syn-app", name="chat", **req)
