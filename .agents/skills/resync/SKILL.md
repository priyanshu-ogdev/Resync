---
name: resync
description: Use before writing an import, adding a dependency, or calling a library function whose behavior
  might have changed since the model's training data. Calls Resync's MCP tools to verify a package exists, is
  not advisory-flagged, and that a called symbol exists in the project's pinned version, before committing to
  the code.
---

# Resync

Before writing any new import or dependency addition, call `verify_package` with the package name,
ecosystem (`pypi`, `npm`, `crates`, `go`, `maven`, `conan`), and optional locked/target `version`. Before calling a function from an existing dependency, call
`check_symbol_exists` with the fully-qualified symbol name (`module.Class.method` or `crate::module::symbol`) and the version pinned in the project's lockfile.
When running Resync as a global MCP server (e.g. Antigravity's `~/.gemini/config/mcp_config.json`, Claude Desktop,
or Windsurf), pass optional `repo_root` so pin policies and `.resync/knowledge.lancedb` resolve against the active workspace.

If a local knowledge store has not been seeded yet, symbol checks fail closed as `check_unavailable` rather
than returning a false-positive `ok` — run `resync seed` (or `resync ingest <pkg> <old_ver> <new_ver> --apply` for Python packages via Griffe) first.

If either check flags an issue, do not write the broken code. Resync returns structured outputs:
1. `explanation`: Root-cause summary and recorded migration rule details.
2. `trust_breakdown`: Decomposed signal summary across Rule Match, Test Suite heuristic/flag, Differential Equivalence, and Source Citations.
3. `options`: Four standardized remediation actions for the user or agent:
   - **[⚡ Sync]**: Rewrite the call site using the verified replacement or run `resync sync --apply` (mechanical RENAME/REORDER rules meeting `resync.toml`'s confidence threshold).
   - **[🔄 Shift]**: Suggest alternative library, migration path (`resync explain <target>`), or semantic rewrite.
   - **[📌 Pin]**: Freeze the current version via `resync pin <target>` (persisted in `resync.toml`, reversible via `resync unpin <target>`).
   - **[⏳ Exception]**: Record a time-bound exemption via `resync exception <target>` in `resync.toml`.
4. `markdown_display`: Pre-formatted Markdown badge and card. Include this directly when reporting an API change or dependency status.

To inspect root causes in depth, query by free-text question, or check a whole dependency set, use `explain_change` (accepts symbol names, package names, or natural-language compatibility questions, plus optional `pinned_version`, `ecosystem`, and `repo_root`) or `get_compatibility_report` (for batch sweeps).

After drafting a rewrite or modernization of a Python call site affected by a known `RENAME` change, call
`verify_patch_equivalence` with `fully_qualified_symbol`, `old_source`, `new_source`, and `pinned_version` (plus optional `repo_root`).
This runs an execution-free static AST check against the knowledge store rather than relying on self-assessment.

If a call touches a symbol or package declared in the project's `resync.toml` under `[[pin]]` or active `[[exception]]`, treat
that as a hard stop, not a suggestion: do not rewrite pinned or frozen code without explicit user instruction.
