"""POLICY_SPEC mv-policy/0.2 §7 required cases, evaluated by the pure engine on SYNTHETIC inputs.

Expected verdicts and reason codes in this file were written from the spec BEFORE the engine was implemented.
Each case states: verdict, the set of non-INFO reason codes, and (where relevant) subject and path.
"""

from __future__ import annotations

import random

import pytest

from app.contracts.models import Verdict
from app.policy.engine import evaluate
from app.policy.profile import parse_policy
from tests.policy.builder import B, rid, slot

POLICY = b"""
name: test-strict
version: 1
license_normalization: default-v1
rules:
  - {key: license-allowlist, kind: license_allowlist, allow: [apache-2.0, mit, bsd-3-clause], deny: []}
  - {key: ancestry-complete, kind: ancestry_completeness, accepted_foundation_sources: [org_attestation]}
  - {key: traversal-bounds, kind: traversal_limits, max_depth: 12, max_nodes: 500}
  - {key: slot-fit, kind: slot_requirements}
"""


def policy(max_depth: int = 12, max_nodes: int = 500, deny: str = "[]"):
    text = POLICY.replace(b"max_depth: 12", f"max_depth: {max_depth}".encode())
    text = text.replace(b"max_nodes: 500", f"max_nodes: {max_nodes}".encode())
    text = text.replace(b"deny: []", f"deny: {deny}".encode())
    return parse_policy(text)


def codes(result, severity=None):
    return sorted({r.code.value for r in result.reasons if r.severity.value != "INFO"} if severity is None
                  else {r.code.value for r in result.reasons if r.severity.value == severity})


def reason(result, code):
    matches = [r for r in result.reasons if r.code.value == code]
    assert matches, f"no {code} in {[r.code.value for r in result.reasons]}"
    return matches[0]


# --------------------------------------------------------------------------- roots (D-013 rev. 2)
def test_evidenced_foundation_root_with_allowed_license_passes():
    res = evaluate(B().rev("root", "apache-2.0", root="org_attestation").build("root"), policy())
    assert res.verdict is Verdict.PASS and res.approved is True
    assert codes(res) == []
    assert codes(res, "INFO") == ["FOUNDATION_ROOT_EVIDENCED"]


def test_evidenced_root_is_not_auto_approved_when_license_restrictive():
    res = evaluate(B().rev("root", "llama3", root="org_attestation").build("root"), policy())
    assert res.verdict is Verdict.BLOCK and res.approved is False
    assert codes(res) == ["LICENSE_NOT_ALLOWED"]


def test_undeclared_root_is_unknown():
    res = evaluate(B().rev("root", "mit").build("root"), policy())
    assert res.verdict is Verdict.UNKNOWN and res.approved is False
    assert codes(res) == ["UNDECLARED_ROOT"]


def test_foundation_claim_from_non_accepted_source_is_undeclared_root():
    res = evaluate(B().rev("root", "mit", root="model_card").build("root"), policy())
    assert res.verdict is Verdict.UNKNOWN
    assert codes(res) == ["UNDECLARED_ROOT"]


def test_unavailable_ancestry_source_is_missing_not_undeclared():
    res = evaluate(B().rev("root", "mit").gap("root", "unavailable_source").build("root"), policy())
    assert res.verdict is Verdict.UNKNOWN
    assert codes(res) == ["SOURCE_UNAVAILABLE"]
    assert reason(res, "SOURCE_UNAVAILABLE").gap_ids  # cites the gap


# --------------------------------------------------------------------------- multi-hop / multi-parent
def test_two_hop_restrictive_ancestor_under_permissive_child_blocks_with_path():
    b = (B().rev("t", "apache-2.0").rev("m", "apache-2.0").rev("r", "llama3", root="org_attestation")
         .parent("t", "m", "quantized").parent("m", "r", "finetune"))
    res = evaluate(b.build("t"), policy())
    assert res.verdict is Verdict.BLOCK
    assert codes(res) == ["LICENSE_NOT_ALLOWED"]
    r = reason(res, "LICENSE_NOT_ALLOWED")
    assert r.subject_id == rid("r")
    assert r.path == [rid("t"), rid("m"), rid("r")]
    assert r.evidence_ids


