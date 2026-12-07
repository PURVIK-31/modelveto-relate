"""Sanity tests for shared contract types. Expected outcomes follow docs/POLICY_SPEC.md §1 and §5."""

import pytest
from pydantic import ValidationError

from app.contracts.models import (
    REASON_SEVERITY,
    EvidenceRecord,
    GgufHeaderResult,
    ReasonCode,
    Severity,
    Verdict,
    aggregate_verdicts,
)


@pytest.mark.parametrize(
    ("verdicts", "expected"),
    [
        ([Verdict.PASS, Verdict.PASS], Verdict.PASS),
        ([Verdict.PASS, Verdict.UNKNOWN], Verdict.UNKNOWN),
        ([Verdict.UNKNOWN, Verdict.BLOCK, Verdict.PASS], Verdict.BLOCK),
        ([], Verdict.UNKNOWN),  # fail closed
    ],
)
def test_aggregation_precedence(verdicts, expected):
    assert aggregate_verdicts(verdicts) == expected


def test_every_reason_code_has_a_severity():
    assert set(REASON_SEVERITY) == set(ReasonCode)
    assert REASON_SEVERITY[ReasonCode.UNDECLARED_ROOT] is Severity.UNKNOWN
    assert REASON_SEVERITY[ReasonCode.LICENSE_NOT_ALLOWED] is Severity.BLOCK


def _evidence(**overrides):
    base = {
        "id": "ev:" + "a" * 64,
        "source_kind": "model_card",
        "url": "https://huggingface.co/org/model/resolve/" + "b" * 40 + "/README.md",
        "revision_sha": "b" * 40,
        "subject_id": "hf:org/model@" + "b" * 40,
        "field": "cardData.license",
        "raw_value": "apache-2.0",
        "retrieved_at": "2026-12-06T00:00:00Z",
        "parser": "pyyaml",
        "parser_version": "6.0.4",
        "status": "ok",
    }
    base.update(overrides)
    return EvidenceRecord(**base)


def test_evidence_record_validates_pins_and_rejects_unknown_fields():
    assert _evidence().status == "ok"
    with pytest.raises(ValidationError):
        _evidence(revision_sha="main")  # floating refs are not valid pins
    with pytest.raises(ValidationError):
        _evidence(raw_value="x" * 5000)  # raw values are capped at 4 KiB
    with pytest.raises(ValidationError):
        _evidence(unexpected="field")


def test_evidence_record_is_immutable():
    rec = _evidence()
    with pytest.raises(ValidationError):
        rec.raw_value = "mit"


def test_gguf_header_result_accepts_bridge_schema_alias():
    parsed = GgufHeaderResult.model_validate(
        {
            "schema": "mv-gguf-header/1",
            "url": "https://huggingface.co/o/r/resolve/" + "c" * 40 + "/m.gguf",
            "status": "ok",
            "bytes_transferred": 8_000_000,
            "requests": 4,
            "elapsed_ms": 3340,
            "general": {"general.architecture": "qwen2", "general.license": None},
            "parser_version": "0.4.6",
        }
    )
    assert parsed.general["general.license"] is None  # missing key = absence of evidence
