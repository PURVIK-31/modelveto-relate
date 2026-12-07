# Handoff — Codex — MV-017 copper workspace

- **Branch:** `agent/codex-data`
- **Base:** GitHub `main@fe3933d`
- **Scope:** the tracked `/app` workspace, browser checks and local preview. No hosted deployment.

The workspace shares the landing page’s paper, ink, copper and display typography. The active workflow step and data source are easier to scan. The mobile audit shows the verdict before the model name, and the Explain action sits above the ancestry path and secondary reasons. The graph uses copper for the traced path and retains separate semantic colors for conflicts, gaps and verdicts. The evidence inspector identifies the selected node. The API client and application state behavior are unchanged.

The real-store browser suite checks the visible next action on desktop and phone, including that the mobile verdict precedes the model name. The landing touch harness now waits for fonts and sends a paced drag, which prevents unintended fling during emulation.

From `frontend`, lint, 18 unit tests, the production build, the canonical real-store E2E, browser WASM/UI smoke and the landing browser suite passed. The exact preview at `http://127.0.0.1:62267/app` also ran a real BLOCK audit and opened the lineage graph in Chromium. Its build points to the local loopback API at port 8000, which uses a working copy of the canonical store.
