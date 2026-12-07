"""Project dependency manifest (MV-010, API_CONTRACT §6). Safe YAML → validated model → Application/Slots in graph."""

from __future__ import annotations

import re

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.contracts.canonical import sha256_hex
from app.graph.records import ApplicationRecord, SlotRecord, artifact_id, repository_id, revision_id
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter

__all__ = ["Manifest", "ManifestError", "apply_manifest", "manifest_records", "parse_manifest"]

MAX_MANIFEST_BYTES = 64 * 1024


class ManifestError(ValueError):
    """Invalid manifest (API error code `invalid_input`)."""


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ManifestApplication(_M):
    id: str = Field(pattern=r"^app:[a-z0-9][a-z0-9-]{0,63}$")
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    synthetic: bool  # required: illustrative wiring must say so explicitly


class ManifestModel(_M):
    repo_id: str = Field(max_length=200)
    revision: str | None = Field(default=None, pattern=r"^[0-9a-f]{40}$")
    artifact: str | None = Field(default=None, max_length=500)


class ManifestRequirements(_M):
    task: str | None = Field(default=None, max_length=100)
    max_params: int | None = Field(default=None, ge=1)
    allowed_architectures: list[str] | None = None
    allowed_formats: list[str] | None = None


class ManifestSlot(_M):
    name: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")
    model: ManifestModel
    requirements: ManifestRequirements = ManifestRequirements()


class Manifest(_M):
    application: ManifestApplication
    slots: list[ManifestSlot] = Field(min_length=1, max_length=100)
    sha256: str = ""


def parse_manifest(data: bytes) -> Manifest:
    if len(data) > MAX_MANIFEST_BYTES:
        raise ManifestError("manifest too large")
    try:
        doc = yaml.safe_load(data.decode("utf-8"))
    except (UnicodeDecodeError, yaml.YAMLError) as exc:
        raise ManifestError(f"manifest is not valid UTF-8 YAML: {exc}") from None
    if not isinstance(doc, dict):
        raise ManifestError("manifest must be a mapping")
    try:
        m = Manifest.model_validate({**doc, "sha256": sha256_hex(data)})
    except ValidationError as exc:
        raise ManifestError(f"invalid manifest: {exc.errors(include_url=False)[:3]}") from None
    names = [s.name for s in m.slots]
    if len(set(names)) != len(names):
        raise ManifestError("duplicate slot names")
    for s in m.slots:
        try:
            repository_id(s.model.repo_id)
        except ValueError as exc:
            raise ManifestError(str(exc)) from None
    return m


def _slug(app_id: str) -> str:
    return app_id.removeprefix("app:")


def apply_manifest(store: GraphStore, manifest: Manifest) -> list[str]:
    """Write the application and its slots (committed). Each slot's model must already be ingested. Returns notes."""
    app, slots, notes = manifest_records(store, manifest)
    with store.write_transaction():
        GraphWriter(store).upsert_application(app, slots)
    return notes


def manifest_records(store: GraphStore, manifest: Manifest) -> tuple[ApplicationRecord, list[SlotRecord], list[str]]:
    """Validate a manifest against the store and build its records without writing anything."""
    corpus = store.corpus()
    if corpus == "synthetic" and not manifest.application.synthetic:
        raise ManifestError("a synthetic store only accepts manifests with application.synthetic: true")
    notes: list[str] = []
    slots: list[SlotRecord] = []
    for s in manifest.slots:
        repo = s.model.repo_id
        sha = s.model.revision
        if sha is None:
            row = store.single("MATCH (r:ModelRepository {id: $id}) RETURN r.last_seen_sha AS sha",
                               {"id": repository_id(repo)})
            if not row or not row["sha"]:
                raise ManifestError(f"slot {s.name}: unpinned model {repo} is not ingested")
            sha = row["sha"]
            notes.append(f"slot {s.name}: unpinned {repo} resolved to head observed at ingest {sha}")
        rid = revision_id(repo, sha)
        if store.single("MATCH (v:ModelRevision {id: $id}) RETURN v.id AS id", {"id": rid}) is None:
            raise ManifestError(f"slot {s.name}: revision {rid} is not ingested")
        art = None
        if s.model.artifact:
            try:
                art = artifact_id(repo, sha, s.model.artifact)
            except ValueError as exc:
                raise ManifestError(f"slot {s.name}: {exc}") from None
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", _slug(manifest.application.id)):
            raise ManifestError("invalid application id")
        req = s.requirements
        slots.append(SlotRecord(
            id=f"slot:{_slug(manifest.application.id)}/{s.name}", application_id=manifest.application.id,
            name=s.name, task=req.task, max_params=req.max_params, allowed_architectures=req.allowed_architectures,
            allowed_formats=req.allowed_formats, uses_revision_id=rid, uses_artifact_id=art,
        ))
    app = ApplicationRecord(id=manifest.application.id, name=manifest.application.name,
                            description=manifest.application.description, synthetic=manifest.application.synthetic,
                            manifest_sha256=manifest.sha256)
    return app, slots, notes
