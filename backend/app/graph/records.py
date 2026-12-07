"""Write-side records for the Relate application graph (GRAPH_SCHEMA mv-graph/0.2).

These describe what the graph writer accepts. Evidence and claim types come from the shared contracts.
A `GraphDataset` is the unit handed to the writer by reconciliation (MV-007) or by labeled synthetic fixtures.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.contracts.models import (
    SHA40_PATTERN,
    AncestryClaim,
    EvidenceGap,
    EvidenceRecord,
    FoundationClaim,
    LicenseClaim,
)

__all__ = [
    "ApplicationRecord",
    "ArtifactRecord",
    "GraphDataset",
    "ParentResolution",
    "RepositoryRecord",
    "RevisionRecord",
    "SlotRecord",
    "artifact_id",
    "repository_id",
    "revision_id",
]

_REPO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}/[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")


def repository_id(repo_id: str) -> str:
    if not _REPO_RE.match(repo_id):
        raise ValueError(f"invalid repository id: {repo_id!r}")
    return f"hf:{repo_id}"


def revision_id(repo_id: str, sha: str) -> str:
    if not re.fullmatch(SHA40_PATTERN[1:-1], sha):
        raise ValueError(f"revision sha must be 40 lowercase hex chars: {sha!r}")
    return f"{repository_id(repo_id)}@{sha}"


def artifact_id(repo_id: str, sha: str, path: str) -> str:
    if not path or path.startswith(("/", "\\")) or ".." in path.split("/") or "\\" in path:
        raise ValueError(f"unsafe artifact path: {path!r}")
    revision_id(repo_id, sha)
    return f"art:{repo_id}@{sha}/{path}"


class _Rec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RepositoryRecord(_Rec):
    id: str
    repo_id: str
    host: Literal["huggingface"] = "huggingface"
    gated: bool = False
    private: bool = False
    pipeline_tag: str | None = None
    library_name: str | None = None
    last_seen_sha: str | None = Field(default=None, pattern=SHA40_PATTERN)
    fetch_status: Literal["ok", "not_found", "gated", "private", "error", "not_fetched"]
    synthetic: bool = False

    @model_validator(mode="after")
    def _id_matches(self) -> RepositoryRecord:
        if self.id != repository_id(self.repo_id):
            raise ValueError("repository id must be hf:<repo_id>")
        return self


class RevisionRecord(_Rec):
    id: str
    repo_id: str
    revision_sha: str = Field(pattern=SHA40_PATTERN)
    resolved: bool = True
    pinned_basis: Literal["fetched_at_sha", "head_at_fetch"] = "fetched_at_sha"
    retrieved_at: str
    pipeline_tag: str | None = None
    architecture: str | None = None
    param_count: int | None = Field(default=None, ge=0)
    param_count_source: str | None = None
    synthetic: bool = False

    @model_validator(mode="after")
    def _id_matches(self) -> RevisionRecord:
        if self.id != revision_id(self.repo_id, self.revision_sha):
            raise ValueError("revision id must be hf:<repo_id>@<sha40>")
        return self


class ArtifactRecord(_Rec):
    id: str
    revision_id: str
    path: str
    format: Literal["gguf", "safetensors", "other"]
    size_bytes: int | None = Field(default=None, ge=0)
    lfs_sha256: str | None = None
    header_status: Literal[
        "not_inspected", "ok", "range_not_supported", "byte_cap_exceeded", "timeout", "parse_error",
        "http_error", "redirect_refused",
    ] = "not_inspected"
    synthetic: bool = False


class ParentResolution(_Rec):
    """Materialize `DERIVED_FROM` for an ancestry claim whose parent repo resolved to a fetched revision."""

    claim_id: str
    parent_revision_id: str


class ApplicationRecord(_Rec):
    id: str = Field(pattern=r"^app:[a-z0-9][a-z0-9-]{0,63}$")
    name: str
    description: str | None = None
    synthetic: bool
    manifest_sha256: str | None = None


class SlotRecord(_Rec):
    id: str = Field(pattern=r"^slot:[a-z0-9][a-z0-9-]{0,63}/[a-z0-9][a-z0-9_-]{0,63}$")
    application_id: str
    name: str
    task: str | None = None
    max_params: int | None = Field(default=None, ge=1)
    allowed_architectures: list[str] | None = None
    allowed_formats: list[str] | None = None
    notes: str | None = None
    uses_revision_id: str
    uses_artifact_id: str | None = None


class GraphDataset(_Rec):
    corpus: Literal["synthetic", "real"]
    repositories: list[RepositoryRecord] = Field(default_factory=list)
    revisions: list[RevisionRecord] = Field(default_factory=list)
    artifacts: list[ArtifactRecord] = Field(default_factory=list)
    evidence: list[EvidenceRecord] = Field(default_factory=list)
    license_claims: list[LicenseClaim] = Field(default_factory=list)
    ancestry_claims: list[AncestryClaim] = Field(default_factory=list)
    foundation_claims: list[FoundationClaim] = Field(default_factory=list)
    parent_resolutions: list[ParentResolution] = Field(default_factory=list)
    gaps: list[EvidenceGap] = Field(default_factory=list)
    applications: list[ApplicationRecord] = Field(default_factory=list)
    slots: list[SlotRecord] = Field(default_factory=list)
