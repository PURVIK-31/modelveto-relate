"""Typed graph writer (MV-003). All statements are engine-authored and parameterized.

Rules enforced here (GRAPH_SCHEMA §5): evidence is append-only and content-addressed (I2); every claim has
supporting evidence (I6); DERIVED_FROM only from a backing ancestry claim whose child/parent match (I3);
disagreeing license claims are linked by CONFLICTS_WITH (I7); exactly one USES per slot (I4); synthetic and real
data never share a store (I10).
"""

from __future__ import annotations

from typing import Any

from app.contracts.canonical import evidence_id
from app.contracts.ids import ancestry_claim_id, foundation_claim_id, gap_id, license_claim_id
from app.contracts.models import (
    AncestryClaim,
    EvidenceGap,
    EvidenceRecord,
    FoundationClaim,
    LicenseClaim,
)
from app.graph.records import (
    ApplicationRecord,
    ArtifactRecord,
    GraphDataset,
    ParentResolution,
    RepositoryRecord,
    RevisionRecord,
    SlotRecord,
    repository_id,
)
from app.graph.schema import NODE_LABELS, label_for_id
from app.graph.store import GraphStore

__all__ = ["GraphWriter", "WriteError"]


class WriteError(ValueError):
    pass


def _props(model: Any, *, exclude: set[str] | None = None) -> dict[str, Any]:
    data = model.model_dump(mode="json", exclude=exclude or set())
    return {k: v for k, v in data.items() if v is not None}


def _labelled(label: str) -> str:
    if label not in NODE_LABELS:  # labels come only from engine constants
        raise WriteError(f"unknown label {label}")
    return label


