"""Registry-scoped organization attestations in the pure engine (D-035). SYNTHETIC inputs.

Expected outcomes, written before running:
- policy naming registry R + attestation tagged R → PASS; INFO says ILLUSTRATIVE when the tag says so;
- strict-permissive (names no registry) + attestation tagged R → UNKNOWN {UNDECLARED_ROOT}, message explains the
  registry is not trusted by this policy (isolation even if registry data were present);
- publisher-documented-origin + attestation tagged R → UNKNOWN {UNDECLARED_ROOT} (same isolation);
- policy naming registry R + attestation tagged other registry S, or untagged → UNKNOWN {UNDECLARED_ROOT};
- registry-free policies keep accepting untagged attestations (unchanged behavior);
- a registry policy still BLOCKs a not-allowed license (organizational approval never overrides the license rule);
- policy files: organization_registry without org_attestation, or with an invalid id → PolicyError.
"""

from __future__ import annotations

import pytest

from app.policy.engine import evaluate
from app.policy.profile import PolicyError, load_policy, parse_policy
from tests.policy.builder import B
from tests.policy.builder import rid as b_rid

STRICT = load_policy("policy:strict-permissive@1")
PUB = load_policy("policy:publisher-documented-origin@1")
ACME = load_policy("policy:acme-illustrative-strict@1")
TAG = "[org-registry:acme-illustrative; ILLUSTRATIVE] ACME Corp accepts the root."


def codes(res):
    return sorted({r.code.value for r in res.reasons if r.severity.value != "INFO"})


def chain(basis: str, base_license: str = "apache-2.0") -> B:
    b = B().rev("app", "apache-2.0").rev("base", base_license).parent("app", "base")
    return b.foundation(b_rid("base"), "org_attestation", basis=basis)


def test_registry_policy_accepts_its_own_tagged_attestation_with_disclosure():
    res = evaluate(chain(TAG).build("app"), ACME)
    assert (res.verdict.value, res.approved, codes(res)) == ("PASS", True, [])
    info = next(r for r in res.reasons if r.code.value == "FOUNDATION_ROOT_EVIDENCED")
    assert "ILLUSTRATIVE organization registry 'acme-illustrative'" in info.message
    assert "not a genuine independent attestation" in info.message


@pytest.mark.parametrize("policy", [STRICT, PUB])
def test_genuine_policies_never_accept_registry_tagged_attestations(policy):
    res = evaluate(chain(TAG).build("app"), policy)
    assert (res.verdict.value, res.approved, codes(res)) == ("UNKNOWN", False, ["UNDECLARED_ROOT"])
    msg = next(r.message for r in res.reasons if r.code.value == "UNDECLARED_ROOT")
    assert "registry 'acme-illustrative' is not accepted by this policy" in msg


@pytest.mark.parametrize("basis", ["[org-registry:other-org] Other accepts.", "untagged legacy attestation"])
def test_registry_policy_rejects_other_or_untagged_attestations(basis):
    res = evaluate(chain(basis).build("app"), ACME)
    assert (res.verdict.value, codes(res)) == ("UNKNOWN", ["UNDECLARED_ROOT"])


def test_registry_free_policies_keep_accepting_untagged_attestations():
    for policy in (STRICT, PUB):
        assert evaluate(chain("test").build("app"), policy).verdict.value == "PASS"


def test_organizational_approval_never_overrides_the_license_rule():
    res = evaluate(chain(TAG, base_license="llama3.2").build("app"), ACME)
    assert res.verdict.value == "BLOCK" and "LICENSE_NOT_ALLOWED" in codes(res)


_P = """
name: t
version: 1
rules:
  - {{key: a, kind: ancestry_completeness, {anc}}}
  - {{key: t, kind: traversal_limits, max_depth: 4, max_nodes: 50}}
"""


@pytest.mark.parametrize("anc", [
    "accepted_foundation_sources: [publisher_documentation], organization_registry: acme-illustrative",
    "accepted_foundation_sources: [org_attestation], organization_registry: ../acme",
    "accepted_foundation_sources: [org_attestation], organization_registry: ACME",
    "accepted_foundation_sources: [org_attestation], organization_registry: 7",
])
def test_invalid_registry_policy_configurations_fail_closed(anc):
    with pytest.raises(PolicyError):
        parse_policy(_P.format(anc=anc).encode())


def test_policy_summaries_disclose_the_illustrative_registry():
    s = ACME.summary()
    assert s["organization_registry"]["id"] == "acme-illustrative"
    assert s["organization_registry"]["illustrative"] is True
    assert "organization_registry" not in STRICT.summary() and "organization_registry" not in PUB.summary()
    assert STRICT.organization_registry is None and ACME.organization_registry == "acme-illustrative"


def test_registry_policies_are_not_selectable_without_their_registry(tmp_path, monkeypatch):
    from app.evidence import org_registry
    from app.policy.profile import DEFAULT_POLICY_DIR, PolicyRegistry

    for f in DEFAULT_POLICY_DIR.glob("*.yaml"):
        (tmp_path / f.name).write_bytes(f.read_bytes())
    assert "policy:acme-illustrative-strict@1" in {p.id for p in PolicyRegistry(tmp_path).policies()}
    monkeypatch.setattr(org_registry, "REGISTRY_DIR", tmp_path / "missing")
    monkeypatch.setattr(org_registry.load_registry, "__defaults__", (tmp_path / "missing",))
    ids = {p.id for p in PolicyRegistry(tmp_path).policies()}
    assert "policy:acme-illustrative-strict@1" not in ids
    assert {"policy:strict-permissive@1", "policy:publisher-documented-origin@1"} <= ids
