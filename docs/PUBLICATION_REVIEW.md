# Publication review (current files and Git history)

Reviewed 2026-12-06 by Claude Code (coordinator) before any change of repository visibility. The repository is
**private**; nothing here has been published. History was **not** rewritten.

## Method
- Every blob reachable from any ref (all branches and tags, 56 commits) and the working tree, scanned for: Hugging
  Face / GitHub / OpenAI / Anthropic / AWS / Google / Slack tokens, JWTs, private keys, hard-coded secret
  assignments, Windows user-profile paths, machine-specific workspace paths, home directories, e-mail addresses,
  the owner's name; plus large files, weights, caches and full third-party license texts.
- Scanner: `.tmp/scan/scan_history.py`, not committed. It runs `git rev-list --objects --all` and `git cat-file --batch`
  with the regexes above. Cross-checked with `git grep` across all revisions.

## Result: no secrets
No tokens, keys, credentials or `.env` files in any revision; only `.env.example` files are tracked. No model weights,
crawler caches, virtualenvs or `node_modules`. The largest blob is `data/modelveto.rl` (9.8 MB, two versions).

## Fixed in current files (2026-12-06, no history rewrite)
| Issue | Fix |
|---|---|
| Machine-specific absolute workspace paths in 15 coordination docs (STATE, DECISIONS, OWNERSHIP, onboarding, handoff template, handoffs) | Replaced with `<repo>` and `../worktrees/<name>`, plus a legend in OWNERSHIP.md |
| PowerShell-only commands in `data/evidence/PUBLIC_DEMO.md`, `data/evidence/INTEGRATION_VALIDATION.md`, `docs/EVALUATION.md` | POSIX-shell commands with repo-relative paths. Hashing uses Python, so it works on every OS. |
| Truncated 4 KB excerpt of the Llama 3.2 Community License in `data/evidence/mv007-onellm-v1-records.json` | Text withheld with the canonical-snapshot rule (`parser` + `+text-withheld`, `raw_value` null, evidence ID recomputed). The URL, SHA-256 `0b4284c1…` and byte count are kept. The license requires redistributors of Llama Materials to include it, but grants no clear right to republish the text on its own, so we keep only the reference. |
| Vendored Relate skill bundle had no license copy | Upstream Apache-2.0 `LICENSE` (byte-identical, blob `f11041a`) and `NOTICE.md` attribution (Neo4j, Inc.; upstream tag and path; no content changes) added to both copies |
| No third-party notices | `THIRD_PARTY_NOTICES.md`: Python runtime and npm production dependencies with licenses, plus the redistributed data and skill files. There is no GPL, LGPL or AGPL runtime dependency. `certifi` (MPL-2.0) is used unmodified. |

## Historical issues (still in Git history; require human approval to change)
| ID | Item | Where in history | Risk if made public |
|---|---|---|---|
| H-1 | Windows user-profile path naming the owner's account | `collaboration/STATE.md`, added in `1f3caf6`, removed in `baebd66` (present in 26 commits) | Low: the account name matches the public GitHub handle, but it reveals the local profile layout |
| H-2 | Machine-specific workspace paths | Coordination docs in all 56 commits up to the fix | Low: directory layout only |
| H-3 | 4 KB Llama 3.2 Community License excerpt (Meta) | `data/evidence/mv007-onellm-v1-records.json`, added in `244c7dc`, in 31 commits; withheld in the current file | Low to moderate: third-party license text redistributed without a clear grant |
| H-4 | Commit author e-mail (the owner's Git identity) | Every commit (56) | Public once the repository is public; GitHub accepted the pushes without an e-mail-privacy rejection |

Third-party data kept on purpose: one public Hugging Face `config.json` field captured as evidence contains another
person's build path (`/home/<user>/.cache/...`). It is unmodified public metadata of a public model repository, and the
evidence hash depends on it.

### Options for the owner (none executed)
1. **Keep the history** while the repository stays private (current state).
2. **Publish a clean snapshot**: a new public repository with one squashed commit created from the reviewed current
   tree. Private history, agent branches and the `v0.1.0-mvp` tag stay intact here. *Recommended if the code goes
   public.*
3. **Rewrite this repository's history** (`git filter-repo`) to drop H-1..H-3 and optionally remap H-4. This changes
   every commit ID, breaks the `v0.1.0-mvp` tag and all agent worktrees, and needs a force-push. That requires
   explicit approval and coordinated re-clones by all agents.

For future commits, a GitHub `noreply` address (`git config user.email`) would avoid H-4 going forward.

## Decision (owner, 2026-12-07)
Option 2: the public repository is a **clean snapshot**: one commit of the reviewed tree of private `main`, authored with
a GitHub `noreply` identity. This private repository keeps its full history, agent branches and the `v0.1.0-mvp` tag;
the Render and Vercel deployments stay connected to it. The current tree was re-scanned before publishing (no tokens,
keys, personal e-mail addresses or machine paths; only a `C:\Users\bob` test fixture). `graphify-out/` (a local
development cache) is no longer tracked. AI-coordination files (`AGENTS.md`, `collaboration/`) are published on purpose
as the AI-usage record.
