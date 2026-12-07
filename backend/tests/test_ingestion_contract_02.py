from pathlib import Path

from pydantic import TypeAdapter

from app.contracts.canonical import evidence_id
from app.contracts.models import ClaimSource, EvidenceRecord, EvidenceStatus, SourceKind
from app.evidence.fields import base_model_source, license_source, parse_base_models
from app.graph.records import ArtifactRecord, GraphDataset, RepositoryRecord, RevisionRecord
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter

SAMPLE = Path(__file__).resolve().parents[2] / "data/evidence/mv007-onellm-v1-records.json"
QUANT = "DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF"
TUNE = "DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it"
ROOT = "meta-llama/Llama-3.2-1B-Instruct"
PINS = {
    QUANT: "a943905f9d0fe4bb21beaca5702b9e75cd9e16ba",
    TUNE: "74f1e86e74e2f2d23176df07281d66eb5ba2b16a",
    ROOT: "9213176726f574b556790deb65791e0c5aa438b6",
}
ARTIFACT = "onellm-doey-v1-llama-3.2-1b-it-q8_0.gguf"


def test_real_evidence_is_canonical_and_loads_without_reconciliation(tmp_path):
    records = TypeAdapter(list[EvidenceRecord]).validate_json(SAMPLE.read_bytes())
    assert len({row.id for row in records}) == len(records)
    for row in records:
        assert row.id == evidence_id(row.model_dump(mode="json"))
        assert not row.synthetic
        assert row.source_kind != SourceKind.ORG_ATTESTATION
        if row.source_kind != SourceKind.HUB_API:
            assert row.revision_sha in row.url
    card = {
        (r.subject_id.split("@")[0], r.field): r.raw_value
        for r in records if r.source_kind == SourceKind.MODEL_CARD and r.status == EvidenceStatus.OK
    }
    assert parse_base_models(card[f"hf:{QUANT}", "cardData.base_model"]) == [TUNE]
    assert parse_base_models(card[f"hf:{TUNE}", "cardData.base_model"]) == [ROOT]
    assert card[f"hf:{ROOT}", "cardData.license"] == "llama3.2"

    header = {r.field: r for r in records if r.source_kind == SourceKind.GGUF_HEADER}
    artifact_id = f"art:{QUANT}@{PINS[QUANT]}/{ARTIFACT}"
    assert header["general.license"].subject_id == artifact_id
    assert license_source(header["general.license"]) == ClaimSource.GGUF_HEADER
    assert header["general.license"].raw_value == "apache-2.0"
    base = header["general.base_model.0.repo_url"]
    assert base_model_source(base) == (ClaimSource.GGUF_HEADER, 0)
    assert parse_base_models(base.raw_value) == [ROOT]

    dataset = GraphDataset(
        corpus="real",
        repositories=[RepositoryRecord(id=f"hf:{repo}", repo_id=repo, fetch_status="ok") for repo in PINS],
        revisions=[
            RevisionRecord(
                id=f"hf:{repo}@{pin}", repo_id=repo, revision_sha=pin, retrieved_at=records[0].retrieved_at,
            )
            for repo, pin in PINS.items()
        ],
        artifacts=[ArtifactRecord(
            id=artifact_id, revision_id=f"hf:{QUANT}@{PINS[QUANT]}",
            path=ARTIFACT, format="gguf", header_status="ok",
        )],
        evidence=records,
    )
    with GraphStore(tmp_path / "one-llm.rl") as store:
        assert GraphWriter(store).load_dataset(dataset)["evidence"] == len(records)