def test_multi_parent_merge_with_one_restrictive_parent_blocks():
    b = (B().rev("t", "apache-2.0").rev("p", "apache-2.0", root="org_attestation")
         .rev("q", "llama3", root="org_attestation").parent("t", "p", "merge").parent("t", "q", "merge"))
    res = evaluate(b.build("t"), policy())
    assert res.verdict is Verdict.BLOCK
    assert reason(res, "LICENSE_NOT_ALLOWED").path == [rid("t"), rid("q")]


def test_multi_parent_with_unresolved_parent_and_rest_allowed_is_unknown():
    b = (B().rev("t", "apache-2.0").rev("p", "apache-2.0", root="org_attestation")
         .parent("t", "p", "merge").parent("t", "ghost", "merge", resolved=False, fetch_status="not_found"))
    res = evaluate(b.build("t"), policy())
    assert res.verdict is Verdict.UNKNOWN
    assert codes(res) == ["UNRESOLVED_PARENT"]


def test_gated_parent_is_inaccessible():
    b = B().rev("t", "apache-2.0").parent("t", "gated-base", resolved=False, fetch_status="gated")
    res = evaluate(b.build("t"), policy())
    assert res.verdict is Verdict.UNKNOWN
    assert codes(res) == ["INACCESSIBLE_PARENT"]


def test_proven_violation_blocks_despite_unrelated_uncertainty():
    b = (B().rev("t", "apache-2.0").rev("q", "llama3", root="org_attestation")
         .parent("t", "q", "merge").parent("t", "ghost", "merge", resolved=False, fetch_status="not_found"))
    res = evaluate(b.build("t"), policy())
    assert res.verdict is Verdict.BLOCK
    assert codes(res) == ["LICENSE_NOT_ALLOWED", "UNRESOLVED_PARENT"]  # UNKNOWN reason still listed


# --------------------------------------------------------------------------- license claims (D-014 rev. 2)
def test_contradictory_card_vs_header_is_unknown():
    b = B().rev("t", ("model_card", "apache-2.0"), ("gguf_header", "llama3"), root="org_attestation")
    res = evaluate(b.build("t"), policy())
    assert res.verdict is Verdict.UNKNOWN
    assert codes(res) == ["CONTRADICTORY_LICENSE_EVIDENCE"]


def test_two_different_not_allowed_licenses_still_block():
    b = B().rev("t", ("model_card", "llama3"), ("gguf_header", "gemma"), root="org_attestation")
    res = evaluate(b.build("t"), policy())
    assert res.verdict is Verdict.BLOCK
    assert codes(res) == ["LICENSE_NOT_ALLOWED"]


def test_not_allowed_plus_unrecognized_claim_is_unknown():
    b = B().rev("t", ("model_card", "Custom Research License"), ("gguf_header", "llama3"), root="org_attestation")
    res = evaluate(b.build("t"), policy())
    assert res.verdict is Verdict.UNKNOWN
    assert codes(res) == ["UNSUPPORTED_LICENSE_EXPRESSION"]


def test_missing_gguf_license_key_with_allowed_card_passes():
    # No gguf_header claim exists at all: absence of evidence, not contradiction.
    b = B().rev("t", ("model_card", "apache-2.0"), root="org_attestation")
    b.artifact("t", "model-q4.gguf", "gguf")
    res = evaluate(b.build("t"), policy())
    assert res.verdict is Verdict.PASS


def test_unsupported_expression_is_unknown():
    res = evaluate(B().rev("t", "apache-2.0 OR other", root="org_attestation").build("t"), policy())
    assert res.verdict is Verdict.UNKNOWN
    assert codes(res) == ["UNSUPPORTED_LICENSE_EXPRESSION"]


def test_deny_listed_claim_plus_allowed_claim_blocks():
    b = B().rev("t", ("model_card", "apache-2.0"), ("gguf_header", "cc-by-nc-4.0"), root="org_attestation")
    res = evaluate(b.build("t"), policy(deny="[cc-by-nc-4.0]"))
    assert res.verdict is Verdict.BLOCK
    assert codes(res) == ["DENIED_LICENSE"]


