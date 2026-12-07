"""Capture publisher-documentation foundation-origin evidence from a REVIEWED declaration file (NETWORK, bounded).

The declaration file (`data/evidence/publisher-origin/declarations.yaml`) is a human/agent-reviewed reading of
publisher documents: for an exact revision it lists pinned document URLs, the verbatim excerpts relied on and the
assertion class (POLICY_SPEC §4.3 closed vocabulary). This tool never classifies text itself. It fetches each document
through the bounded fetcher, refuses unless every excerpt occurs verbatim (whitespace-normalized; HTML tags stripped)
and, for an external document, unless the subject's pinned model card cites it. It then emits content-addressed
`publisher_documentation` evidence (and the `model_card` citation record) for the reconciliation to bind.

The output is publisher-DECLARED evidence. It is not an organization attestation and not an independent guarantee of
training provenance; nothing is inferred from an empty `base_model` field.

  uv run python -m app.evidence.publisher --declarations ../data/evidence/publisher-origin/declarations.yaml \
      --out ../data/evidence/publisher-origin/records-2026-12-06.json
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
from datetime import UTC, datetime
from pathlib import Path

import yaml

from app.contracts.ids import new_evidence_record
from app.contracts.models import EvidenceRecord, FoundationAssertion
from app.evidence.fetch import BoundedFetcher, Fetcher
from app.evidence.foundation import CITATION_FIELD, FOUNDATION_FIELD, document_family, pinned_file

__all__ = ["DeclarationError", "capture", "document_text", "excerpt_present"]

PARSER = "publisher-origin-review"
PARSER_VERSION = "1"
_ASSERTIONS = {a.value for a in FoundationAssertion} - {"attested_root"}  # publishers cannot self-attest a root


class DeclarationError(ValueError):
    pass


def document_text(data: bytes) -> str:
    """Text used for excerpt matching: UTF-8, scripts/styles/tags removed, entities unescaped, whitespace collapsed."""
    t = data.decode("utf-8", "replace")
    if re.search(r"<html|<!doctype html", t[:2000], re.IGNORECASE):
        t = re.sub(r"<(script|style)\b.*?</\1>", " ", t, flags=re.IGNORECASE | re.DOTALL)
        t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return re.sub(r"\s+", " ", t).strip()


def excerpt_present(excerpt: str, text: str) -> bool:
    return re.sub(r"\s+", " ", excerpt).strip() in text


def _load(path: Path) -> dict:
    doc = yaml.safe_load(path.read_bytes())
    if not isinstance(doc, dict) or doc.get("format") != "mv-publisher-origin/1":
        raise DeclarationError("declarations must be a mapping with format: mv-publisher-origin/1")
    if not isinstance(doc.get("declarations"), list) or not doc["declarations"]:
        raise DeclarationError("declarations must be a non-empty list")
    return doc


def capture(declarations: Path, fetch: Fetcher, *, retrieved_at: str | None = None) -> list[EvidenceRecord]:
    doc = _load(declarations)
    now = retrieved_at or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    out: dict[str, EvidenceRecord] = {}
    for i, d in enumerate(doc["declarations"]):
        subject = d.get("subject") if isinstance(d, dict) else None
        m = re.match(r"^hf:([A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*)@([0-9a-f]{40})$", subject or "")
        if not m:
            raise DeclarationError(f"declarations[{i}].subject must be hf:<repo>@<sha40>")
        repo, sha = m.groups()
        card_url = f"https://huggingface.co/{repo}/resolve/{sha}/README.md"
        card: bytes | None = None
        for j, entry in enumerate(d.get("documents") or []):
            where = f"declarations[{i}].documents[{j}]"
            url, assertion = entry.get("url"), entry.get("assertion")
            excerpts = entry.get("excerpts")
            if assertion not in _ASSERTIONS:
                raise DeclarationError(f"{where}.assertion must be one of {sorted(_ASSERTIONS)}")
            if not isinstance(excerpts, list) or not excerpts or not all(isinstance(e, str) and 20 <= len(e) <= 600
                                                                          for e in excerpts):
                raise DeclarationError(f"{where}.excerpts must be 1+ verbatim strings of 20..600 characters")
            pf, fam = pinned_file(url or ""), document_family(url or "")
            if pf is None and fam is None:
                raise DeclarationError(f"{where}.url must be a commit-pinned HF file or a versioned arXiv URL")
            status, body = fetch(url)
            if status != 200:
                raise DeclarationError(f"{where}: HTTP {status} for {url}")
            text = document_text(body)
            missing = [e for e in excerpts if not excerpt_present(e, text)]
            if missing:
                raise DeclarationError(f"{where}: excerpt not found verbatim in the fetched document: {missing[0][:80]}")
            if fam is not None:
                cite = entry.get("cited_by_card_as")
                if entry.get("family") != fam or not isinstance(cite, str) or fam.split(":", 1)[1] not in cite:
                    raise DeclarationError(f"{where}: family must be {fam} and cited_by_card_as must contain its id")
                if card is None:
                    cs, card = fetch(card_url)
                    if cs != 200:
                        raise DeclarationError(f"{where}: HTTP {cs} for the subject's pinned card {card_url}")
                if cite not in document_text(card):
                    raise DeclarationError(f"{where}: the subject's pinned card does not cite {cite!r}")
                rec = new_evidence_record(
                    source_kind="model_card", url=card_url, revision_sha=sha, subject_id=subject,
                    field=CITATION_FIELD, raw_value=fam, normalized_value=cite,
                    content_sha256=hashlib.sha256(card).hexdigest(), retrieved_at=now, parser=PARSER,
                    parser_version=PARSER_VERSION, status="ok", bytes_read=len(card), synthetic=False)
                out[rec.id] = rec
            rec = new_evidence_record(
                source_kind="publisher_documentation", url=url, revision_sha=pf[1] if pf else None,
                subject_id=subject, field=FOUNDATION_FIELD, raw_value=" … ".join(e.strip() for e in excerpts)[:4096],
                normalized_value=assertion, content_sha256=hashlib.sha256(body).hexdigest(), retrieved_at=now,
                parser=PARSER, parser_version=PARSER_VERSION, status="ok", bytes_read=len(body), synthetic=False)
            out[rec.id] = rec
    return sorted(out.values(), key=lambda r: r.id)


def main() -> None:  # pragma: no cover - network
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--declarations", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-requests", type=int, default=40,
                    help="request budget for this run (1..200; each pinned HF file costs 2: redirect + CDN)")
    a = ap.parse_args()
    if not 1 <= a.max_requests <= 200:
        ap.error("--max-requests must be in 1..200")
    with BoundedFetcher(max_requests=a.max_requests) as f:
        recs = capture(Path(a.declarations), f)
        stats = {"records": len(recs), "requests": f.requests, "bytes": f.bytes_read}
    Path(a.out).write_text(json.dumps([r.model_dump(mode="json", exclude_none=True) for r in recs], indent=1,
                                      ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(stats))


if __name__ == "__main__":  # pragma: no cover
    main()
