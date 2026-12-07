"""Versioned license normalization tables referenced by policies (`license_normalization: default-v1`).

Normalization is deliberately conservative: an exact alias match after trimming/lower-casing is `recognized`;
SPDX-style compound expressions (OR / AND / WITH / parentheses) are `unsupported_expression`; everything else
(including the Hub's generic `other` / `unknown`) is `unrecognized`. No fuzzy matching.
Changing a table's contents requires a new table version (policies hash the table name, not its contents).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

__all__ = ["TABLES", "NormalizedLicense", "normalize_license"]

_DEFAULT_V1: dict[str, str] = {
    # permissive
    "apache-2.0": "apache-2.0", "apache 2.0": "apache-2.0", "apache2": "apache-2.0", "apache-2": "apache-2.0",
    "apache license 2.0": "apache-2.0", "apache license, version 2.0": "apache-2.0",
    "mit": "mit", "mit license": "mit",
    "bsd-3-clause": "bsd-3-clause", "bsd-2-clause": "bsd-2-clause", "bsd": "bsd",
    "isc": "isc", "unlicense": "unlicense", "cc0-1.0": "cc0-1.0", "zlib": "zlib",
    "mpl-2.0": "mpl-2.0", "cc-by-4.0": "cc-by-4.0", "cc-by-sa-4.0": "cc-by-sa-4.0",
    "gpl-3.0": "gpl-3.0", "lgpl-3.0": "lgpl-3.0", "agpl-3.0": "agpl-3.0", "afl-3.0": "afl-3.0",
    # non-commercial / restricted / model-specific (Hub license keys)
    "cc-by-nc-4.0": "cc-by-nc-4.0", "cc-by-nc-sa-4.0": "cc-by-nc-sa-4.0", "cc-by-nc-nd-4.0": "cc-by-nc-nd-4.0",
    "llama2": "llama2", "llama3": "llama3", "llama3.1": "llama3.1", "llama3.2": "llama3.2",
    "llama3.3": "llama3.3", "llama4": "llama4", "gemma": "gemma",
    "openrail": "openrail", "openrail++": "openrail++", "creativeml-openrail-m": "creativeml-openrail-m",
    "bigscience-openrail-m": "bigscience-openrail-m", "bigscience-bloom-rail-1.0": "bigscience-bloom-rail-1.0",
    "deepfloyd-if-license": "deepfloyd-if-license", "apple-ascl": "apple-ascl",
}

TABLES: dict[str, dict[str, str]] = {"default-v1": _DEFAULT_V1}

_EXPR = re.compile(r"\s(or|and|with)\s|[()]", re.IGNORECASE)
_MAX_LEN = 256


@dataclass(frozen=True)
class NormalizedLicense:
    key: str | None
    status: Literal["recognized", "unsupported_expression", "unrecognized"]


def normalize_license(raw: str | None, table: str = "default-v1") -> NormalizedLicense:
    if table not in TABLES:
        raise KeyError(f"unknown license normalization table: {table}")
    if raw is None:
        return NormalizedLicense(None, "unrecognized")
    s = " ".join(raw.strip().split()).lower()
    if not s or len(s) > _MAX_LEN:
        return NormalizedLicense(None, "unrecognized")
    if _EXPR.search(s):
        return NormalizedLicense(None, "unsupported_expression")
    key = TABLES[table].get(s)
    return NormalizedLicense(key, "recognized") if key else NormalizedLicense(None, "unrecognized")