class GraphWriter:
    def __init__(self, store: GraphStore) -> None:
        self.store = store

    # ------------------------------------------------------------------ dataset
    def load_dataset(self, ds: GraphDataset) -> dict[str, int]:
        """Atomically write a dataset. Order matters: subjects → evidence → claims → resolutions → apps."""
        self.store.ensure_schema(ds.corpus)
        self._check_corpus_flags(ds)
        with self.store.write_transaction():
            self.upsert_repositories(ds.repositories)
            self.upsert_revisions(ds.revisions)
            self.upsert_artifacts(ds.artifacts)
            self.add_evidence(ds.evidence)
            self.add_license_claims(ds.license_claims)
            self.add_ancestry_claims(ds.ancestry_claims)
            self.add_foundation_claims(ds.foundation_claims)
            self.resolve_parents(ds.parent_resolutions)
            self.add_gaps(ds.gaps)
            for app in ds.applications:
                self.upsert_application(app, [s for s in ds.slots if s.application_id == app.id])
        return {
            "repositories": len(ds.repositories), "revisions": len(ds.revisions), "artifacts": len(ds.artifacts),
            "evidence": len(ds.evidence), "license_claims": len(ds.license_claims),
            "ancestry_claims": len(ds.ancestry_claims), "foundation_claims": len(ds.foundation_claims),
            "derived_from": len(ds.parent_resolutions), "gaps": len(ds.gaps),
            "applications": len(ds.applications), "slots": len(ds.slots),
        }

    @staticmethod
    def _check_corpus_flags(ds: GraphDataset) -> None:
        want = ds.corpus == "synthetic"
        flagged = [*ds.repositories, *ds.revisions, *ds.artifacts, *ds.evidence]
        bad = [getattr(r, "id", "?") for r in flagged if r.synthetic != want]
        bad += [a.id for a in ds.applications if want and not a.synthetic]
        if bad:
            raise WriteError(f"synthetic flag does not match corpus {ds.corpus!r} for: {sorted(bad)[:5]}")

    # ------------------------------------------------------------------ subjects
    def upsert_repositories(self, repos: list[RepositoryRecord]) -> None:
        if repos:
            self.store.run(
                "UNWIND $rows AS row MERGE (r:ModelRepository {id: row.id}) SET r += row",
                {"rows": [_props(r) for r in repos]},
            )

    def upsert_revisions(self, revs: list[RevisionRecord]) -> None:
        if not revs:
            return
        self._require_existing("ModelRepository", {repository_id(r.repo_id) for r in revs})
        self.store.run(
            "UNWIND $rows AS row "
            "MERGE (v:ModelRevision {id: row.p.id}) SET v += row.p "
            "WITH v, row MATCH (r:ModelRepository {id: row.repo}) MERGE (r)-[:HAS_REVISION]->(v)",
            {"rows": [{"p": _props(r), "repo": repository_id(r.repo_id)} for r in revs]},
        )

    def upsert_artifacts(self, arts: list[ArtifactRecord]) -> None:
        if not arts:
            return
        self._require_existing("ModelRevision", {a.revision_id for a in arts})
        self.store.run(
            "UNWIND $rows AS row "
            "MERGE (a:Artifact {id: row.id}) SET a += row "
            "WITH a, row MATCH (v:ModelRevision {id: row.revision_id}) MERGE (v)-[:HAS_ARTIFACT]->(a)",
            {"rows": [_props(a) for a in arts]},
        )

    # ------------------------------------------------------------------ evidence (append-only)
    def add_evidence(self, records: list[EvidenceRecord]) -> None:
        if not records:
            return
        for rec in records:
            body = rec.model_dump(mode="json")
            if evidence_id(body) != rec.id:
                raise WriteError(f"evidence id does not match its canonical content: {rec.id}")
        existing = {
            r["id"] for r in self.store.run(
                "MATCH (e:SourceEvidence) WHERE e.id IN $ids RETURN e.id AS id", {"ids": [r.id for r in records]}
            )
        }
        new = [r for r in records if r.id not in existing]  # same id == same content (content-addressed)
        by_label: dict[str, list[dict[str, Any]]] = {}
        for rec in new:
            by_label.setdefault(label_for_id(rec.subject_id), []).append(_props(rec))
        for label, rows in sorted(by_label.items()):
            self._require_existing(label, {r["subject_id"] for r in rows})
            self.store.run(
                f"UNWIND $rows AS row MATCH (s:{_labelled(label)} {{id: row.subject_id}}) "
                "CREATE (e:SourceEvidence) SET e = row CREATE (s)-[:HAS_EVIDENCE]->(e)",
                {"rows": rows},
            )

    # ------------------------------------------------------------------ claims
    def _claim_rows(self, claims: list[Any], label: str, subject_field: str) -> None:
        all_ev = {e for c in claims for e in c.evidence_ids}
        self._require_existing("SourceEvidence", all_ev)
        by_label: dict[str, list[dict[str, Any]]] = {}
        for c in claims:
            row = _props(c, exclude={"evidence_ids"})
            row["_subject"] = getattr(c, subject_field)
            row["_evidence"] = sorted(c.evidence_ids)
            by_label.setdefault(label_for_id(row["_subject"]), []).append(row)
        for slabel, rows in sorted(by_label.items()):
            self._require_existing(slabel, {r["_subject"] for r in rows})
            props = [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]
            self.store.run(
                f"UNWIND $rows AS row MATCH (s:{_labelled(slabel)} {{id: row.s}}) "
                f"MERGE (c:{_labelled(label)} {{id: row.p.id}}) SET c += row.p MERGE (s)-[:HAS_CLAIM]->(c) "
                "WITH c, row UNWIND row.ev AS evid MATCH (e:SourceEvidence {id: evid}) MERGE (c)-[:SUPPORTED_BY]->(e)",
                {"rows": [{"s": r["_subject"], "p": p, "ev": r["_evidence"]} for r, p in zip(rows, props, strict=True)]},
            )

    def add_license_claims(self, claims: list[LicenseClaim]) -> None:
        if not claims:
            return
        for c in claims:
            if c.id != license_claim_id(c.subject_id, c.asserted_by.value, c.value_raw, c.evidence_ids):
                raise WriteError(f"license claim id mismatch: {c.id}")
        self._claim_rows(claims, "LicenseClaim", "subject_id")
        self._link_conflicts(sorted({c.subject_id for c in claims}))

    def _link_conflicts(self, subjects: list[str]) -> None:
        rows = self.store.run(
            "MATCH (s)-[:HAS_CLAIM]->(c:LicenseClaim) WHERE s.id IN $ids AND c.status = 'ok' "
            "RETURN s.id AS s, c.id AS id, c.value_normalized AS v ORDER BY s, id",
            {"ids": subjects},
        )
        by_subject: dict[str, list[tuple[str, str | None]]] = {}
        for r in rows:
            by_subject.setdefault(r["s"], []).append((r["id"], r["v"]))
        pairs = []
        for claims in by_subject.values():
            for i, (a, va) in enumerate(claims):
                for b, vb in claims[i + 1:]:
                    if va != vb:
                        pairs.append({"a": a, "b": b, "reason": f"value_normalized {va!r} != {vb!r}"})
        if pairs:
            self.store.run(
                "UNWIND $pairs AS p MATCH (a:LicenseClaim {id: p.a}), (b:LicenseClaim {id: p.b}) "
                "MERGE (a)-[r:CONFLICTS_WITH]->(b) SET r.reason = p.reason",
                {"pairs": pairs},
            )

    def add_ancestry_claims(self, claims: list[AncestryClaim]) -> None:
        if not claims:
            return
        for c in claims:
            if c.id != ancestry_claim_id(c.child_id, c.parent_repo_id, c.relation.value, c.evidence_ids):
                raise WriteError(f"ancestry claim id mismatch: {c.id}")
            if label_for_id(c.child_id) != "ModelRevision":
                raise WriteError(f"ancestry claim child must be a ModelRevision: {c.child_id}")
        # Declared parent repositories that were never fetched become explicit stubs (never silently dropped).
        self.store.run(
            "UNWIND $rows AS row MERGE (r:ModelRepository {id: row.id}) "
            "ON CREATE SET r.repo_id = row.repo_id, r.host = 'huggingface', r.fetch_status = 'not_fetched'",
            {"rows": [{"id": repository_id(c.parent_repo_id), "repo_id": c.parent_repo_id} for c in claims]},
        )
        self._claim_rows(claims, "AncestryClaim", "child_id")
        self.store.run(
            "UNWIND $rows AS row MATCH (c:AncestryClaim {id: row.c}), (r:ModelRepository {id: row.r}) "
            "MERGE (c)-[:DECLARES_PARENT]->(r)",
            {"rows": [{"c": c.id, "r": repository_id(c.parent_repo_id)} for c in claims]},
        )

    def add_foundation_claims(self, claims: list[FoundationClaim]) -> None:
        if not claims:
            return
        for c in claims:
            if c.id != foundation_claim_id(c.subject_id, c.asserted_by.value, c.assertion.value, c.binding.value,
                                           c.basis, c.evidence_ids):
                raise WriteError(f"foundation claim id mismatch: {c.id}")
            if label_for_id(c.subject_id) != "ModelRevision":
                raise WriteError(f"foundation claim subject must be a ModelRevision: {c.subject_id}")
        self._claim_rows(claims, "FoundationClaim", "subject_id")

    def resolve_parents(self, resolutions: list[ParentResolution]) -> None:
        if not resolutions:
            return
        ids = sorted({r.claim_id for r in resolutions})
        claims = {
            r["id"]: r for r in self.store.run(
                "MATCH (v:ModelRevision)-[:HAS_CLAIM]->(c:AncestryClaim) WHERE c.id IN $ids "
                "RETURN c.id AS id, v.id AS child, c.parent_repo_id AS parent_repo, c.relation AS relation, "
                "c.parent_basis AS basis",
                {"ids": ids},
            )
        }
        parents = {
            r["id"]: r["repo_id"] for r in self.store.run(
                "MATCH (v:ModelRevision) WHERE v.id IN $ids RETURN v.id AS id, v.repo_id AS repo_id",
                {"ids": sorted({r.parent_revision_id for r in resolutions})},
            )
        }
        rows = []
        for res in resolutions:
            claim = claims.get(res.claim_id)
            if claim is None:
                raise WriteError(f"parent resolution references unknown ancestry claim {res.claim_id}")
            if res.parent_revision_id not in parents:
                raise WriteError(f"parent resolution references unknown revision {res.parent_revision_id}")
            if parents[res.parent_revision_id] != claim["parent_repo"]:
                raise WriteError(f"claim {res.claim_id} declares {claim['parent_repo']} but resolution points "
                                 f"to a revision of {parents[res.parent_revision_id]}")
            rows.append({"child": claim["child"], "parent": res.parent_revision_id, "claim": res.claim_id,
                         "relation": claim["relation"], "basis": claim["basis"]})
        for row in sorted(rows, key=lambda r: (r["child"], r["parent"], r["claim"])):
            self.store.run(
                "MATCH (c:ModelRevision {id: $child}), (p:ModelRevision {id: $parent}) "
                "MERGE (c)-[d:DERIVED_FROM]->(p) "
                "ON CREATE SET d.claim_ids = [$claim], d.relation = $relation, d.parent_basis = $basis "
                "ON MATCH SET d.claim_ids = CASE WHEN $claim IN d.claim_ids THEN d.claim_ids "
                "ELSE d.claim_ids + $claim END",
                row,
            )

    def add_gaps(self, gaps: list[EvidenceGap]) -> None:
        if not gaps:
            return
        by_label: dict[str, list[dict[str, Any]]] = {}
        for g in gaps:
            by_label.setdefault(label_for_id(g.subject_id), []).append(_props(g))
        for label, rows in sorted(by_label.items()):
            self._require_existing(label, {r["subject_id"] for r in rows})
            self.store.run(
                f"UNWIND $rows AS row MATCH (s:{_labelled(label)} {{id: row.subject_id}}) "
                "MERGE (g:EvidenceGap {id: row.id}) SET g += row MERGE (s)-[:HAS_GAP]->(g)",
                {"rows": rows},
            )

    def record_cycle_gaps(self, max_depth: int = 12) -> list[str]:
        """Detect DERIVED_FROM cycles (Q_CYCLES_V1) and record `cycle_detected` gaps (invariant I9)."""
        from app.graph.queries import find_cycle_members

        members = find_cycle_members(self.store, max_depth)
        self.add_gaps([
            EvidenceGap(id=gap_id(m, "cycle_detected", "derived_from"), subject_id=m, kind="cycle_detected",
                        detail="revision participates in a DERIVED_FROM cycle")
            for m in members
        ])
        return members

    # ------------------------------------------------------------------ applications
    def upsert_application(self, app: ApplicationRecord, slots: list[SlotRecord]) -> None:
        if not slots:
            raise WriteError(f"application {app.id} must have at least one slot")
        self._require_existing("ModelRevision", {s.uses_revision_id for s in slots})
        arts = {s.uses_artifact_id for s in slots if s.uses_artifact_id}
        self._require_existing("Artifact", arts)
        self.store.run("MERGE (a:Application {id: $id}) SET a += $p", {"id": app.id, "p": _props(app)})
        for s in slots:
            if s.application_id != app.id:
                raise WriteError(f"slot {s.id} does not belong to {app.id}")
            props = _props(s, exclude={"uses_revision_id", "uses_artifact_id"})
            self.store.run(
                "MATCH (a:Application {id: $app}) MERGE (s:DependencySlot {id: $id}) SET s += $p "
                "MERGE (a)-[:HAS_SLOT]->(s)",
                {"app": app.id, "id": s.id, "p": props},
            )
            self.set_slot_model(s.id, s.uses_revision_id, s.uses_artifact_id)

    def set_slot_model(self, slot_id: str, revision_id: str, artifact_id: str | None) -> None:
        """Replace the slot's single USES edge (I4). Used by manifest load and by rolled-back simulations."""
        if artifact_id is not None:
            ok = self.store.single(
                "MATCH (v:ModelRevision {id: $rev})-[:HAS_ARTIFACT]->(a:Artifact {id: $art}) RETURN a.id AS id",
                {"rev": revision_id, "art": artifact_id},
            )
            if ok is None:
                raise WriteError(f"artifact {artifact_id} does not belong to {revision_id}")
        self.store.run("MATCH (:DependencySlot {id: $slot})-[u:USES]->() DELETE u", {"slot": slot_id})
        params = {"slot": slot_id, "rev": revision_id, "art": artifact_id}
        created = self.store.single(
            "MATCH (s:DependencySlot {id: $slot}), (v:ModelRevision {id: $rev}) "
            "CREATE (s)-[u:USES]->(v) SET u.artifact_id = $art RETURN count(u) AS n",
            params,
        )
        if not created or created["n"] != 1:
            raise WriteError(f"could not attach slot {slot_id} to {revision_id}")

    # ------------------------------------------------------------------ helpers
    def _require_existing(self, label: str, ids: set[str]) -> None:
        if not ids:
            return
        found = {
            r["id"] for r in self.store.run(
                f"MATCH (n:{_labelled(label)}) WHERE n.id IN $ids RETURN n.id AS id", {"ids": sorted(ids)}
            )
        }
        missing = sorted(ids - found)
        if missing:
            raise WriteError(f"missing {label} node(s): {missing[:5]}")
