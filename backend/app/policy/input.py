"""Evaluation input: the complete, JSON-serializable data the pure evaluator sees (POLICY_SPEC §6, D-022).

Built from bounded Cypher reads (app.graph.queries.load_evaluation_input) or from a certificate bundle
(app.certificates.verify). Lists are kept sorted so canonical JSON of an input is deterministic.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.contracts.canonical import canonical_json, sha256_hex
from app.contracts.models import AncestryClaim, EvidenceGap, FoundationClaim, LicenseClaim

__all__ = [
    "AncestryClaimInput",
    "ArtifactInfo",
    "EvaluationInput",
    "RepositoryInfo",
    "RevisionInfo",
    "SlotInfo",
]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RevisionInfo(_In):
    id: str
    repo_id: str
    revision_sha: str
    resolved: bool = True
    pipeline_tag: str | None = None
    architecture: str | None = None
    param_count: int | None = None
    param_count_source: str | None = None
    synthetic: bool = False


class ArtifactInfo(_In):
    id: str
    revision_id: str
    path: str
    format: str
    header_status: str = "not_inspected"
    synthetic: bool = False


class RepositoryInfo(_In):
    id: str
    repo_id: str
    fetch_status: str
    gated: bool = False


class AncestryClaimInput(AncestryClaim):
    """Ancestry claim plus the parent revision it was resolved to (None when unresolved)."""

    parent_revision_id: str | None = None


class SlotInfo(_In):
    id: str
    application_id: str
    name: str
    task: str | None = None
    max_params: int | None = None
    allowed_architectures: list[str] | None = None
    allowed_formats: list[str] | None = None
    artifact_id: str | None = None


class EvaluationInput(_In):
    target_revision_id: str
    slot: SlotInfo | None = None
    revisions: list[RevisionInfo] = Field(default_factory=list)
    artifacts: list[ArtifactInfo] = Field(default_factory=list)
    repositories: list[RepositoryInfo] = Field(default_factory=list)
    license_claims: list[LicenseClaim] = Field(default_factory=list)
    ancestry_claims: list[AncestryClaimInput] = Field(default_factory=list)
    foundation_claims: list[FoundationClaim] = Field(default_factory=list)
    gaps: list[EvidenceGap] = Field(default_factory=list)
    # Nodes whose parents were not loaded because the loader hit a depth/node bound.
    frontier_ids: list[str] = Field(default_factory=list)

    def canonical(self) -> str:
        return canonical_json(self.model_dump(mode="json"))

    def sha256(self) -> str:
        return sha256_hex(self.canonical())

    def normalized(self) -> EvaluationInput:
        """Return a copy with every list sorted by id (deterministic serialization)."""
        return EvaluationInput(
            target_revision_id=self.target_revision_id,
            slot=self.slot,
            revisions=sorted(self.revisions, key=lambda r: r.id),
            artifacts=sorted(self.artifacts, key=lambda a: a.id),
            repositories=sorted(self.repositories, key=lambda r: r.id),
            license_claims=sorted(
                (c.model_copy(update={"evidence_ids": sorted(c.evidence_ids)}) for c in self.license_claims),
                key=lambda c: c.id,
            ),
            ancestry_claims=sorted(
                (c.model_copy(update={"evidence_ids": sorted(c.evidence_ids)}) for c in self.ancestry_claims),
                key=lambda c: c.id,
            ),
            foundation_claims=sorted(
                (c.model_copy(update={"evidence_ids": sorted(c.evidence_ids)}) for c in self.foundation_claims),
                key=lambda c: c.id,
            ),
            gaps=sorted(self.gaps, key=lambda g: g.id),
            frontier_ids=sorted(set(self.frontier_ids)),
        )
