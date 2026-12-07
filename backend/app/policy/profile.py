"""Policy profile loading and validation (POLICY_SPEC §3). Fails closed on anything unexpected."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from app.contracts.canonical import sha256_hex
from app.contracts.models import ClaimSource
from app.policy.licenses import TABLES

ORG_REGISTRY_ID = r"[a-z0-9][a-z0-9-]{0,62}"  # same pattern as app.evidence.org_registry.ID_PATTERN

__all__ = [
    "AncestryRule",
    "LicenseAllowlistRule",
    "Policy",
    "PolicyError",
    "PolicyRegistry",
    "SlotRequirementsRule",
    "TraversalRule",
    "load_policy",
    "parse_policy",
]

MAX_POLICY_BYTES = 64 * 1024
DEFAULT_POLICY_DIR = Path(__file__).resolve().parents[3] / "data" / "policies"
POLICY_ID = re.compile(r"^policy:[a-z0-9][a-z0-9-]{0,63}@[1-9][0-9]{0,5}$")


class PolicyError(ValueError):
    """Invalid policy (API error code `policy_invalid`)."""


@dataclass(frozen=True)
class LicenseAllowlistRule:
    key: str
    allow: frozenset[str]
    deny: frozenset[str]
    kind: str = "license_allowlist"


@dataclass(frozen=True)
class AncestryRule:
    key: str
    accepted_foundation_sources: frozenset[str]
    # Assertion classes accepted from `publisher_documentation` (POLICY_SPEC §4.3). Empty unless that source is accepted.
    accepted_publisher_assertions: frozenset[str] = frozenset()
    # Organization registry whose (tagged) attestations this policy trusts (D-035). None: untagged attestations only.
    organization_registry: str | None = None
    kind: str = "ancestry_completeness"


@dataclass(frozen=True)
class TraversalRule:
    key: str
    max_depth: int
    max_nodes: int
    kind: str = "traversal_limits"


@dataclass(frozen=True)
class SlotRequirementsRule:
    key: str
    kind: str = "slot_requirements"


Rule = LicenseAllowlistRule | AncestryRule | TraversalRule | SlotRequirementsRule


@dataclass(frozen=True)
class Policy:
    name: str
    version: int
    description: str
    license_normalization: str
    rules: tuple[Rule, ...]
    sha256: str
    source_bytes: bytes = field(repr=False)

    @property
    def id(self) -> str:
        return f"policy:{self.name}@{self.version}"

    def rule_id(self, rule: Rule) -> str:
        return f"rule:{self.name}@{self.version}/{rule.key}"

    def _one(self, kind: type) -> Rule | None:
        return next((r for r in self.rules if isinstance(r, kind)), None)

    @property
    def license_rule(self) -> LicenseAllowlistRule | None:
        return self._one(LicenseAllowlistRule)  # type: ignore[return-value]

    @property
    def ancestry_rule(self) -> AncestryRule | None:
        return self._one(AncestryRule)  # type: ignore[return-value]

    @property
    def traversal_rule(self) -> TraversalRule:
        return self._one(TraversalRule)  # type: ignore[return-value]

    @property
    def slot_rule(self) -> SlotRequirementsRule | None:
        return self._one(SlotRequirementsRule)  # type: ignore[return-value]

    @property
    def organization_registry(self) -> str | None:
        rule = self.ancestry_rule
        return rule.organization_registry if rule else None

    def summary(self) -> dict[str, object]:
        out: dict[str, object] = {"id": self.id, "name": self.name, "version": self.version, "sha256": self.sha256,
                                  "description": self.description}
        rule = self.ancestry_rule
        if rule is not None:  # additive (D-035): what can establish a foundation root, straight from the rule
            out["accepted_foundation_sources"] = sorted(rule.accepted_foundation_sources)
            out["accepted_publisher_assertions"] = sorted(rule.accepted_publisher_assertions)
        if self.organization_registry:  # additive disclosure (D-035); absent for registry-free policies
            from app.evidence.org_registry import OrgRegistryError, load_registry

            try:
                reg = load_registry(self.organization_registry)
                out["organization_registry"] = {k: v for k, v in reg.summary().items() if k != "entries"}
            except OrgRegistryError:
                out["organization_registry"] = {"id": self.organization_registry, "illustrative": None,
                                                "notice": "registry file unavailable"}
        return out


_FOUNDATION_SOURCES = frozenset({"org_attestation", "publisher_documentation"})
# `derivation_declared` contradicts a root and `attested_root` is reserved for organizations: never acceptable here.
_PUBLISHER_ACCEPTABLE = frozenset({"pretraining_declared", "training_mentioned"})
_TOP = {"name", "version", "description", "license_normalization", "rules"}
_RULE_PARAMS = {
    "license_allowlist": {"allow", "deny"},
    "ancestry_completeness": {"accepted_foundation_sources", "accepted_publisher_assertions", "organization_registry"},
    "traversal_limits": {"max_depth", "max_nodes"},
    "slot_requirements": set(),
}


def _str_list(value: object, where: str) -> frozenset[str]:
    if value is None:
        return frozenset()
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise PolicyError(f"{where} must be a list of non-empty strings")
    return frozenset(v.strip().lower() for v in value)


def _int(value: object, where: str, lo: int, hi: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not lo <= value <= hi:
        raise PolicyError(f"{where} must be an integer in {lo}..{hi}")
    return value


def parse_policy(data: bytes) -> Policy:
    if len(data) > MAX_POLICY_BYTES:
        raise PolicyError("policy file too large")
    try:
        doc = yaml.safe_load(data.decode("utf-8"))
    except (UnicodeDecodeError, yaml.YAMLError) as exc:
        raise PolicyError(f"policy is not valid UTF-8 YAML: {exc}") from None
    if not isinstance(doc, dict):
        raise PolicyError("policy must be a mapping")
    unknown = set(doc) - _TOP
    if unknown:
        raise PolicyError(f"unknown policy keys: {sorted(unknown)}")
    name = doc.get("name")
    if not isinstance(name, str) or not name or not all(c.isalnum() or c in "-_." for c in name):
        raise PolicyError("policy name must be a non-empty [A-Za-z0-9-_.] string")
    version = _int(doc.get("version"), "version", 1, 1_000_000)
    norm = doc.get("license_normalization", "default-v1")
    if norm not in TABLES:
        raise PolicyError(f"unknown license_normalization table: {norm!r}")
    raw_rules = doc.get("rules")
    if not isinstance(raw_rules, list) or not raw_rules:
        raise PolicyError("rules must be a non-empty list")

    rules: list[Rule] = []
    keys: set[str] = set()
    kinds: set[str] = set()
    for i, r in enumerate(raw_rules):
        where = f"rules[{i}]"
        if not isinstance(r, dict):
            raise PolicyError(f"{where} must be a mapping")
        key, kind = r.get("key"), r.get("kind")
        if not isinstance(key, str) or not key or not all(c.isalnum() or c in "-_" for c in key):
            raise PolicyError(f"{where}.key must be a non-empty [A-Za-z0-9-_] string")
        if kind not in _RULE_PARAMS:
            raise PolicyError(f"{where}.kind {kind!r} is not a supported rule kind (fail closed)")
        extra = set(r) - {"key", "kind"} - _RULE_PARAMS[kind]
        if extra:
            raise PolicyError(f"{where} has unknown parameters: {sorted(extra)}")
        if key in keys or kind in kinds:
            raise PolicyError(f"{where}: duplicate rule key or kind")
        keys.add(key)
        kinds.add(kind)
        if kind == "license_allowlist":
            allow, deny = _str_list(r.get("allow"), f"{where}.allow"), _str_list(r.get("deny"), f"{where}.deny")
            if allow & deny:
                raise PolicyError(f"{where}: licenses in both allow and deny: {sorted(allow & deny)}")
            rules.append(LicenseAllowlistRule(key, allow, deny))
        elif kind == "ancestry_completeness":
            srcs = _str_list(r.get("accepted_foundation_sources"), f"{where}.accepted_foundation_sources")
            valid = {c.value for c in ClaimSource}
            if srcs - valid:
                raise PolicyError(f"{where}: unknown foundation sources {sorted(srcs - valid)}")
            if srcs - _FOUNDATION_SOURCES:
                raise PolicyError(f"{where}: sources {sorted(srcs - _FOUNDATION_SOURCES)} cannot evidence a foundation "
                                  f"root (supported: {sorted(_FOUNDATION_SOURCES)})")
            pub = "publisher_documentation" in srcs
            if "accepted_publisher_assertions" in r:
                assertions = _str_list(r.get("accepted_publisher_assertions"),
                                       f"{where}.accepted_publisher_assertions")
                if not pub:
                    raise PolicyError(f"{where}: accepted_publisher_assertions requires publisher_documentation in "
                                      "accepted_foundation_sources")
                if not assertions or assertions - _PUBLISHER_ACCEPTABLE:
                    raise PolicyError(f"{where}: accepted_publisher_assertions must be a non-empty subset of "
                                      f"{sorted(_PUBLISHER_ACCEPTABLE)}")
            else:
                assertions = frozenset({"pretraining_declared"}) if pub else frozenset()
            org_reg = r.get("organization_registry")
            if org_reg is not None:
                if not isinstance(org_reg, str) or not re.match(rf"^{ORG_REGISTRY_ID}$", org_reg):
                    raise PolicyError(f"{where}.organization_registry must match {ORG_REGISTRY_ID}")
                if "org_attestation" not in srcs:
                    raise PolicyError(f"{where}: organization_registry requires org_attestation in "
                                      "accepted_foundation_sources")
            rules.append(AncestryRule(key, srcs, assertions, org_reg))
        elif kind == "traversal_limits":
            rules.append(TraversalRule(key, _int(r.get("max_depth"), f"{where}.max_depth", 1, 64),
                                       _int(r.get("max_nodes"), f"{where}.max_nodes", 1, 100_000)))
        else:
            rules.append(SlotRequirementsRule(key))
    if "traversal_limits" not in kinds:
        raise PolicyError("policy must declare a traversal_limits rule (closure must be bounded)")
    desc = doc.get("description", "")
    if not isinstance(desc, str):
        raise PolicyError("description must be a string")
    return Policy(name=name, version=version, description=desc, license_normalization=norm,
                  rules=tuple(rules), sha256=sha256_hex(data), source_bytes=data)


def load_policy(ref: str | Path, policy_dir: Path = DEFAULT_POLICY_DIR) -> Policy:
    """Load by file path, or by id `policy:<name>@<version>` / bare name from `policy_dir`."""
    p = Path(ref)
    if not p.suffix:
        name = str(ref).removeprefix("policy:").split("@", 1)[0]
        if not name or not all(c.isalnum() or c in "-_." for c in name) or ".." in name:
            raise PolicyError(f"invalid policy reference: {ref!r}")
        p = policy_dir / f"{name}.yaml"
    if not p.is_file():
        raise PolicyError(f"policy not found: {ref}")
    policy = parse_policy(_read_capped(p))
    if str(ref).startswith("policy:") and "@" in str(ref) and str(ref) != policy.id:
        raise PolicyError(f"policy file {p.name} is {policy.id}, not {ref}")
    return policy


def _read_capped(path: Path) -> bytes:
    with Path(path).open("rb") as fh:
        data = fh.read(MAX_POLICY_BYTES + 1)
    if len(data) > MAX_POLICY_BYTES:
        raise PolicyError(f"policy exceeds {MAX_POLICY_BYTES} bytes")
    return data


class PolicyRegistry:
    """Exact-id policy selection for network-facing surfaces (REST, MCP).

    Loads the policy files shipped in `policy_dir` once (regular files, size-capped) and selects ONLY by exact id
    `policy:<name>@<version>`. Caller input is never resolved as a path or bare name; filesystem references remain a
    trusted-CLI feature of `load_policy`. Invalid shipped files are skipped (they are never selectable)."""

    def __init__(self, policy_dir: Path = DEFAULT_POLICY_DIR) -> None:
        self._by_id: dict[str, Policy] = {}
        for f in sorted(Path(policy_dir).glob("*.yaml")):
            if f.is_symlink() or not f.is_file():
                continue
            try:
                policy = parse_policy(_read_capped(f))
            except PolicyError:
                continue
            if policy.id in self._by_id:
                raise PolicyError(f"duplicate policy id {policy.id} in {policy_dir}")
            if policy.organization_registry is not None:  # D-035: never selectable without its registry file
                from app.evidence.org_registry import OrgRegistryError, load_registry

                try:
                    load_registry(policy.organization_registry)
                except OrgRegistryError:
                    continue
            self._by_id[policy.id] = policy

    def get(self, ref: object) -> Policy:
        if not isinstance(ref, str) or not POLICY_ID.match(ref):
            raise PolicyError("policy_id must be an exact id policy:<name>@<version> listed by GET /api/policies")
        policy = self._by_id.get(ref)
        if policy is None:
            raise PolicyError(f"unknown policy_id {ref}; available: {sorted(self._by_id)}")
        return policy

    def policies(self) -> list[Policy]:
        return [self._by_id[k] for k in sorted(self._by_id)]
