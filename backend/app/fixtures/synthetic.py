"""SYNTHETIC fixture dataset for the core-engine vertical slice.

EVERYTHING HERE IS SYNTHETIC. Repositories live under the fictional `synthetic-org/` namespace, URLs use the
`synthetic://` scheme, every record carries `synthetic: true`, and the store corpus is `synthetic`. No finding
derived from this dataset says anything about any real model. Real evidence comes from Codex ingestion (MV-004…006).

Scenario (expected outcomes under data/policies/strict-permissive.yaml, written before running the engine):
  helpful-chat-0.9b-GGUF  quantized ← helpful-chat-0.9b (labelled apache-2.0) ← restricted-base-0.9b (llama3)
                          → BLOCK LICENSE_NOT_ALLOWED via 2-hop path
  open-chat-0.5b-GGUF     quantized ← open-chat-0.5b@v1 ← open-base-0.5b (attested apache-2.0)  → PASS
  open-chat-0.5b@v2       relicensed cc-by-nc-4.0 (same repo, other revision)                  → BLOCK
  merge-chat-0.8b         merge of open-chat-0.5b@v1 + helpful-chat-0.9b                       → BLOCK
  merge-ghost-0.7b        merge of open-chat-0.5b@v1 + ghost-model (not found)                 → UNKNOWN UNRESOLVED_PARENT
  tuned-on-gated-0.6b     finetune of gated-base (gated)                                       → UNKNOWN INACCESSIBLE_PARENT
  conflicted-chat-0.5b-GGUF card apache-2.0 vs GGUF header llama3                              → UNKNOWN CONTRADICTORY
  mystery-base-0.4b       no parent, no attestation                                            → UNKNOWN UNDECLARED_ROOT
  base-permissive-7b      attested apache-2.0 but 7B params (slot max 1B)                      → BLOCK in chat slot
  open-embed-0.1b         attested apache-2.0 embedding model                                  → PASS
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

from app.contracts.canonical import sha256_hex
from app.contracts.ids import new_evidence_record
from app.evidence.reconcile import ReconcileContext, derive
from app.graph.records import (
    ApplicationRecord,
    ArtifactRecord,
    GraphDataset,
    ParentResolution,
    RepositoryRecord,
    RevisionRecord,
    SlotRecord,
    artifact_id,
    repository_id,
    revision_id,
)

__all__ = ["ORG", "build_synthetic_dataset", "rev_id", "sha_for"]

ORG = "synthetic-org"
RETRIEVED_AT = "2026-12-06T00:00:00Z"
PARSER = "synthetic-fixture"


def sha_for(repo: str, label: str = "v1") -> str:
    return hashlib.sha1(f"{repo}@{label}".encode()).hexdigest()


def rev_id(name: str, label: str = "v1") -> str:
    repo = f"{ORG}/{name}"
    return revision_id(repo, sha_for(repo, label))


@dataclass
class _Builder:
    ds: dict = field(default_factory=lambda: {k: [] for k in (
        "repositories", "revisions", "artifacts", "evidence", "license_claims", "ancestry_claims",
        "foundation_claims", "parent_resolutions", "gaps", "applications", "slots")})
    _repos: set = field(default_factory=set)
    resolved: dict = field(default_factory=dict)  # casefold repo -> revision the fixture "observed"

    def evidence(self, subject: str, repo: str, sha: str, kind: str, path: str, fld: str, raw: str) -> str:
        url = (f"synthetic://org-registry/foundation-roots.yaml#{repo}@{sha}" if kind == "org_attestation"
               else f"synthetic://huggingface.co/{repo}/resolve/{sha}/{path}")
        body = {
            "source_kind": kind, "url": url, "revision_sha": sha, "subject_id": subject, "field": fld,
            "raw_value": raw, "raw_truncated": False, "content_sha256": sha256_hex(raw),
            "retrieved_at": RETRIEVED_AT, "parser": PARSER, "parser_version": "1", "status": "ok",
            "synthetic": True,
        }
        rec = new_evidence_record(**body)
        if all(e.id != rec.id for e in self.ds["evidence"]):
            self.ds["evidence"].append(rec)
        return rec.id

    def repo(self, name: str, status: str = "ok", last: str | None = None) -> str:
        repo = f"{ORG}/{name}"
        if repo not in self._repos:
            self._repos.add(repo)
            self.ds["repositories"].append(RepositoryRecord(
                id=repository_id(repo), repo_id=repo, fetch_status=status, gated=status == "gated",
                last_seen_sha=last, synthetic=True))
        return repo

    def model(self, name: str, *, label: str = "v1", license: str | None, task: str = "text-generation",
              arch: str = "synthetic-llama", params: int | None = None, attested: bool = False,
              gguf_license: str | None = None, fmt: str = "gguf") -> str:
        repo = self.repo(name, last=sha_for(f"{ORG}/{name}", label))
        sha = sha_for(repo, label)
        rid = revision_id(repo, sha)
        self.ds["revisions"].append(RevisionRecord(
            id=rid, repo_id=repo, revision_sha=sha, retrieved_at=RETRIEVED_AT, pipeline_tag=task, architecture=arch,
            param_count=params, param_count_source=PARSER if params else None, synthetic=True))
        if license is not None:
            self.evidence(rid, repo, sha, "model_card", "README.md", "cardData.license", license)
        if attested:
            basis = "synthetic organization registry entry: foundation model trained from scratch"
            self.evidence(rid, repo, sha, "org_attestation", "", "foundation_root", basis)  # claim via derive
        path = f"{name}-q4_k_m.gguf" if fmt == "gguf" else "model.safetensors"
        aid = artifact_id(repo, sha, path)
        self.ds["artifacts"].append(ArtifactRecord(
            id=aid, revision_id=rid, path=path, format=fmt, size_bytes=1_000_000,
            header_status="ok" if fmt == "gguf" else "not_inspected", synthetic=True))
        if gguf_license is not None:
            self.evidence(aid, repo, sha, "gguf_header", path, "general.license", gguf_license)
        return rid

    def parents(self, child: str, relation: str, *parents: tuple[str, str | None]) -> None:
        """parents: (repo name, revision id or None when unresolved)."""
        repo, sha = self._repo_sha(child)
        names = [f"{ORG}/{p}" for p, _ in parents]
        raw = names[0] if len(names) == 1 else "[" + ", ".join(names) + "]"
        self.evidence(child, repo, sha, "model_card", "README.md", "cardData.base_model", raw)
        self.evidence(child, repo, sha, "model_card", "README.md", "base_model_relation", relation)
        for (_, prid), prepo in zip(parents, names, strict=True):
            if prid:
                self.resolved[prepo.casefold()] = prid

    def reconcile(self) -> None:
        """Claims, resolutions and gaps come from the evidence via MV-007, exactly as for real data."""
        ctx = ReconcileContext(
            revisions={r.id: r.repo_id for r in self.ds["revisions"]},
            artifacts={a.id: a.revision_id for a in self.ds["artifacts"]},
            resolved=self.resolved,
            canonical_repo={r.repo_id.casefold(): r.repo_id for r in self.ds["repositories"]},
            repo_status={r.repo_id.casefold(): r.fetch_status for r in self.ds["repositories"]
                         if r.fetch_status != "ok"},
        )
        d = derive(self.ds["evidence"], ctx)
        self.ds["license_claims"] = d.license_claims
        self.ds["ancestry_claims"] = d.ancestry_claims
        self.ds["foundation_claims"] = d.foundation_claims
        self.ds["parent_resolutions"] = [ParentResolution(claim_id=r.claim_id, parent_revision_id=r.parent_revision_id)
                                         for r in d.resolutions]
        self.ds["gaps"] = d.gaps

    def _repo_sha(self, rid: str) -> tuple[str, str]:
        repo, sha = rid.removeprefix("hf:").split("@")
        return repo, sha


def build_synthetic_dataset() -> GraphDataset:
    b = _Builder()
    # foundations
    restricted = b.model("restricted-base-0.9b", license="llama3", params=900_000_000, attested=True)
    open_base = b.model("open-base-0.5b", license="apache-2.0", params=500_000_000, attested=True)
    b.model("base-permissive-7b", license="apache-2.0", params=7_000_000_000, attested=True)
    embed = b.model("open-embed-0.1b", license="apache-2.0", params=100_000_000, attested=True,
                    task="feature-extraction", arch="synthetic-bert", fmt="safetensors")
    mystery = b.model("mystery-base-0.4b", license="mit", params=400_000_000)  # no base_model declared
    # laundering chain (2 hops)
    helpful = b.model("helpful-chat-0.9b", license="apache-2.0", params=900_000_000, fmt="safetensors")
    b.parents(helpful, "finetune", ("restricted-base-0.9b", restricted))
    helpful_gguf = b.model("helpful-chat-0.9b-GGUF", license="apache-2.0", params=900_000_000)
    b.parents(helpful_gguf, "quantized", ("helpful-chat-0.9b", helpful))
    # clean chain + relicensed revision of the same repo
    open_chat = b.model("open-chat-0.5b", license="apache-2.0", params=500_000_000, fmt="safetensors")
    b.parents(open_chat, "finetune", ("open-base-0.5b", open_base))
    open_chat_v2 = b.model("open-chat-0.5b", label="v2", license="cc-by-nc-4.0", params=500_000_000,
                           fmt="safetensors")
    b.parents(open_chat_v2, "finetune", ("open-base-0.5b", open_base))
    open_gguf = b.model("open-chat-0.5b-GGUF", license="apache-2.0", params=500_000_000)
    b.parents(open_gguf, "quantized", ("open-chat-0.5b", open_chat))
    # multi-parent / unresolved / gated / contradictory candidates
    merge = b.model("merge-chat-0.8b", license="apache-2.0", params=800_000_000)
    b.parents(merge, "merge", ("open-chat-0.5b", open_chat), ("helpful-chat-0.9b", helpful))
    b.repo("ghost-model", status="not_found")
    ghost = b.model("merge-ghost-0.7b", license="apache-2.0", params=700_000_000)
    b.parents(ghost, "merge", ("open-chat-0.5b", open_chat), ("ghost-model", None))
    b.repo("gated-base", status="gated")
    gated = b.model("tuned-on-gated-0.6b", license="apache-2.0", params=600_000_000)
    b.parents(gated, "finetune", ("gated-base", None))
    conflicted = b.model("conflicted-chat-0.5b-GGUF", license="apache-2.0", params=500_000_000,
                         gguf_license="llama3")
    b.parents(conflicted, "quantized", ("open-chat-0.5b", open_chat))

    support = ApplicationRecord(id="app:synthetic-support-bot", name="Synthetic support bot", synthetic=True,
                                description="SYNTHETIC illustrative application wiring for the demo")
    b.ds["applications"].append(support)
    b.ds["slots"] += [
        SlotRecord(id="slot:synthetic-support-bot/chat", application_id=support.id, name="chat",
                   task="text-generation", max_params=1_000_000_000, allowed_formats=["gguf"],
                   uses_revision_id=helpful_gguf,
                   uses_artifact_id=artifact_id(f"{ORG}/helpful-chat-0.9b-GGUF",
                                                sha_for(f"{ORG}/helpful-chat-0.9b-GGUF"),
                                                "helpful-chat-0.9b-GGUF-q4_k_m.gguf")),
        SlotRecord(id="slot:synthetic-support-bot/embed", application_id=support.id, name="embed",
                   task="feature-extraction", allowed_formats=["safetensors"], uses_revision_id=embed),
    ]
    research = ApplicationRecord(id="app:synthetic-research-tool", name="Synthetic research tool", synthetic=True,
                                 description="SYNTHETIC wiring mixing PASS, UNKNOWN and BLOCK slots")
    b.ds["applications"].append(research)
    b.ds["slots"] += [
        SlotRecord(id="slot:synthetic-research-tool/embed", application_id=research.id, name="embed",
                   task="feature-extraction", uses_revision_id=embed),
        SlotRecord(id="slot:synthetic-research-tool/drafts", application_id=research.id, name="drafts",
                   task="text-generation", uses_revision_id=mystery),
        SlotRecord(id="slot:synthetic-research-tool/merge", application_id=research.id, name="merge",
                   task="text-generation", uses_revision_id=merge),
    ]
    b.reconcile()
    return GraphDataset(corpus="synthetic", **b.ds)
