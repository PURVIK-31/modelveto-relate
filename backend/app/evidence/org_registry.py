"""Organization foundation-root registries → `org_attestation` evidence (POLICY_SPEC §4.3, D-035). Pure; no graph code.

An organization registry is the organization's OWN record of which exact model revisions it has reviewed and accepted
as foundation-model roots. It is an organizational decision, not factual provenance evidence: it says "we accept
this root", never "this model was trained from scratch". ModelVeto never manufactures one.

This repository ships only an ILLUSTRATIVE registry (a fictional organization, `data/org-registries/`). It is:
- never part of the canonical real evidence snapshot or `data/modelveto.rl` (no committed store contains it);
- applied only inside a native rollback-only transaction while a policy that explicitly names the registry is being
  evaluated (`app.policy.overlay`), so the genuine `strict-permissive` / `publisher-documented-origin` results never
  see it;
- tagged in every evidence record (`[org-registry:<id>; ILLUSTRATIVE]`), so the tag reaches the claim basis, the
  engine's acceptance check, reason messages, API/CLI/MCP output and certificate evidence.

The engine accepts a registry-tagged attestation only under a policy whose `ancestry_completeness` rule names that
registry (`organization_registry`); untagged attestations are accepted only by policies that name no registry.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from app.contracts.ids import new_evidence_record
from app.contracts.models import EvidenceRecord

__all__ = ["FORMAT", "REGISTRY_DIR", "OrgRegistry", "OrgRegistryError", "attestation_records", "load_registry",
           "parse_registry", "registry_tag"]

FORMAT = "mv-org-registry/1"
REGISTRY_DIR = Path(__file__).resolve().parents[3] / "data" / "org-registries"
MAX_REGISTRY_BYTES = 64 * 1024
PARSER, PARSER_VERSION = "org-registry", "1"
ID_PATTERN = r"[a-z0-9][a-z0-9-]{0,62}"
_ID = re.compile(rf"^{ID_PATTERN}$")
_TAG = re.compile(rf"^\[org-registry:({ID_PATTERN})(; ILLUSTRATIVE)?\] ")
_SUBJECT = re.compile(r"^hf:([A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*)@([0-9a-f]{40})$")
_TOP = {"format", "registry_id", "illustrative", "organization", "notice", "authority", "effective_date", "entries"}
_ENTRY = {"subject", "decision", "approved_by_role", "rationale", "publisher_evidence_considered"}


class OrgRegistryError(ValueError):
    pass


@dataclass(frozen=True)
class OrgEntry:
    subject: str
    approved_by_role: str
    rationale: str
    publisher_evidence_considered: tuple[str, ...]


@dataclass(frozen=True)
class OrgRegistry:
    id: str
    organization: str
    illustrative: bool
    notice: str
    authority: str
    effective_date: str
    entries: tuple[OrgEntry, ...]
    sha256: str

    def summary(self) -> dict[str, object]:
        return {"id": self.id, "organization": self.organization, "illustrative": self.illustrative,
                "notice": self.notice, "authority": self.authority, "effective_date": self.effective_date,
                "sha256": self.sha256, "entries": [e.subject for e in self.entries]}


def _text(doc: dict, key: str, where: str, *, cap: int = 2000) -> str:
    v = doc.get(key)
    if not isinstance(v, str) or not v.strip() or len(v) > cap:
        raise OrgRegistryError(f"{where}.{key} must be a non-empty string of at most {cap} characters")
    return " ".join(v.split())


def parse_registry(data: bytes) -> OrgRegistry:
    """Strict, fail-closed parse of an organization registry file."""
    if len(data) > MAX_REGISTRY_BYTES:
        raise OrgRegistryError("registry file too large")
    try:
        doc = yaml.safe_load(data.decode("utf-8"))
    except (UnicodeDecodeError, yaml.YAMLError) as exc:
        raise OrgRegistryError(f"registry is not valid UTF-8 YAML: {exc}") from None
    if not isinstance(doc, dict) or doc.get("format") != FORMAT:
        raise OrgRegistryError(f"registry must be a mapping with format: {FORMAT}")
    if set(doc) - _TOP:
        raise OrgRegistryError(f"unknown registry keys: {sorted(set(doc) - _TOP)}")
    rid = doc.get("registry_id")
    if not isinstance(rid, str) or not _ID.match(rid):
        raise OrgRegistryError("registry_id must match [a-z0-9][a-z0-9-]{0,62}")
    illustrative = doc.get("illustrative")
    if not isinstance(illustrative, bool):
        raise OrgRegistryError("illustrative must be true or false (explicit)")
    eff = str(doc.get("effective_date") or "")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", eff):
        raise OrgRegistryError("effective_date must be YYYY-MM-DD")
    raw = doc.get("entries")
    if not isinstance(raw, list) or not raw or len(raw) > 200:
        raise OrgRegistryError("entries must be a non-empty list (at most 200)")
    entries, seen = [], set()
    for i, e in enumerate(raw):
        where = f"entries[{i}]"
        if not isinstance(e, dict) or set(e) - _ENTRY:
            raise OrgRegistryError(f"{where} must be a mapping with keys {sorted(_ENTRY)}")
        subject = e.get("subject")
        if not isinstance(subject, str) or not _SUBJECT.match(subject):
            raise OrgRegistryError(f"{where}.subject must be an exact revision hf:<repo>@<sha40>")
        if subject in seen:
            raise OrgRegistryError(f"{where}: duplicate subject {subject}")
        seen.add(subject)
        if e.get("decision") != "accepted_foundation_root":
            raise OrgRegistryError(f"{where}.decision must be accepted_foundation_root")
        refs = e.get("publisher_evidence_considered") or []
        if not isinstance(refs, list) or not all(isinstance(r, str) and len(r) <= 300 for r in refs):
            raise OrgRegistryError(f"{where}.publisher_evidence_considered must be a list of URLs")
        entries.append(OrgEntry(subject, _text(e, "approved_by_role", where, cap=200),
                                _text(e, "rationale", where, cap=600), tuple(refs)))
    return OrgRegistry(id=rid, organization=_text(doc, "organization", "registry", cap=200), illustrative=illustrative,
                       notice=_text(doc, "notice", "registry"), authority=_text(doc, "authority", "registry"),
                       effective_date=eff, entries=tuple(entries), sha256=hashlib.sha256(data).hexdigest())


def load_registry(registry_id: str, registry_dir: Path = REGISTRY_DIR) -> OrgRegistry:
    if not isinstance(registry_id, str) or not _ID.match(registry_id):
        raise OrgRegistryError(f"invalid organization registry id: {registry_id!r}")
    path = Path(registry_dir) / f"{registry_id}.yaml"
    if path.is_symlink() or not path.is_file():
        raise OrgRegistryError(f"organization registry not found: {registry_id}")
    with path.open("rb") as fh:
        data = fh.read(MAX_REGISTRY_BYTES + 1)
    reg = parse_registry(data)
    if reg.id != registry_id:
        raise OrgRegistryError(f"{path.name} declares registry_id {reg.id}, not {registry_id}")
    return reg


def registry_tag(basis: str | None) -> tuple[str | None, bool]:
    """(registry id, illustrative) from an org-attestation basis; (None, False) for an untagged attestation."""
    m = _TAG.match(basis or "")
    return (m.group(1), m.group(2) is not None) if m else (None, False)


def attestation_records(reg: OrgRegistry, subjects: set[str] | None = None, *,
                        synthetic: bool = False) -> list[EvidenceRecord]:
    """Canonical `org_attestation` evidence for the registry entries (optionally only those in `subjects`).

    Deterministic: `retrieved_at` is the registry's effective date and `content_sha256` the registry file hash, so the
    same registry bytes always yield the same evidence ids (certificates stay byte-reproducible). `synthetic` follows
    the corpus of the store the records are overlaid on (a store never mixes corpora); the ILLUSTRATIVE tag, not the
    corpus flag, is what discloses a fictional registry."""
    tag = f"[org-registry:{reg.id}{'; ILLUSTRATIVE' if reg.illustrative else ''}] "
    disclaimer = (" ILLUSTRATIVE: fictional organization and approval for demonstration; not a genuine independent "
                  "attestation and not evidence of training provenance." if reg.illustrative else "")
    out = []
    for e in reg.entries:
        if subjects is not None and e.subject not in subjects:
            continue
        sha = _SUBJECT.match(e.subject).group(2)
        raw = (f"{tag}{reg.organization} accepts {e.subject} as a foundation-model root (organizational decision). "
               f"Approved by: {e.approved_by_role}.{disclaimer} Rationale: {e.rationale}")
        out.append(new_evidence_record(
            source_kind="org_attestation", url=f"org-registry://{reg.id}/{reg.sha256[:16]}#{e.subject}",
            revision_sha=sha, subject_id=e.subject, field="foundation_root", raw_value=raw[:4096],
            raw_truncated=len(raw) > 4096, normalized_value="attested_root", content_sha256=reg.sha256,
            retrieved_at=f"{reg.effective_date}T00:00:00Z", parser=PARSER, parser_version=PARSER_VERSION,
            status="ok", bytes_read=None, synthetic=synthetic))
    return sorted(out, key=lambda r: r.id)
