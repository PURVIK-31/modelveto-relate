"""Capture pinned raw card/config/license evidence with explicit missing fields."""

import json
import re

import yaml

from app.contracts.models import EvidenceRecord, EvidenceStatus, SourceKind

from .crawl import Model
from .hub_client import Capture, HubClient, pinned_url
from .records import evidence_record

CARD_FIELDS = ("license", "license_name", "license_link", "base_model", "base_model_relation", "pipeline_tag")
FILE_FIELDS = {
    "README.md": (SourceKind.MODEL_CARD, CARD_FIELDS),
    "config.json": (SourceKind.CONFIG_JSON, ("model_type", "architectures", "_name_or_path")),
    "adapter_config.json": (SourceKind.ADAPTER_CONFIG, ("base_model_name_or_path", "revision", "peft_type")),
}
LICENSE_PATH = re.compile(r"(?:LICENSE|LICENCE|COPYING)(?:\.[a-zA-Z0-9]+)?")
_FRONT_MATTER = re.compile(r"\A---[ \t]*\r?\n(.*?)^---[ \t]*\r?$", re.MULTILINE | re.DOTALL)
_SPDX = re.compile(r"^SPDX-License-Identifier:[ \t]*(\S[^\r\n]*?)[ \t]*\r?$", re.MULTILINE)


class CardLoader(yaml.SafeLoader):
    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise yaml.YAMLError("YAML aliases are unsupported in card evidence")
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        keys = set()
        for key, _ in node.value:
            if not isinstance(key, yaml.ScalarNode) or key.value in keys:
                raise yaml.YAMLError("Duplicate or unsupported model-card key")
            keys.add(key.value)
        return super().construct_mapping(node, deep=deep)


def parse_card(content: bytes) -> dict:
    text = content.decode("utf-8-sig")
    match = _FRONT_MATTER.match(text)
    if not match:
        if text.startswith(("---\n", "---\r\n")):
            raise ValueError("Unclosed model card front matter")
        return {}
    data = yaml.load(match[1], Loader=CardLoader)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise TypeError("Expected a mapping in the model card")
    return data


def _safe_value(value: object) -> bool:
    values = value if isinstance(value, list) else [value]
    if any(not isinstance(item, str) for item in values):
        return False
    try:
        for item in values:
            item.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def source_records(model: Model, capture: Capture, path: str) -> list[EvidenceRecord]:
    source_kind, fields = FILE_FIELDS.get(
        path, (SourceKind.LICENSE_FILE, ("license_file.text", "license_file.spdx_id"))
    )
    parser = {
        SourceKind.MODEL_CARD: "PyYAML.SafeLoader",
        SourceKind.LICENSE_FILE: "utf-8",
    }.get(source_kind, "python-json")
    version = yaml.__version__ if source_kind == SourceKind.MODEL_CARD else "1"
    content = capture.body
    status = EvidenceStatus.OK
    data = {}
    if capture.status != "ok" or content is None:
        status = EvidenceStatus.MISSING if capture.status == "missing" else EvidenceStatus.UNAVAILABLE
    else:
        try:
            if source_kind == SourceKind.MODEL_CARD:
                data = parse_card(content)
            elif source_kind == SourceKind.LICENSE_FILE:
                text = content.decode("utf-8-sig")
                identifiers = list(dict.fromkeys(_SPDX.findall(text)))
                data = {"license_file.text": text}
                if identifiers:
                    # Repeated identical lines are one claim. Distinct identifiers have no implicit operator.
                    data["license_file.spdx_id"] = identifiers[0] if len(identifiers) == 1 else None
            else:
                data = json.loads(content)
            if not isinstance(data, dict):
                raise TypeError("Expected a metadata object")
        except (UnicodeError, ValueError, TypeError, RecursionError, yaml.YAMLError):
            status = EvidenceStatus.UNPARSEABLE
            data = {}

    prefix = {
        SourceKind.MODEL_CARD: "cardData.", SourceKind.ADAPTER_CONFIG: "adapter_config.",
        SourceKind.CONFIG_JSON: "config.",
    }.get(source_kind, "")
    records = []
    for field in fields:
        value = data.get(field)
        field_status = status
        if status == EvidenceStatus.OK:
            if field not in data:
                field_status = EvidenceStatus.MISSING
            elif not _safe_value(value):
                field_status = EvidenceStatus.UNPARSEABLE
                value = None
        records.append(evidence_record(
            source_kind=source_kind, url=capture.url, revision_sha=model.sha,
            subject_id=f"hf:{model.repo}@{model.sha}", field=prefix + field, value=value,
            content=content, bytes_read=len(content) if content is not None else 0,
            retrieved_at=capture.retrieved_at, parser=parser, parser_version=version, status=field_status,
        ))
    return records


def capture_model(client: HubClient, model: Model) -> tuple[list[EvidenceRecord], dict[str, str]]:
    records = []
    statuses = {}
    licenses = sorted(path for path in model.siblings if LICENSE_PATH.fullmatch(path))[:8]
    for path in (*FILE_FIELDS, *(licenses or ["LICENSE"])):
        if path in model.siblings:
            capture = client.file(model.repo, model.sha, path)
        else:
            capture = Capture(pinned_url(model.repo, model.sha, path), model.source.retrieved_at, "missing")
        statuses[path] = capture.status
        records.extend(source_records(model, capture, path))
    for field in CARD_FIELDS:
        value = model.card.get(field)
        present = field in model.card
        api_field = f"cardData.{field}"
        if field == "pipeline_tag":
            value = model.pipeline_tag
            present = value is not None
            api_field = "pipeline_tag"
        records.append(evidence_record(
            source_kind=SourceKind.HUB_API, url=model.source.url, revision_sha=model.sha,
            subject_id=f"hf:{model.repo}@{model.sha}", field=api_field,
            value=value if _safe_value(value) else None, content=model.source.body,
            bytes_read=len(model.source.body or b""), retrieved_at=model.source.retrieved_at,
            parser="python-json", parser_version="1",
            status=EvidenceStatus.OK if _safe_value(value) else (
                EvidenceStatus.UNPARSEABLE if present else EvidenceStatus.MISSING
            ),
        ))
    return records, statuses
