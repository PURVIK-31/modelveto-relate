# Third-party notices

ModelVeto is MIT-licensed (`LICENSE`). It depends on, and in places redistributes, the third-party components below.
Licenses were read on 2026-12-06 from installed package metadata (Python, `backend/uv.lock`) and from the npm
lockfiles (`license` field). Development-only tools (pytest, ruff, Vite, TypeScript, ESLint, Playwright, Tailwind
build plugin, etc.) are not redistributed and are not listed. No GPL/LGPL/AGPL runtime dependency was found.

## Redistributed in this repository
| Component | License | Where | Notes |
|---|---|---|---|
| Relate agent skill bundle v1.5.0 (Neo4j, Inc.) | Apache-2.0 | `.claude/skills/relate/`, `.agents/skills/relate/` | License copy and attribution in each directory (`LICENSE`, `NOTICE.md`) |
| Public Hugging Face Hub metadata (model cards, configs, GGUF header fields) | Each repository's own terms | `data/evidence/`, `data/modelveto.rl`, `data/certificates/` | Pinned field values, short excerpts, URLs and content hashes. License-file texts are withheld (URL + SHA-256 kept). |
| arXiv 2502.02737v1 (SmolLM2 paper) | Authors' arXiv license | `data/evidence/publisher-origin/` | Short verbatim excerpts quoted as evidence, with URL and content hash |

## Python runtime dependencies (backend, Docker image)
| Package | Version | License | Notes |
|---|---|---|---|
| annotated-doc | 0.0.7 | MIT |  |
| annotated-types | 0.8.0 | MIT |  |
| anyio | 4.16.0 | MIT |  |
| attrs | 26.1.0 | MIT |  |
| certifi | 2026.11.20 | MPL-2.0 | MPL-2.0, used unmodified (CA bundle) |
| cffi | 2.1.1 | MIT-0 |  |
| click | 8.5.1 | BSD-3-Clause |  |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause |  |
| fastapi | 0.165.2 | MIT |  |
| h11 | 0.16.0 | MIT |  |
| httpcore | 1.0.9 | BSD-3-Clause |  |
| httpcore2 | 2.18.0 | BSD-3-Clause |  |
| httpx | 0.29.0 | BSD-3-Clause |  |
| httpx2 | 2.18.0 | BSD-3-Clause |  |
| httpx2-jsfetch | 1.0 | NOT INSTALLED | not installed on Linux/Windows (browser/Pyodide platform marker); license not verified |
| idna | 3.21 | BSD-3-Clause |  |
| jsonschema | 4.26.0 | MIT |  |
| jsonschema-specifications | 2025.9.1 | MIT |  |
| mcp | 2.3.0 | MIT |  |
| mcp-types | 2.3.0 | MIT |  |
| opentelemetry-api | 1.46.1 | Apache-2.0 |  |
| pycparser | 3.12 | BSD-3-Clause |  |
| pydantic | 2.14.4 | MIT |  |
| pydantic-core | 2.50.5 | MIT |  |
| pyjwt | 2.15.1 | MIT |  |
| python-multipart | 0.0.34 | Apache-2.0 |  |
| pywin32 | 312 | PSF-2.0 | Windows only; not in the Linux image |
| pyyaml | 6.0.4 | MIT |  |
| referencing | 0.37.0 | MIT |  |
| relate-db | 1.5.0 | Apache-2.0 |  |
| rpds-py | 2026.9.1 | MIT |  |
| sse-starlette | 3.7.1 | BSD-3-Clause |  |
| starlette | 1.10.0 | BSD-3-Clause |  |
| truststore | 0.10.5 | MIT |  |
| typing-extensions | 4.16.0 | PSF-2.0 |  |
| typing-inspection | 0.4.5 | MIT |  |
| uvicorn | 0.55.0 | BSD-3-Clause |  |

The Docker image is based on the official `python:3.12-slim` image (Debian packages under their own licenses)
and copies the `uv` binary (Apache-2.0 OR MIT) from `ghcr.io/astral-sh/uv`.

## Frontend production dependencies (bundled into the static build)
| Package | Version | License |
|---|---|---|
| @fontsource-variable/geist | 5.3.0 | OFL-1.1 (Geist font, © 2024 The Geist Project Authors) |
| @fontsource-variable/geist-mono | 5.3.0 | OFL-1.1 (Geist Mono font, © 2024 The Geist Project Authors) |
| @fontsource-variable/manrope | 5.3.2 | OFL-1.1 (Manrope font, © 2019 The Manrope Project Authors) |
| @relate/relate-wasm | 1.5.0 | Apache-2.0 |
| cytoscape | 3.35.0 | MIT |
| lucide-react | 1.88.0 | ISC |
| react | 19.3.1 | MIT |
| react-dom | 19.3.1 | MIT |
| scheduler | 0.28.0 | MIT |
| three | 0.187.0 | MIT |

The Geist font files are bundled into the static build. Their SIL Open Font License 1.1 texts ship with
the build at `/licenses/Geist-OFL-1.1.txt` and `/licenses/GeistMono-OFL-1.1.txt` (source:
`frontend/public/licenses/`). The fonts are used unmodified.
The optional Three.js landing illustration ships its MIT license at `/licenses/Three-MIT.txt`.
The landing's Manrope display font ships unmodified with `/licenses/Manrope-OFL-1.1.txt`.

The frontend's visual craft rules were adapted in part from unslop by Damir Sokolovsky (@heydamir),
CC BY 4.0, https://github.com/heydamir/unslop (design guidance only; no unslop code is included).

## GGUF reader production dependencies (local ingestion tool)
| Package | Version | License |
|---|---|---|
| @huggingface/gguf | 0.4.6 | MIT |
| @huggingface/tasks | 0.21.61 | MIT |

Full license texts of these packages ship inside each package's distribution (`*.dist-info/licenses`,
`node_modules/<pkg>/LICENSE`). Regenerate this inventory after dependency changes.
