"""Evidence field conventions: which (source_kind, field) pairs are claims (single source of truth).

Used by reconciliation (MV-007) to build claims from evidence, by the certificate verifier to re-derive the claims a
bundle's evidence requires, and by the native replay. Field names match what ingestion (Codex, MV-005/006) emits:
pinned README front matter (`model_card`: `license`, `base_model`, `base_model_relation`), Hub API card data
(`hub_api`: `cardData.license`, `cardData.base_model`, …), adapter config, GGUF header (`general.license`,
`general.base_model.N.repo_url`), and organization attestations (`foundation_root`).

A license FILE's text is kept as evidence only: ModelVeto does not legally interpret license text, so it never
becomes a LicenseClaim. Declarations are claims made by a source, never verified facts.
"""

from __future__ import annotations

import json
import re

import yaml

from app.contracts.models import ClaimSource, EvidenceRecord

__all__ = [
    "FOUNDATION_FIELDS",
    "LICENSE_FIELDS",
    "base_model_source",
    "is_ancestry_source",
    "is_base_model_field",
    "license_source",
    "parse_base_models",
    "parse_relation",
]

_LICENSE: dict[tuple[str, str], ClaimSource] = {
    ("model_card", "license"): ClaimSource.MODEL_CARD,
    ("model_card", "cardData.license"): ClaimSource.MODEL_CARD,
    ("hub_api", "cardData.license"): ClaimSource.HUB_API,
    ("gguf_header", "general.license"): ClaimSource.GGUF_HEADER,
}
_BASE: dict[tuple[str, str], ClaimSource] = {
    ("model_card", "base_model"): ClaimSource.MODEL_CARD,
    ("model_card", "cardData.base_model"): ClaimSource.MODEL_CARD,
    ("hub_api", "cardData.base_model"): ClaimSource.HUB_API,
    ("adapter_config", "base_model_name_or_path"): ClaimSource.ADAPTER_CONFIG,
    ("adapter_config", "adapter_config.base_model_name_or_path"): ClaimSource.ADAPTER_CONFIG,
}
_GGUF_BASE = re.compile(r"^general\.base_model\.(\d+)\.repo_url$")
_RELATION_FIELDS = {("model_card", "base_model_relation"), ("model_card", "cardData.base_model_relation"),
                    ("hub_api", "cardData.base_model_relation")}
LICENSE_FIELDS = frozenset(field for _, field in _LICENSE)  # field names any source may use for a license claim
FOUNDATION_FIELDS = frozenset({"foundation_root"})
_HF_URL = re.compile(r"^https://huggingface\.co/([A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*)/?$")
_REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}/[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")  # ASCII, as graph ids
_RELATIONS = {"finetune", "adapter", "merge", "quantized"}


def _kind(rec: EvidenceRecord) -> str:
    return rec.source_kind.value


def license_source(rec: EvidenceRecord) -> ClaimSource | None:
    return _LICENSE.get((_kind(rec), rec.field))


def base_model_source(rec: EvidenceRecord) -> tuple[ClaimSource, int | None] | None:
    """(claim source, GGUF ordinal) when the record declares base models; else None."""
    src = _BASE.get((_kind(rec), rec.field))
    if src is not None:
        return src, None
    m = _GGUF_BASE.match(rec.field) if _kind(rec) == "gguf_header" else None
    return (ClaimSource.GGUF_HEADER, int(m.group(1))) if m else None


def is_base_model_field(field: str) -> bool:
    """True for any field name that declares base models in some source (structured card, adapter, GGUF header)."""
    return field in {f for _, f in _BASE} or _GGUF_BASE.match(field) is not None


def is_ancestry_source(rec: EvidenceRecord) -> bool:
    """Sources whose unavailability makes declared ancestry/licensing unknowable (README and Hub card data)."""
    return _kind(rec) in ("model_card", "hub_api")


def parse_relation(rec: EvidenceRecord) -> str | None:
    if (_kind(rec), rec.field) not in _RELATION_FIELDS or not rec.raw_value:
        return None
    value = rec.raw_value.strip().lower()
    return value if value in _RELATIONS else None


def parse_base_models(raw: str | None) -> list[str]:
    """Repo ids declared by a base-model value: scalar, JSON/YAML flow list, or HF URL. Never raises."""
    if not raw:
        return []
    value: object = raw
    if raw.lstrip().startswith("["):
        try:
            value = json.loads(raw)
        except ValueError:
            try:
                value = yaml.safe_load(raw)
            except yaml.YAMLError:
                return []
    items = value if isinstance(value, list) else [value]
    out = []
    for item in items:
        if not isinstance(item, str):
            continue
        s = item.strip()
        m = _HF_URL.match(s)
        if m:
            s = m.group(1)
        if _REPO.match(s):
            out.append(s)
    return sorted(set(out))
