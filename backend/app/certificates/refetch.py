"""Optional pinned-source refetch for certificate bundles (NETWORK; CERTIFICATE_SPEC §1.2 mode `refetch`).

Bounded re-read of the sources behind a bundle's evidence, compared per source kind:
- pinned files (`model_card`, `license_file`, `config_json`, `adapter_config`, `publisher_documentation` on HF):
  sha256 of the live bytes == recorded `content_sha256`; publisher documents also re-check the quoted excerpt;
- external versioned publisher documents (arXiv `<id>v<N>`): same byte-hash comparison and excerpt check;
- `hub_api`: the live Hub API record for the pinned revision reports the same commit and the same field value
  (the response body itself carries volatile counters, so its hash is not compared);
- `gguf_header`: the header is re-read through the guarded Node bridge (HTTP 206 Range reads, byte caps) and the
  recorded field value and canonical excerpt hash are compared. At most `max_gguf` artifacts per run.
Records without a content hash, `org_attestation`, synthetic and text-withheld license records are `skipped`.

Refetch strengthens what offline verification cannot show (that the bundle's evidence matches the pinned public
sources today). It still does not authenticate the bundle producer, and sources that were never captured cannot be
discovered by re-reading the ones that were.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Callable

from app.contracts.models import EvidenceRecord
from app.evidence.fetch import BoundedFetcher, Fetcher, FetchError
from app.evidence.foundation import document_family, pinned_file
from app.evidence.publisher import document_text, excerpt_present

__all__ = ["refetch_records"]

_FILE_KINDS = {"model_card", "license_file", "config_json", "adapter_config", "publisher_documentation"}


def _hub_value(data: dict, field: str) -> object:
    cur: object = data
    for part in field.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def _as_raw(value: object) -> str | None:
    if value is None or isinstance(value, bool):
        return None
    return value if isinstance(value, str) else str(value) if isinstance(value, int) else \
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def refetch_records(records: list[EvidenceRecord], *, fetcher: Fetcher | None = None,
                    gguf_reader: Callable[[str], object] | None = None, max_gguf: int = 4,
                    ) -> tuple[dict[str, int], list[str]]:
    """Return ({checked, matched, mismatched, unavailable, skipped, ...}, problem messages for mismatches)."""
    if fetcher is None:
        with BoundedFetcher(max_requests=300) as f:
            return refetch_records(records, fetcher=f, gguf_reader=gguf_reader, max_gguf=max_gguf)
    tally: Counter = Counter()
    problems: list[str] = []
    bodies: dict[str, tuple[int, bytes] | None] = {}

    def get(url: str) -> tuple[int, bytes] | None:
        if url not in bodies:
            try:
                bodies[url] = fetcher(url)
            except FetchError:
                bodies[url] = None
        return bodies[url]

    def result(ok: bool | None, rec: EvidenceRecord, what: str) -> None:
        if ok is None:
            tally["unavailable"] += 1
            return
        tally["checked"] += 1
        tally["matched" if ok else "mismatched"] += 1
        if not ok:
            problems.append(f"{rec.id} ({rec.source_kind.value} {rec.field}): {what}")

    gguf: dict[str, list[EvidenceRecord]] = {}
    for rec in sorted(records, key=lambda r: r.id):
        kind = rec.source_kind.value
        if rec.synthetic or kind == "org_attestation" or rec.parser.endswith("+text-withheld"):
            tally["skipped"] += 1
        elif kind == "gguf_header":
            gguf.setdefault(rec.url, []).append(rec)
        elif kind == "hub_api":
            got = get(rec.url if "/revision/" in rec.url else f"{rec.url}/revision/{rec.revision_sha}")
            if got is None or got[0] != 200:
                result(None, rec, "")
                continue
            try:
                data = json.loads(got[1])
            except ValueError:
                result(False, rec, "live Hub API response is not JSON")
                continue
            live = _as_raw(_hub_value(data, rec.field)) if rec.field != "sha" else data.get("sha")
            same_commit = data.get("sha") == rec.revision_sha
            result(same_commit and (rec.raw_value is None or live == rec.raw_value), rec,
                   f"live commit {data.get('sha')} value {str(live)[:60]!r} != recorded {str(rec.raw_value)[:60]!r}")
        elif kind in _FILE_KINDS and rec.content_sha256 and (pinned_file(rec.url) or document_family(rec.url)):
            got = get(rec.url)
            if got is None or got[0] != 200:
                result(None, rec, "")
                continue
            digest = hashlib.sha256(got[1]).hexdigest()
            ok = digest == rec.content_sha256
            if ok and kind == "publisher_documentation" and rec.raw_value:
                text = document_text(got[1])
                ok = all(excerpt_present(e, text) for e in rec.raw_value.split(" … "))
            result(ok, rec, f"live sha256 {digest[:16]}… != recorded {rec.content_sha256[:16]}… or excerpt missing")
        else:
            tally["skipped"] += 1

    for i, (url, recs) in enumerate(sorted(gguf.items())):
        if i >= max_gguf:
            tally["skipped"] += len(recs)
            continue
        if gguf_reader is None:
            from app.ingestion.gguf_bridge import read_gguf_header as gguf_reader  # Codex bridge (guarded)
        live = gguf_reader(url)
        if getattr(live, "status", None) is None or live.status.value != "ok":
            tally["unavailable"] += len(recs)
            continue
        from app.ingestion.gguf_bridge import gguf_evidence  # same canonical excerpt hashing as capture

        live_by_field = {r.field: r for r in gguf_evidence(live)}
        for rec in recs:
            cur = live_by_field.get(rec.field)
            if cur is None or rec.content_sha256 is None:
                tally["skipped"] += 1
                continue
            result(cur.content_sha256 == rec.content_sha256 and cur.raw_value == rec.raw_value, rec,
                   f"live header value {str(cur.raw_value)[:60]!r} differs from recorded {str(rec.raw_value)[:60]!r}")
    tally["requests"] = getattr(fetcher, "requests", 0)
    return dict(sorted(tally.items())), problems
