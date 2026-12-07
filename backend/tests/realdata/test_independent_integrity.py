"""Independent negative tests against the integrated public-evidence path."""

import json

import pytest

from app.certificates.export import export_audit
from app.certificates.replay import ReplayError, replay_bundle
from app.certificates.verify import verify_bundle
from app.contracts.models import Verdict
from app.graph.store import GraphStore
from app.ingestion.public_corpus import PUBLIC_CORPUS, read_public_dataset, rebuild
from app.policy.engine import evaluate
from app.policy.licenses import normalize_license
from app.policy.profile import load_policy
from tests.policy.builder import B

DOEY = "hf:DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF@a943905f9d0fe4bb21beaca5702b9e75cd9e16ba"
POLICY = load_policy("policy:strict-permissive@1")


@pytest.mark.parametrize(("raw", "key", "status"), [
    (" Apache License, Version 2.0 ", "apache-2.0", "recognized"),
    ("MІT", None, "unrecognized"),  # Cyrillic capital І
    ("MIT" + "x" * 260, None, "unrecognized"),
    ("Apache-2.0 WITH example-exception", None, "unsupported_expression"),
    ("(MIT AND Apache-2.0)", None, "unsupported_expression"),
    ("other", None, "unrecognized"),
], ids=["exact-alias", "confusable", "oversize", "spdx-exception", "spdx-expression", "generic-label"])
def test_normalization_never_approves_an_unsupported_or_lookalike_license(raw, key, status):
    normalized = normalize_license(raw)
    assert (normalized.key, normalized.status) == (key, status)
    result = evaluate(B().rev("root", raw, root="org_attestation").build("root"), POLICY)
    expected = Verdict.PASS if key else Verdict.UNKNOWN
    assert result.verdict == expected
    assert result.approved == (expected == Verdict.PASS)


def test_public_pack_rejects_modified_evidence_without_recomputed_id(tmp_path):
    pack = json.loads(PUBLIC_CORPUS.read_bytes())
    record = next(row for row in pack["source"]["evidence"] if row["field"] == "cardData.license")
    record["retrieved_at"] = "2026-12-06T00:00:00+00:00"
    path = tmp_path / "modified.json"
    path.write_text(json.dumps(pack), encoding="utf-8")
    with pytest.raises(ValueError, match="inconsistent evidence ID"):
        read_public_dataset(path)


@pytest.fixture(scope="module")
def public_store(tmp_path_factory):
    path = tmp_path_factory.mktemp("public-integrity") / "real.rl"
    rebuild(path)
    return path


@pytest.mark.parametrize(("variant", "expected"), [
    ("changed-source", "TAMPERED"),
    ("missing-source", "MISSING_EVIDENCE"),
])
def test_real_certificate_damage_is_rejected_before_native_replay(public_store, tmp_path, variant, expected):
    bundle = tmp_path / "certificate"
    with GraphStore(public_store, read_only=True) as store:
        result = export_audit(store, POLICY, bundle, created_at="2026-12-06T00:00:00Z", revision_id=DOEY)
    assert result["verdict"] == "BLOCK"
    assert verify_bundle(bundle).status.value == "VERIFIED"
    manifest = json.loads((bundle / "cert.json").read_bytes())
    source = next(row for row in manifest["sources"] if row["field"] == "cardData.license")
    path = bundle / "evidence" / f"{source['evidence_id'].removeprefix('ev:')}.json"
    if variant == "changed-source":
        path.write_bytes(path.read_bytes() + b"\n")
    else:
        path.unlink()
    assert verify_bundle(bundle).status.value == expected
    replay_path = tmp_path / "replay.rl"
    with pytest.raises(ReplayError, match="refusing to replay"):
        replay_bundle(bundle, replay_path)
    assert not replay_path.exists()


def test_malformed_manifest_decision_returns_structured_rejection(public_store, tmp_path):
    # Coordinator (engine 0.3.0): malformed containers are rejected with the structured MALFORMED status
    # (CERTIFICATE_SPEC 1.2); this was an expected failure (AttributeError) before the verifier hardening.
    bundle = tmp_path / "certificate"
    with GraphStore(public_store, read_only=True) as store:
        export_audit(store, POLICY, bundle, created_at="2026-12-06T00:00:00Z", revision_id=DOEY)
    path = bundle / "cert.json"
    manifest = json.loads(path.read_bytes())
    manifest["decision"] = "invalid container"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    result = verify_bundle(bundle)
    assert result.status.value == "MALFORMED" and any("cert.json is malformed" in p for p in result.problems)
