"""Organization registry parsing and attestation evidence (D-035). Pure; expectations written before running.

- the shipped ACME registry parses, is explicitly illustrative, and names exact revisions;
- invalid registries fail closed: unknown keys, non-exact subjects, implicit `illustrative`, duplicates, other
  decisions, bad ids;
- attestation evidence is deterministic (same bytes → same ids), carries the `[org-registry:<id>; ILLUSTRATIVE]` tag
  and the disclaimer, and yields an `attested_root` / `org_asserted` foundation claim whose basis keeps the tag;
- `registry_tag` returns (None, False) for untagged text (legacy/synthetic attestations).
"""

from __future__ import annotations

import pytest

from app.evidence.foundation import foundation_claims
from app.evidence.org_registry import (
    OrgRegistryError,
    attestation_records,
    load_registry,
    parse_registry,
    registry_tag,
)

GOOD = b"""
format: mv-org-registry/1
registry_id: test-org
illustrative: true
organization: Test Org (fictional)
effective_date: "2026-12-06"
notice: Fictional test registry.
authority: Test governance board.
entries:
  - subject: hf:org/base@0123456789abcdef0123456789abcdef01234567
    decision: accepted_foundation_root
    approved_by_role: Board
    rationale: Reviewed.
"""


def test_shipped_acme_registry_is_explicitly_illustrative():
    reg = load_registry("acme-illustrative")
    assert reg.illustrative is True and "fictional" in reg.organization.lower()
    assert "ILLUSTRATIVE" in reg.notice and reg.entries
    assert all(e.subject.startswith("hf:") and len(e.subject.rsplit("@", 1)[1]) == 40 for e in reg.entries)


@pytest.mark.parametrize("mutate", [
    lambda t: t + b"extra_key: 1\n",
    lambda t: t.replace(b"illustrative: true", b"illustrative: yes-ish"),
    lambda t: t.replace(b"illustrative: true\n", b""),
    lambda t: t.replace(b"@0123456789abcdef0123456789abcdef01234567", b"@main"),
    lambda t: t.replace(b"accepted_foundation_root", b"trained_from_scratch"),
    lambda t: t.replace(b"registry_id: test-org", b"registry_id: ../etc"),
    lambda t: t + t[t.index(b"  - subject"):],  # duplicate subject
    lambda t: t.replace(b"format: mv-org-registry/1", b"format: other/1"),
])
def test_invalid_registries_fail_closed(mutate):
    with pytest.raises(OrgRegistryError):
        parse_registry(mutate(GOOD))


def test_load_registry_rejects_path_like_ids():
    for bad in ("../acme-illustrative", "ACME", "", "a/b"):
        with pytest.raises(OrgRegistryError):
            load_registry(bad)


def test_attestation_records_are_deterministic_tagged_and_derive_attested_roots():
    reg = parse_registry(GOOD)
    a, b = attestation_records(reg), attestation_records(parse_registry(GOOD))
    assert [r.id for r in a] == [r.id for r in b] and len(a) == 1
    rec = a[0]
    assert rec.source_kind.value == "org_attestation" and rec.content_sha256 == reg.sha256
    assert rec.raw_value.startswith("[org-registry:test-org; ILLUSTRATIVE] ")
    assert "not a genuine independent attestation" in rec.raw_value
    assert attestation_records(reg, subjects=set()) == []
    (claim,) = foundation_claims(rec.subject_id, [rec])
    assert (claim.assertion.value, claim.binding.value) == ("attested_root", "org_asserted")
    assert registry_tag(claim.basis) == ("test-org", True)


def test_registry_tag_of_untagged_text():
    assert registry_tag("test") == (None, False)
    assert registry_tag(None) == (None, False)
    assert registry_tag("[org-registry:real-org] Real Org accepts …") == ("real-org", False)
