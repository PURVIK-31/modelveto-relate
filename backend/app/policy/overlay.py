"""Opt-in organization-registry overlay (D-035): registry attestations exist only inside a rolled-back transaction.

A policy whose `ancestry_completeness` rule names an `organization_registry` is evaluated with that registry's
`org_attestation` evidence written into the store inside a native Relate rollback-only transaction; the transaction is
always rolled back afterwards, so no store (canonical or working copy) ever commits registry data, and evaluations
under every other policy never see it. Nested service calls under the same overlay reuse it (re-entrant).

Policies that name no registry run exactly as before (no transaction, no writes): the genuine policies are unchanged.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from app.evidence.foundation import foundation_claims
from app.evidence.org_registry import OrgRegistryError, attestation_records, load_registry
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter
from app.policy.profile import Policy

__all__ = ["OverlayError", "apply_registry", "organization_overlay"]

_ACTIVE = "_mv_org_overlay"


class OverlayError(RuntimeError):
    pass


def apply_registry(store: GraphStore, registry_id: str) -> int:
    """Write the registry's attestations for revisions present in the store. Caller owns the (rolled-back) tx."""
    if not store.in_transaction:
        raise OverlayError("organization registry data may only be written inside a rollback-only transaction")
    try:
        reg = load_registry(registry_id)
    except OrgRegistryError as exc:
        raise OverlayError(str(exc)) from None
    present = {r["id"] for r in store.run("MATCH (v:ModelRevision) WHERE v.id IN $ids RETURN v.id AS id",
                                          {"ids": [e.subject for e in reg.entries]})}
    records = attestation_records(reg, present, synthetic=store.corpus() == "synthetic")
    w = GraphWriter(store)
    w.add_evidence(records)
    claims = [c for rec in records for c in foundation_claims(rec.subject_id, [rec])]
    w.add_foundation_claims(claims)
    return len(claims)


def active_registry(store: GraphStore) -> str | None:
    return getattr(store, _ACTIVE, None)


@contextmanager
def overlay_in_transaction(store: GraphStore, policy: Policy) -> Iterator[GraphStore]:
    """Apply `policy`'s registry inside the caller's OWN rollback-only transaction (no-op for registry-free policies)."""
    reg = policy.organization_registry
    if reg is None or active_registry(store) == reg:
        yield store
        return
    apply_registry(store, reg)  # refuses unless a transaction is open
    setattr(store, _ACTIVE, reg)
    try:
        yield store
    finally:
        setattr(store, _ACTIVE, None)


@contextmanager
def organization_overlay(store: GraphStore, policy: Policy) -> Iterator[GraphStore]:
    """Evaluate `policy` with its organization registry applied (rolled back on exit); no-op for other policies."""
    reg = policy.organization_registry
    active = active_registry(store)
    if reg is None:
        if active is not None:
            raise OverlayError(f"policy {policy.id} names no organization registry but registry '{active}' is applied")
        yield store
        return
    if active == reg:
        yield store  # re-entrant: an outer call already applied this registry
        return
    if active is not None or store.in_transaction:
        raise OverlayError("an organization registry cannot be applied inside another transaction")
    if store.read_only:
        raise OverlayError(f"{policy.id} uses organization registry '{reg}', which is applied in a rolled-back "
                           "transaction and needs a writable working copy of the store")
    with store.rollback_only_transaction():
        apply_registry(store, reg)
        setattr(store, _ACTIVE, reg)
        try:
            yield store
        finally:
            setattr(store, _ACTIVE, None)
