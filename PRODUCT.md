# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Primary: Relate by Neo4j Hackathon 2026 judges, who see the web UI in a demo video of about 2 minutes and may click through the hosted preview. They need the AUDIT → EXPLAIN → REPLACE → VERIFY story to be obvious within seconds.
Secondary: developers and reviewers who audit a proposed AI model dependency against their organization's policy before adopting it. Coding agents and CI use the same services through MCP and CLI, not this UI.

## Product Purpose
ModelVeto is a proof-carrying AI model dependency firewall. For a proposed model (or an application's model slot) it reconciles revision-pinned evidence (Hugging Face model cards, GGUF headers, license and ancestry declarations), traverses multi-hop ancestry in a Relate graph, and returns a deterministic PASS / BLOCK / UNKNOWN verdict with cited reasons, evidence and gaps. It ranks replacements, simulates the swap inside a native Relate transaction that is always rolled back, and exports a certificate that is re-verified offline. Success: a viewer understands why a model that looks fine was blocked, sees a compliant replacement, and sees the decision verified independently.

## Positioning
Tagline: "Trust the lineage, not the label." The verdict follows the evidence through transitive ancestry instead of trusting a model's own license tag, preserves contradictions and gaps rather than resolving them silently, and backs every decision with a certificate that is replayed offline without an LLM or network.

## Operating Context
- Workflow is fixed: AUDIT → EXPLAIN → REPLACE → VERIFY.
- Three data modes: Live API (FastAPI + native Relate), Real Evidence + Browser WASM (captured real evidence, Cypher in a Web Worker; no verdicts), Synthetic Fixture (labeled illustrative scenarios).
- Hosted preview: Vercel frontend + Render API on a free tier (cold starts, rate limits, 429/503 possible).
- Canonical real demo: app:demo-local-assistant, where OneLLM-Doey is BLOCKed through its meta-llama ancestor and SmolLM2-135M is the replacement.

## Capabilities and Constraints
- React 19 + TypeScript + Vite + Tailwind 4 + Cytoscape + lucide-react (`frontend/`).
- API contract is shared (`docs/API_CONTRACT.md`) and does not change for UI work.
- Terms are fixed: PASS / BLOCK / UNKNOWN, INFO severity, VERIFIED, EvidenceGap, DERIVED_FROM, CONFLICTS_WITH, HAS_GAP, slot, revision, policy profile.

## Brand Commitments
- Name ModelVeto; tagline "Trust the lineage, not the label."
- Relate logo and mascot, if used, must stay unmodified (hackathon rules).

## Evidence on Hand
- Real pinned evidence and verdicts in `data/` and `frontend/src/data/realEvidenceCases.ts`. Synthetic scenarios in `frontend/src/fixtures/syntheticWorkspace.ts`, which must be labeled synthetic wherever they are shown.
- No testimonials, users, benchmarks or adoption figures exist. Never invent any.

## Product Principles
1. Never fabricate a verdict. Where no authoritative verdict exists, say so plainly.
2. Show the evidence behind every claim: the rule, the records, the gaps, the path.
3. Keep the honesty caveats visible: not legal advice; publisher-declared is not independently verified; a metadata mismatch is a policy finding, not proof of wrongdoing.
4. Synthetic is always labeled synthetic.
5. One clear story (audit, explain, replace, verify) beats a wall of panels.

## Accessibility & Inclusion
Keyboard access to every graph node (a non-canvas alternative is required); verdicts never conveyed by color alone; WCAG AA contrast.
