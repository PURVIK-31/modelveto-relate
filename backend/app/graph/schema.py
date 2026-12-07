"""Graph schema DDL for Relate 1.5.0 (GRAPH_SCHEMA mv-graph/0.2, invariant I1)."""

from __future__ import annotations

NODE_LABELS: tuple[str, ...] = (
    "StoreMeta",
    "Application",
    "DependencySlot",
    "ModelRepository",
    "ModelRevision",
    "Artifact",
    "SourceEvidence",
    "LicenseClaim",
    "AncestryClaim",
    "FoundationClaim",
    "EvidenceGap",
    "Policy",
    "PolicyRule",
    "DependencyDecision",
)

REL_TYPES: tuple[str, ...] = (
    "HAS_SLOT", "USES", "HAS_REVISION", "HAS_ARTIFACT", "HAS_EVIDENCE", "HAS_CLAIM", "SUPPORTED_BY",
    "DECLARES_PARENT", "DERIVED_FROM", "CONFLICTS_WITH", "HAS_GAP", "HAS_RULE", "EVALUATED", "UNDER_POLICY",
    "CITES", "VIOLATES",
)


def constraint_name(label: str) -> str:
    return f"uniq_{label.lower()}_id"


def constraint_statements() -> list[str]:
    # Labels are engine constants (never user input), so interpolation here is safe.
    return [
        f"CREATE CONSTRAINT {constraint_name(label)} IF NOT EXISTS FOR (n:{label}) REQUIRE n.id IS UNIQUE"
        for label in NODE_LABELS
    ]


def label_for_id(node_id: str) -> str:
    """Map a stable id to its node label (GRAPH_SCHEMA §2). Raises on unknown prefixes."""
    prefix, _, rest = node_id.partition(":")
    if prefix == "hf":
        return "ModelRevision" if "@" in rest else "ModelRepository"
    mapping = {
        "art": "Artifact",
        "ev": "SourceEvidence",
        "lc": "LicenseClaim",
        "ac": "AncestryClaim",
        "fc": "FoundationClaim",
        "gap": "EvidenceGap",
        "app": "Application",
        "slot": "DependencySlot",
        "policy": "Policy",
        "rule": "PolicyRule",
        "dec": "DependencyDecision",
    }
    if prefix not in mapping or not rest:
        raise ValueError(f"unknown id prefix: {node_id!r}")
    return mapping[prefix]
