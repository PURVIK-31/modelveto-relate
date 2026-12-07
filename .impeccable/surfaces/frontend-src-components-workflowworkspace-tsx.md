---
version: 1
slug: "frontend-src-components-workflowworkspace-tsx"
primary_target: "frontend/src/components/WorkflowWorkspace.tsx"
related_targets: ["frontend/src/App.tsx"]
---

# Surface brief: ModelVeto investigation workspace

Scope: the single-page React workspace (`frontend/src`). Visitor mode: Operate (judges first, via demo video and hosted preview; reviewers second).
Task: run an audit, understand why, pick a replacement, verify the certificate. Stage-driven: the AUDIT/EXPLAIN/REPLACE/VERIFY navigation switches the main work area, and the current stage's priority content gets most of the screen.
Constraints: three data modes with visible synthetic labeling; honesty caveats stay; API contract unchanged; the Cytoscape graph keeps a keyboard alternative.
User-pinned direction (overrides the roll, 2026-12-06): a simple white background, a little sky blue, a black-to-sky gradient with white stars in the background, good fonts, minimal text, working UX. Finish with an unslop pass (heydamir/unslop).

## Direction contract
THESIS: Lineage under a night sky. A model's ancestry is traced like a constellation, star to star, and the verdict is read off the line. This refuses the old wall of equally weighted dark panels.
OWN-WORLD: A white work surface with ink text (#111827 / #4b5565 / #6b7487) and hairlines at 8%. One night band at the top fades from #05070d through deep navy to sky blue and into white, with static white stars. Sky blue (#0ea5e9; #0369a1 as ink) is used only for the traced path, the selection, focus and the active stage. Semantic BLOCK red, UNKNOWN amber, PASS green, toned. Geist for UI, Geist Mono only for ids, hashes and Cypher. Weights 400-600, sentence case.
STORY: The visitor sees the verdict and the traced path of why, opens the lineage, compares evidence, tries a replacement whose verdict flips, and sees the certificate recomputed.
FIRST VIEWPORT: The night band holds the header (wordmark, the four stages, data source and health). A white subject panel floats where the band fades (target, policy, Run audit). Below it the stage area: on AUDIT, a large verdict, the model name, the traced path chips and the reasons; the evidence inspector sits at the right.
FORM: user-pinned night-sky direction, replacing the rolled Breeding Register (position 6 of 7; seed:07434a3f72060c7d). Signature: the traced path in sky blue, shared by the graph edges and the path chips.
FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
