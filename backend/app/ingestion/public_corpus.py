"""Pack selected evidence and rebuild the real demonstration with no acquisition cache."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.contracts.canonical import evidence_id
from app.evidence.corpus import build_corpus
from app.evidence.reconcile import ReconcileContext, derive
from app.graph.invariants import check_invariants
from app.graph.records import GraphDataset, ParentResolution
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter

ROOT = Path(__file__).resolve().parents[3]
PUBLIC_CORPUS = ROOT / "data" / "evidence" / "public-demo-v1.json"
FORMAT = "modelveto-public-evidence/1"
_MAX_BYTES = 2_000_000


def pack(snapshot: Path, cache: Path, output: Path) -> None:
    """Export source records only. Reconciliation runs after import."""
    dataset, build, _ = build_corpus([(snapshot, cache)])
    expected = len(json.loads(snapshot.read_bytes())["models"])
    if any(build.stats.values()) or len(dataset.revisions) != expected:
        raise ValueError("The source cache lacks records required by the selected snapshot")
    raw = dataset.model_dump(
        mode="json", include={"corpus", "repositories", "revisions", "artifacts", "evidence"}, exclude_none=True,
    )
    # Keep source URLs, hashes and factual selected fields. Do not copy upstream license text into the pack.
    raw["evidence"] = [row for row in raw["evidence"] if row["field"] != "license_file.text"]
    output.write_bytes((json.dumps({"format": FORMAT, "source": raw}, indent=2, sort_keys=True) + "\n").encode())


def read_public_dataset(path: Path = PUBLIC_CORPUS) -> GraphDataset:
    with path.open("rb") as source:
        body = source.read(_MAX_BYTES + 1)
    if len(body) > _MAX_BYTES:
        raise ValueError("Public evidence pack exceeds its byte cap")
    doc = json.loads(body)
    if not isinstance(doc, dict) or doc.get("format") != FORMAT:
        raise ValueError("Unsupported public evidence pack format")
    raw = doc.get("source")
    if not isinstance(raw, dict) or set(raw) != {"corpus", "repositories", "revisions", "artifacts", "evidence"}:
        raise ValueError("The public evidence pack must contain source records only")
    dataset = GraphDataset.model_validate(raw)
    if dataset.corpus != "real" or any(row.synthetic for row in dataset.evidence):
        raise ValueError("The public evidence pack must contain real evidence")
    if any(
        row.field == "license_file.text" or row.source_kind == "org_attestation"
        or row.id != evidence_id(row.model_dump(mode="json"))
        for row in dataset.evidence
    ):
        raise ValueError("Unexpected evidence type or inconsistent evidence ID")
    context = ReconcileContext(
        revisions={row.id: row.repo_id for row in dataset.revisions},
        artifacts={row.id: row.revision_id for row in dataset.artifacts},
        resolved={row.repo_id.casefold(): row.id for row in dataset.revisions if row.resolved},
        canonical_repo={row.repo_id.casefold(): row.repo_id for row in dataset.repositories},
        repo_status={row.repo_id.casefold(): row.fetch_status for row in dataset.repositories},
    )
    derived = derive(dataset.evidence, context)
    return dataset.model_copy(update={
        "license_claims": derived.license_claims,
        "ancestry_claims": derived.ancestry_claims,
        "parent_resolutions": [
            ParentResolution(claim_id=row.claim_id, parent_revision_id=row.parent_revision_id)
            for row in derived.resolutions
        ],
        "gaps": derived.gaps,
    })


def rebuild(store_path: Path, path: Path = PUBLIC_CORPUS) -> dict[str, int]:
    if store_path.exists() or store_path.resolve() == (ROOT / "data" / "modelveto.rl").resolve():
        raise ValueError("Rebuild requires a new scratch store")
    dataset = read_public_dataset(path)
    with GraphStore(store_path) as store:
        writer = GraphWriter(store)
        counts = writer.load_dataset(dataset)
        writer.record_cycle_gaps()
        if violations := check_invariants(store):
            raise ValueError(f"Public evidence rebuild violates graph invariants: {violations[:3]}")
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("rebuild")
    build.add_argument("--input", type=Path, default=PUBLIC_CORPUS)
    build.add_argument("--store", type=Path, required=True)
    generate = commands.add_parser("pack")
    generate.add_argument("--snapshot", type=Path, required=True)
    generate.add_argument("--cache", type=Path, required=True)
    generate.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "pack":
        pack(args.snapshot, args.cache, args.output)
    else:
        print(json.dumps(rebuild(args.store, args.input), sort_keys=True))


if __name__ == "__main__":
    main()
