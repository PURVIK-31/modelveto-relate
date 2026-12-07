"""POLICY_SPEC §4.3 foundation-origin acceptance (B-004), pure engine on SYNTHETIC inputs.

Expected outcomes, written from the spec before running:
- strict (org_attestation only) + bound publisher `pretraining_declared` root claim → UNKNOWN {UNDECLARED_ROOT}
- publisher policy + the same claim → PASS (INFO FOUNDATION_ROOT_EVIDENCED, message says publisher-declared)
- publisher policy + weak `training_mentioned` → UNKNOWN {UNDECLARED_ROOT}
- publisher policy + `unbound` claim (revision mismatch / no citation / no hash) → UNKNOWN {UNDECLARED_ROOT}
- publisher policy + no foundation evidence (missing) → UNKNOWN {UNDECLARED_ROOT}
- publisher policy + bound root claim on a node that ALSO declares a parent → UNKNOWN
  {CONTRADICTORY_ANCESTRY_EVIDENCE}; a restrictive license behind that contested node is downgraded (not BLOCK)
- publisher policy + accepted root claim + bound `derivation_declared` → UNKNOWN {CONTRADICTORY_ANCESTRY_EVIDENCE}
- publisher policy + accepted root but a not-allowed license in the chain → BLOCK (violation still wins)
- org attestation keeps working under the publisher policy → PASS
- policy files: unsupported foundation source, `derivation_declared`/`attested_root` as acceptable publisher
  assertions, or assertions without the publisher source → PolicyError (fail closed)
BLOCK and UNKNOWN both deny approval.
"""

from __future__ import annotations

import pytest

from app.policy.engine import evaluate
from app.policy.profile import PolicyError, load_policy, parse_policy
from tests.policy.builder import B
from tests.policy.builder import rid as b_rid

STRICT = load_policy("policy:strict-permissive@1")
PUB = load_policy("policy:publisher-documented-origin@1")


def codes(res):
    return sorted({r.code.value for r in res.reasons if r.severity.value != "INFO"})


def chain(**foundation) -> B:
    """app (apache) -> base (apache, root with the given foundation claim)."""
    b = B().rev("app", "apache-2.0").rev("base", "apache-2.0").parent("app", "base")
    return b.foundation(b_rid("base"), "publisher_documentation", **foundation)


def test_publisher_claim_not_accepted_by_strict_policy():
    res = evaluate(chain().build("app"), STRICT)
    assert (res.verdict.value, res.approved, codes(res)) == ("UNKNOWN", False, ["UNDECLARED_ROOT"])
    msg = next(r.message for r in res.reasons if r.code.value == "UNDECLARED_ROOT")
    assert "publisher_documentation is not an accepted foundation source" in msg


def test_bound_pretraining_declaration_accepted_by_publisher_policy():
    for binding in ("exact_revision", "cited_by_exact_revision"):
        res = evaluate(chain(binding=binding).build("app"), PUB)
        assert (res.verdict.value, res.approved, codes(res)) == ("PASS", True, [])
        info = next(r for r in res.reasons if r.code.value == "FOUNDATION_ROOT_EVIDENCED")
        assert info.subject_id == b_rid("base") and "publisher-declared origin" in info.message


@pytest.mark.parametrize("assertion,binding", [("training_mentioned", "exact_revision"),
                                               ("pretraining_declared", "unbound"),
                                               ("training_mentioned", "unbound")])
def test_weak_or_unbound_publisher_claims_are_unknown(assertion, binding):
    res = evaluate(chain(assertion=assertion, binding=binding).build("app"), PUB)
    assert (res.verdict.value, res.approved, codes(res)) == ("UNKNOWN", False, ["UNDECLARED_ROOT"])


def test_missing_foundation_evidence_is_unknown():
    b = B().rev("app", "apache-2.0").rev("base", "apache-2.0").parent("app", "base")
    res = evaluate(b.build("app"), PUB)
    assert (res.verdict.value, res.approved, codes(res)) == ("UNKNOWN", False, ["UNDECLARED_ROOT"])


def test_root_claim_contradicted_by_declared_parent_is_unknown_and_downgrades_block():
    b = chain().rev("upstream", "llama3").parent("base", "upstream")
    b.foundation(b_rid("upstream"), "org_attestation")
    res = evaluate(b.build("app"), PUB)
    assert (res.verdict.value, res.approved) == ("UNKNOWN", False)
    assert "CONTRADICTORY_ANCESTRY_EVIDENCE" in codes(res) and "LICENSE_NOT_ALLOWED" not in codes(res)


def test_accepted_root_with_bound_derivation_declaration_is_contradictory():
    b = chain()
    b.foundation(b_rid("base"), "publisher_documentation", assertion="derivation_declared")
    res = evaluate(b.build("app"), PUB)
    assert (res.verdict.value, res.approved, codes(res)) == ("UNKNOWN", False, ["CONTRADICTORY_ANCESTRY_EVIDENCE"])


def test_violation_still_blocks_with_accepted_publisher_root():
    b = B().rev("app", "apache-2.0").rev("base", "gemma").parent("app", "base")
    b.foundation(b_rid("base"), "publisher_documentation")
    res = evaluate(b.build("app"), PUB)
    assert (res.verdict.value, res.approved) == ("BLOCK", False)
    assert "LICENSE_NOT_ALLOWED" in codes(res)


def test_org_attestation_still_accepted_under_publisher_policy():
    b = B().rev("app", "apache-2.0").rev("base", "apache-2.0", root="org_attestation").parent("app", "base")
    res = evaluate(b.build("app"), PUB)
    assert (res.verdict.value, res.approved, codes(res)) == ("PASS", True, [])


_BASE = """
name: t
version: 1
license_normalization: default-v1
rules:
  - {{key: a, kind: ancestry_completeness, {anc}}}
  - {{key: t, kind: traversal_limits, max_depth: 4, max_nodes: 50}}
"""


@pytest.mark.parametrize("anc", [
    "accepted_foundation_sources: [model_card]",
    "accepted_foundation_sources: [hub_api, org_attestation]",
    "accepted_foundation_sources: [publisher_documentation], accepted_publisher_assertions: [derivation_declared]",
    "accepted_foundation_sources: [publisher_documentation], accepted_publisher_assertions: [attested_root]",
    "accepted_foundation_sources: [publisher_documentation], accepted_publisher_assertions: []",
    "accepted_foundation_sources: [org_attestation], accepted_publisher_assertions: [pretraining_declared]",
    "accepted_foundation_sources: [web_page]",
])
def test_unsupported_foundation_policy_configurations_fail_closed(anc):
    with pytest.raises(PolicyError):
        parse_policy(_BASE.format(anc=anc).encode())


def test_publisher_policy_default_assertions():
    p = parse_policy(_BASE.format(anc="accepted_foundation_sources: [publisher_documentation]").encode())
    assert p.ancestry_rule.accepted_publisher_assertions == frozenset({"pretraining_declared"})
    assert STRICT.ancestry_rule.accepted_publisher_assertions == frozenset()