def test_no_license_claims_is_missing_license_evidence():
    res = evaluate(B().rev("t", root="org_attestation").build("t"), policy())
    assert res.verdict is Verdict.UNKNOWN
    assert codes(res) == ["MISSING_LICENSE_EVIDENCE"]


# --------------------------------------------------------------------------- contested ancestry
def test_foundation_claim_on_node_with_declared_parents_is_contradictory():
    b = (B().rev("t", "apache-2.0", root="org_attestation").rev("p", "apache-2.0", root="org_attestation")
         .parent("t", "p"))
    res = evaluate(b.build("t"), policy())
    assert res.verdict is Verdict.UNKNOWN
    assert codes(res) == ["CONTRADICTORY_ANCESTRY_EVIDENCE"]


def test_restrictive_ancestor_reachable_only_through_contested_ancestry_is_unknown():
    b = (B().rev("t", "apache-2.0").rev("m", "apache-2.0", root="org_attestation")
         .rev("r", "llama3", root="org_attestation").parent("t", "m").parent("m", "r"))
    res = evaluate(b.build("t"), policy())
    assert res.verdict is Verdict.UNKNOWN
    assert "LICENSE_NOT_ALLOWED" not in codes(res)
    downgraded = [r for r in res.reasons if r.code.value == "CONTRADICTORY_ANCESTRY_EVIDENCE"
                  and r.subject_id == rid("r")]
    assert downgraded and "LICENSE_NOT_ALLOWED" in downgraded[0].message


def test_restrictive_ancestor_with_an_uncontested_path_still_blocks():
    b = (B().rev("t", "apache-2.0").rev("m", "apache-2.0", root="org_attestation")
         .rev("r", "llama3", root="org_attestation").parent("t", "m", "merge").parent("m", "r")
         .parent("t", "r", "merge"))
    res = evaluate(b.build("t"), policy())
    assert res.verdict is Verdict.BLOCK
    assert reason(res, "LICENSE_NOT_ALLOWED").path == [rid("t"), rid("r")]


# --------------------------------------------------------------------------- traversal
def test_cycle_is_unknown_and_terminates():
    b = (B().rev("t", "apache-2.0").rev("a", "apache-2.0").rev("b", "apache-2.0")
         .parent("t", "a").parent("a", "b").parent("b", "a"))
    res = evaluate(b.build("t"), policy())
    assert res.verdict is Verdict.UNKNOWN
    assert codes(res) == ["CYCLE_DETECTED"]
    assert reason(res, "CYCLE_DETECTED").subject_id == min(rid("a"), rid("b"))


def test_depth_limit_is_unknown():
    b = (B().rev("t", "apache-2.0").rev("a", "apache-2.0").rev("b", "apache-2.0")
         .rev("c", "apache-2.0", root="org_attestation").parent("t", "a").parent("a", "b").parent("b", "c"))
    res = evaluate(b.build("t"), policy(max_depth=2))
    assert res.verdict is Verdict.UNKNOWN
    assert codes(res) == ["TRAVERSAL_LIMIT"]
    assert reason(res, "TRAVERSAL_LIMIT").subject_id == rid("b")


def test_depth_limit_plus_proven_violation_within_bounds_blocks():
    b = (B().rev("t", "apache-2.0").rev("a", "llama3").rev("b", "apache-2.0")
         .rev("c", "apache-2.0", root="org_attestation").parent("t", "a").parent("a", "b").parent("b", "c"))
    res = evaluate(b.build("t"), policy(max_depth=2))
    assert res.verdict is Verdict.BLOCK
    assert codes(res) == ["LICENSE_NOT_ALLOWED", "TRAVERSAL_LIMIT"]


def test_node_budget_is_unknown():
    b = (B().rev("t", "apache-2.0").rev("p1", "mit", root="org_attestation")
         .rev("p2", "mit", root="org_attestation").rev("p3", "mit", root="org_attestation")
         .parent("t", "p1", "merge").parent("t", "p2", "merge").parent("t", "p3", "merge"))
    res = evaluate(b.build("t"), policy(max_nodes=2))
    assert res.verdict is Verdict.UNKNOWN
    assert codes(res) == ["TRAVERSAL_LIMIT"]


