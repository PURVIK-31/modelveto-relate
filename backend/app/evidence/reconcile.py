"""Evidence reconciliation (MV-007): immutable evidence records → claims, parent resolutions and gaps.

Pure and deterministic. The same `derive` runs when building a store from ingestion output and when a certificate
is replayed into a native Relate store, so claims are always re-derivable from captured evidence.

Rules (GRAPH_SCHEMA §1, POLICY_SPEC §4):
- Every declaration becomes a separate claim backed by its own evidence; disagreeing claims are all kept.
- Claims are source declarations, never verified facts. License-file text is evidence only (no legal parsing).
- Hub `base_model` values name repositories, never commits: parents resolve to the revision observed by the crawl
  (`parent_basis = declared_repo_only`).
- Foundation-origin evidence (org attestation, publisher documentation) → FoundationClaims with the asserted class
  and the binding to the exact revision (`app.evidence.foundation`); acceptance is a policy decision (engine).
- Absence is explicit: no declared parent → `missing_parent_declaration`; unreadable README/Hub card data →
  `unavailable_source` / `unparseable_source`; unresolvable parent → `unresolved_parent`; no license → `missing_license`.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field

from app.contracts.ids import ancestry_claim_id, gap_id, license_claim_id, new_evidence_record
from app.contracts.models import (
    AncestryClaim,
    ClaimSource,
    EvidenceGap,
    EvidenceRecord,
    EvidenceStatus,
    FoundationClaim,
    LicenseClaim,
)
from app.evidence.fields import (
    base_model_source,
    is_ancestry_source,
    license_source,
    parse_base_models,
    parse_relation,
)
from app.evidence.foundation import foundation_claims
from app.policy.licenses import normalize_license

__all__ = ["Derived", "ReconcileContext", "Resolution", "canonicalize", "derive", "revision_metadata"]

NORMALIZATION_TABLE = "default-v1"


def canonicalize(record: dict | EvidenceRecord) -> EvidenceRecord:
    """Rebuild an ingestion record with its canonical content-addressed id (MEMORY M-013)."""
    data = record.model_dump(mode="json") if isinstance(record, EvidenceRecord) else dict(record)
    data.pop("id", None)
    return new_evidence_record(**data)


@dataclass
class ReconcileContext:
    """What reconciliation needs to know beyond the evidence itself."""

    revisions: dict[str, str]                      # revision id -> repo id
    artifacts: dict[str, str] = field(default_factory=dict)   # artifact id -> revision id
    resolved: dict[str, str] = field(default_factory=dict)    # casefold repo -> revision id observed by the crawl
    canonical_repo: dict[str, str] = field(default_factory=dict)  # casefold repo -> repo id as returned by the Hub
    repo_status: dict[str, str] = field(default_factory=dict)     # casefold repo -> crawl status when unresolved


@dataclass(frozen=True)
class Resolution:
    """Ancestry claim resolved to the parent revision observed by the crawl (graph: ParentResolution)."""

    claim_id: str
    parent_revision_id: str


@dataclass
class Derived:
    license_claims: list[LicenseClaim] = field(default_factory=list)
    ancestry_claims: list[AncestryClaim] = field(default_factory=list)
    foundation_claims: list[FoundationClaim] = field(default_factory=list)
    resolutions: list[Resolution] = field(default_factory=list)
    gaps: list[EvidenceGap] = field(default_factory=list)


def _gap(subject: str, kind: str, detail: str, key: str) -> EvidenceGap:
    return EvidenceGap(id=gap_id(subject, kind, key), subject_id=subject, kind=kind, detail=detail[:500])


def derive(records: Iterable[EvidenceRecord], ctx: ReconcileContext) -> Derived:
    by_subject: dict[str, list[EvidenceRecord]] = defaultdict(list)
    for r in records:
        by_subject[r.subject_id].append(r)
    for recs in by_subject.values():
        recs.sort(key=lambda r: r.id)
    arts_of: dict[str, list[str]] = defaultdict(list)
    for a, rev in sorted(ctx.artifacts.items()):
        arts_of[rev].append(a)

    out = Derived()
    lcs: dict[str, LicenseClaim] = {}
    acs: dict[str, AncestryClaim] = {}
    gaps: dict[str, EvidenceGap] = {}
    res: dict[str, Resolution] = {}
    fcs: dict[str, FoundationClaim] = {}
    for rev in sorted(ctx.revisions):
        own = by_subject.get(rev, [])
        for fc in foundation_claims(rev, own):
            fcs[fc.id] = fc
        art_recs = [r for a in arts_of[rev] for r in by_subject.get(a, [])]
        ok = [r for r in own + art_recs if r.status is EvidenceStatus.OK and r.raw_value is not None]

        rel_recs = [r for r in ok if parse_relation(r)]
        relations = sorted({parse_relation(r) for r in rel_recs})
        relation = relations[0] if len(relations) == 1 else "unknown"
        rel_ev = [r.id for r in rel_recs]

        rev_license = 0
        for r in ok:
            src = license_source(r)
            if src is None:
                continue
            norm = normalize_license(r.raw_value, NORMALIZATION_TABLE)
            c = LicenseClaim(
                id=license_claim_id(r.subject_id, src.value, r.raw_value, [r.id]), subject_id=r.subject_id,
                asserted_by=src, value_raw=r.raw_value, value_normalized=norm.key,
                recognized=norm.status == "recognized",
                status="unsupported_expression" if norm.status == "unsupported_expression" else "ok",
                evidence_ids=[r.id],
            )
            lcs[c.id] = c
            rev_license += r.subject_id == rev

        rev_parents = 0
        for r in ok:
            bs = base_model_source(r)
            if bs is None:
                continue
            src, ordinal = bs
            if src is ClaimSource.ADAPTER_CONFIG:
                rel, ev = "adapter", [r.id]
            elif src is ClaimSource.GGUF_HEADER:
                rel, ev = "unknown", [r.id]  # header names an upstream base; relation and depth are not stated
            else:
                rel, ev = relation, sorted({r.id, *rel_ev})
            for parent in parse_base_models(r.raw_value):
                key = parent.casefold()
                canon = ctx.canonical_repo.get(key, parent)
                c = AncestryClaim(
                    id=ancestry_claim_id(rev, canon, rel, ev), child_id=rev, parent_repo_id=canon, relation=rel,
                    asserted_by=src, parent_basis="declared_repo_only", ordinal=ordinal, evidence_ids=ev,
                )
                acs[c.id] = c
                rev_parents += 1
                if key in ctx.resolved:
                    res[c.id] = Resolution(claim_id=c.id, parent_revision_id=ctx.resolved[key])
                else:
                    status = ctx.repo_status.get(key, "not_fetched")
                    g = _gap(rev, "unresolved_parent", f"declared parent {canon} was not resolved (crawl status: "
                             f"{status})", canon.casefold())
                    gaps[g.id] = g

        unreadable = {}
        for r in own:
            if is_ancestry_source(r) and r.status in (EvidenceStatus.UNAVAILABLE, EvidenceStatus.UNPARSEABLE) \
                    and r.field in ("license", "base_model", "cardData.license", "cardData.base_model"):
                kind = "unavailable_source" if r.status is EvidenceStatus.UNAVAILABLE else "unparseable_source"
                unreadable[(kind, r.source_kind.value)] = r.url
        for (kind, sk), url in sorted(unreadable.items()):
            g = _gap(rev, kind, f"{sk} source could not be read: {url}", sk)
            gaps[g.id] = g
        if not rev_parents and not unreadable:
            g = _gap(rev, "missing_parent_declaration", "no structured base_model declaration in the captured "
                     "README front matter, Hub card data or adapter config", "base_model")
            gaps[g.id] = g
        if not rev_license:
            g = _gap(rev, "missing_license", "no license declaration in the captured README front matter or Hub "
                     "card data", "license")
            gaps[g.id] = g

    for a in sorted(ctx.artifacts):
        for r in by_subject.get(a, []):
            if r.field == "header.status" and r.status in (EvidenceStatus.UNAVAILABLE, EvidenceStatus.UNPARSEABLE):
                kind = "unavailable_source" if r.status is EvidenceStatus.UNAVAILABLE else "unparseable_source"
                g = _gap(a, kind, f"GGUF header could not be read ({r.raw_value})", "gguf_header")
                gaps[g.id] = g

    out.license_claims = sorted(lcs.values(), key=lambda c: c.id)
    out.ancestry_claims = sorted(acs.values(), key=lambda c: c.id)
    out.foundation_claims = sorted(fcs.values(), key=lambda c: c.id)
    out.resolutions = sorted(res.values(), key=lambda x: x.claim_id)
    out.gaps = sorted(gaps.values(), key=lambda g: g.id)
    return out


def revision_metadata(records: Iterable[EvidenceRecord]) -> tuple[dict, list[str]]:
    """Slot-relevant revision properties from Hub API evidence. Returns (props, conflict notes)."""
    vals: dict[str, set[str]] = defaultdict(set)
    for r in records:
        if r.source_kind.value == "hub_api" and r.status is EvidenceStatus.OK and r.raw_value is not None:
            vals[r.field].add(r.raw_value)
    notes: list[str] = []
    props: dict = {}
    tags = vals.get("pipeline_tag", set())
    if len(tags) == 1:
        props["pipeline_tag"] = next(iter(tags))
    arch = vals.get("gguf.architecture", set()) | vals.get("config.model_type", set())
    if len(arch) == 1:
        props["architecture"] = next(iter(arch))
    counts = {int(v) for f in ("gguf.total", "safetensors.total") for v in vals.get(f, set()) if v.isdigit()}
    if len(counts) == 1:
        props["param_count"] = counts.pop()
        props["param_count_source"] = "hub_api:" + ",".join(
            f for f in ("gguf.total", "safetensors.total") if vals.get(f))
    elif len(counts) > 1:
        notes.append(f"conflicting parameter counts {sorted(counts)}")
    return props, notes
