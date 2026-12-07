# Claude handoff · public policy resolution

**Release blocker found in source review of `v0.1.0-mvp` / `4e0fd1f`.** The public request bodies and lineage query supply `policy_id` directly to the shared path-capable loader. The loader accepts filesystem references and reads a file before parsing the policy. The HTTP boundary therefore lacks confinement to its configured policy registry. Depending on deployed filesystem contents and parser diagnostics, this can expose information about server-local files or consume server resources. No external host or sensitive file was tested.

- [Public request models and resolver](../../backend/app/api/main.py)
- [Path-capable policy loader](../../backend/app/policy/profile.py)

Please restrict public REST policy selection to exact IDs from the configured registry, including version validation, with no caller-supplied path resolution. Keep filesystem policy support in trusted CLI workflows. Test that invalid selectors are rejected before file I/O across all public entry points. Review the MCP trust boundary separately where exposed to remote clients. Hold public promotion until this is addressed.
