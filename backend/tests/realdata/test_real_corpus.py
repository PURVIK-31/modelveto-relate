"""REAL-evidence regression from checked-in evidence, with no network or crawler cache.

Expected outcomes were established in this session by the production engine and independently re-validated live
(app.evidence.refetch, 35/35 checks); they are recorded here as regression expectations, not hand-written verdicts.
"""

from __future__ import annotations

import pytest

from app.graph.store import GraphStore
from app.ingestion.public_corpus import rebuild
from app.policy.profile import load_policy
from app.policy.service import audit_revision

POLICY = load_policy("policy:strict-permissive@1")
DOEY = "hf:DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF@a943905f9d0fe4bb21beaca5702b9e75cd9e16ba"
META = "hf:meta-llama/Llama-3.2-1B-Instruct@9213176726f574b556790deb65791e0c5aa438b6"
DS_LLAMA = "hf:unsloth/DeepSeek-R1-Distill-Llama-8B-GGUF@615f8936e16dfde29dcc00be71145d4d5ce8ed53"
DS_QWEN = "hf:unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF@3cb4d15544a2a5e07439592b9a0965b6445fbd34"


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    path = tmp_path_factory.mktemp("real") / "real.rl"
    assert rebuild(path)["revisions"] >= 26
    with GraphStore(path, read_only=True) as s:
        yield s


def codes(res):
    return sorted({r.code.value for r in res.reasons if r.severity.value != "INFO"})


def test_doey_blocks_on_meta_upstream(store):
    res = audit_revision(store, DOEY, POLICY)
    assert res.verdict.value == "BLOCK" and res.synthetic is False
    block = next(r for r in res.reasons if r.code.value == "LICENSE_NOT_ALLOWED")
    assert block.subject_id == META and "2 declared ancestry route(s)" in block.message
    assert {n.id for n in res.lineage.nodes if n.label == "ModelRevision"} == {
        DOEY, META, "hf:DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it@74f1e86e74e2f2d23176df07281d66eb5ba2b16a"}


def test_unsloth_card_vs_header_discrepancies_are_preserved(store):
    llama, qwen = audit_revision(store, DS_LLAMA, POLICY), audit_revision(store, DS_QWEN, POLICY)
    assert llama.verdict.value == "UNKNOWN" and "CONTRADICTORY_LICENSE_EVIDENCE" in codes(llama)
    assert qwen.verdict.value == "UNKNOWN" and codes(qwen) == ["UNDECLARED_ROOT"]  # apache-2.0 vs mit: both allowed
    rows = store.run("MATCH (s)-[:HAS_CLAIM]->(c:LicenseClaim) WHERE s.id STARTS WITH $p "
                     "RETURN c.asserted_by AS src, c.value_raw AS v ORDER BY src, v",
                     {"p": "art:unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF@"})
    assert [(r["src"], r["v"]) for r in rows] == [("gguf_header", "mit")]