def test_repo_only_parent_is_informational():
    b = (B().rev("t", "apache-2.0").rev("p", "apache-2.0", root="org_attestation")
         .parent("t", "p", basis="declared_repo_only"))
    res = evaluate(b.build("t"), policy())
    assert res.verdict is Verdict.PASS
    assert "PARENT_REVISION_NOT_PINNED_BY_SOURCE" in codes(res, "INFO")


# --------------------------------------------------------------------------- slot requirements
def _slot_case(**rev_props):
    return B().rev("t", "apache-2.0", root="org_attestation", pipeline_tag="text-generation", **rev_props)


def test_slot_max_params_exceeded_blocks():
    b = _slot_case(param_count=8_000_000_000, param_count_source="gguf_header")
    b.artifact("t", "m.gguf")
    res = evaluate(b.build("t", slot(max_params=1_000_000_000)), policy())
    assert res.verdict is Verdict.BLOCK
    assert codes(res) == ["SLOT_REQUIREMENT_VIOLATED"]


def test_slot_param_count_missing_is_unknown():
    b = _slot_case()
    res = evaluate(b.build("t", slot(max_params=1_000_000_000)), policy())
    assert res.verdict is Verdict.UNKNOWN
    assert codes(res) == ["MISSING_SLOT_METADATA"]


def test_slot_requirements_satisfied_pass():
    b = _slot_case(param_count=500_000_000, param_count_source="gguf_header")
    art = b.artifact("t", "m.gguf", "gguf")
    res = evaluate(b.build("t", slot(task="text-generation", max_params=1_000_000_000,
                                      allowed_formats=["gguf"], artifact_id=art)), policy())
    assert res.verdict is Verdict.PASS


def test_slot_format_not_allowed_blocks():
    b = _slot_case()
    art = b.artifact("t", "m.safetensors", "safetensors")
    res = evaluate(b.build("t", slot(allowed_formats=["gguf"], artifact_id=art)), policy())
    assert res.verdict is Verdict.BLOCK


def test_artifact_claim_scope_pinned_vs_unpinned():
    b = B().rev("t", ("model_card", "apache-2.0"), root="org_attestation")
    b.artifact("t", "a.gguf", "gguf", ("gguf_header", "llama3"))
    clean = b.artifact("t", "b.gguf", "gguf")
    unpinned = evaluate(b.build("t"), policy())
    pinned = evaluate(b.build("t", slot(artifact_id=clean)), policy())
    assert unpinned.verdict is Verdict.UNKNOWN  # card allowed vs one artifact header not allowed
    assert codes(unpinned) == ["CONTRADICTORY_LICENSE_EVIDENCE"]
    assert pinned.verdict is Verdict.PASS


# --------------------------------------------------------------------------- identity / determinism
def test_different_revisions_of_same_repo_are_independent():
    b = B().rev("v1", "apache-2.0", root="org_attestation").rev("v2", "cc-by-nc-4.0", root="org_attestation")
    assert evaluate(b.build("v1"), policy()).verdict is Verdict.PASS
    assert evaluate(b.build("v2"), policy()).verdict is Verdict.BLOCK


def test_result_is_deterministic_under_input_reordering():
    b = (B().rev("t", "apache-2.0").rev("p", "apache-2.0", root="org_attestation")
         .rev("q", "llama3", root="org_attestation").parent("t", "p", "merge").parent("t", "q", "merge")
         .parent("t", "ghost", "merge", resolved=False, fetch_status="not_found"))
    inp = b.build("t")
    first = evaluate(inp, policy()).model_dump_json()
    shuffled = inp.model_copy(update={
        k: random.Random(7).sample(getattr(inp, k), len(getattr(inp, k)))
        for k in ("revisions", "license_claims", "ancestry_claims", "foundation_claims", "repositories")
    })
    assert evaluate(shuffled, policy()).model_dump_json() == first


@pytest.mark.parametrize("verdict", ["BLOCK", "UNKNOWN"])
def test_block_and_unknown_both_deny_approval(verdict):
    lic = "llama3" if verdict == "BLOCK" else "Custom"
    res = evaluate(B().rev("t", lic, root="org_attestation").build("t"), policy())
    assert res.verdict.value == verdict and res.approved is False
