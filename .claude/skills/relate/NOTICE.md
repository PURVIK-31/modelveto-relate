# Attribution: Relate agent skill bundle

These files are the agent skill bundle of **Relate v1.5.0** by Neo4j, Inc., redistributed under the
Apache License, Version 2.0 (`LICENSE` in this directory). Copyright 2026 Neo4j, Inc.

- Upstream source: https://github.com/relatedb/relate, tag `v1.5.0`, path `surfaces/relate-cli/src/skill/bundle/`.
- Obtained by extracting the bundle embedded in the official Relate v1.5.0 CLI binary (ModelVeto decision D-010).
- Changes: none to the content. The installer replaces the `{{VERSION}}` placeholder in `SKILL.md` with `1.5.0`;
  the other 18 files are byte-identical to upstream (checked 2026-12-06 against the `v1.5.0` tree).
- `LICENSE` is byte-identical to upstream `LICENSE` (git blob `f11041a`). Upstream ships no NOTICE file.
- This file and `LICENSE` were added by ModelVeto; they are not part of the upstream bundle.
