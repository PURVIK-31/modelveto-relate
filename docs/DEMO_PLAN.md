# Demo Plan and Submission Checklist

Status: PLAN. All numbers shown in the demo must come from actual runs.

## 1. Narrative (90–120 s)
| Time | Beat | Shows |
|---|---|---|
| 0–15 s | A coding agent proposes a real model for a slot of a (labeled synthetic) multi-model app | MCP `audit_model` call |
| 15–40 s | Graph reveals a pinned upstream policy conflict or evidence gap; card vs header vs license evidence side by side | Lineage graph, evidence inspector, BLOCK/UNKNOWN reason with path |
| 40–65 s | Compare candidate alternatives against slot constraints | `find_replacements`, ranking, requirement checks |
| 65–90 s | Simulate swap in a native Relate transaction; show rollback verified; export bundle; replay offline (no LLM, no network) | Before/during/after state, `modelveto verify` exit 0, tampered bundle rejected |
| 90–120 s | Persistent `data/modelveto.rl`, `relate info`, repo, reproducible commands | Terminal |

Fallback if no card-vs-header contradiction exists in the real corpus: lead with a verified multi-hop ancestry
policy finding and honest gaps (FEASIBILITY gate). Never stage a fabricated finding.

## 2. Judge replay path (target)
```
git clone <repo> && cd modelveto
cd backend && uv sync && uv run pytest -q
uv run modelveto audit-project ../data/fixtures/<demo-manifest>.yaml --policy strict-permissive --json
uv run modelveto verify ../data/certificates/<bundle>
relate info --database ../data/modelveto.rl --json
relate --database ../data/modelveto.rl --read-only "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n"
```
(Commands become final only after MV-015/MV-022 implement and test them.)

## 3. Submission checklist
- [ ] Eligibility and rules re-read on relate.devpost.com/rules (contest period, disclosures).
- [ ] Name availability check for "ModelVeto".
- [ ] Public GitHub repo (human approval to publish), topics `relate`, `relate-neo4j-hackathon`.
- [ ] README: use case, single-file Relate storage, why it matters, graph model, setup/run, data location,
      pinned versions, test/verify commands, evidence provenance, limitations.
- [ ] `data/modelveto.rl` generated from real ingestion and committed; `relate info` output in README.
- [ ] Clean-clone verification on a fresh directory (and ideally a second OS).
- [ ] Demo video ≤ 2 min + working link if hosted; screenshots.
- [ ] AI/tool disclosure (`docs/AI_USAGE.md`), third-party libraries and licenses listed.
- [ ] No secrets in repo/history; no restricted content redistributed.
- [ ] Relate logo/mascot unmodified.
- [ ] Submitted on Devpost by Dec 11 evening IST (hard deadline Dec 12 07:30 IST).
