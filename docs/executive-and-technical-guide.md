# Resync — Executive Summary & Engineering Guide

> **Audience**: Engineering Leadership, Security/Platform Managers, Staff Architects, and AI Tooling Engineers  
> **Project Status**: `v0.1.0` (Alpha) — Core MCP Guardrails, Python Ingestion/Codemods, Supply-Chain Checks, and IDE Configurator Working; Semantic/Sandbox/Non-Python Deep Tooling Partially Scaffolded  
> **Codebase Metrics**: Strictly typed (`mypy --strict`, 56 modules), `ruff` clean, zero `torch` core dependency

---

## Part I — For Management & Engineering Leadership

### 1. What Resync Does & The Business Problem It Solves

Modern engineering teams using AI coding assistants (Google Antigravity, Cursor, Claude Code, Copilot/VS Code, Windsurf) face two compounding risks that traditional package managers and dependency bots do not solve:

1. **Supply-Chain Exposure ("Slopsquatting" & Unvetted AI Imports):**  
   AI models predict package names from frozen training snapshots. Peer-reviewed research (*USENIX Security 2025*) measured **19.7%** nonexistent package hallucinations in LLM-generated code (and **4.6–6.1%** even in 2026 frontier models). Attackers routinely pre-register these predictable phantom names on PyPI/npm.
2. **Developer Velocity Drag from API Drift & Upgrade Breakage:**  
   Upstream libraries frequently deprecate, rename, or remove APIs (`transformers` v4→v5, `peft`, PyTorch ecosystem). Bots like Dependabot/Renovate bump version strings in lockfiles, fail CI, and push the debugging burden onto developers. Conversely, blind LLM auto-refactors fail subtle edge cases (~19–35% functional non-equivalence in published benchmarks) while still passing weak test suites.

**Resync addresses both failure modes in one tool** through a **Two-Speed Compatibility Engine**:
- **Speed 1 — Real-Time Prevention Gate (IDE / MCP Server):** Intercepts AI coding agents *before* invalid imports, CVE-flagged dependencies, or deprecated API calls are written to disk (`verify_package`, `check_symbol_exists`, `verify_patch_equivalence`, `explain_change`, `get_compatibility_report`).
- **Speed 2 — Scheduled Correction & Governance (CLI & Review Dashboard):** Scans existing repositories (`resync check`), applies **deterministic AST rewrites** (`resync sync` via `ast-grep`) without LLM cost for unambiguous renames/reorders, validates provenance via PyPI PEP 740 / Sigstore (`resync resolve`), and enforces human-auditable policies (`resync.toml` pins and expiring technical-debt exceptions).

---

### 2. Core Innovation: Why This Architecture Is Sound

| Design Choice | Alternative Rejected | Engineering & Cost Rationale |
|---|---|---|
| **Prevention at Agent Write-Time via MCP** | CI-only bots reacting to broken PRs | Catching a bad import before it is written takes milliseconds vs. minutes/hours of failing CI loops and PR triage. |
| **Deterministic AST Before LLMs** | Prompting frontier cloud LLMs to rewrite everything | Unambiguous `RENAME` and `REORDER` transforms execute with 100% syntactic precision via native Rust `ast-grep` at \$0 marginal token cost. Local LLMs (`llama-server`) are reserved for genuinely semantic shifts. |
| **Zero-`torch` Local Footprint** | Bundling PyTorch + `sentence-transformers` (GBs) | Uses quantized ONNX (`fastembed` + `nomic-embed-text-v1.5-Q`), embedded `LanceDB`, and embedded `Kùzu`, preserving developer GPU VRAM (6–12 GB workstations) and avoiding self-inflicted ML dependency conflicts. |
| **Policy Guardrails in Tool Code (`resync.toml`)** | Relying on AI system prompt instructions | System-prompt rules degrade over long context windows. `[[pin]]` ceilings and `[[exception]]` expiries execute deterministically inside the MCP tools and CLI before network or rewrite logic runs. |
| **Fail-Closed & Verifiable Evidence** | Silent pass on missing DB / self-assessed LLM output | Unseeded databases report `check_unavailable` rather than a fake `ok`; AST patches check `verify_patch_equivalence`; `applied_fix` ledgers prevent positional-reorder oscillation. |

---

### 3. Brutally Honest Readiness Matrix (`v0.1.0` Audit)

Leadership should evaluate adoption based on what is **verified working today** versus what remains **experimental or unbuilt roadmap scope**:

| Capability Area | Current Readiness | What Works Today (Verified) | Honest Limitations / Gaps |
|---|---|---|---|
| **AI Agent MCP Prevention Gate** | ✅ **Ready (Python & Multi-Repo)** | All 5 MCP tools work over `stdio` and `stateless_http`. Caches package checks (`~0.7ms` warm); exact symbol lookup (`~16ms` warm). Multi-workspace `repo_root` override supported. | Cold network PyPI/OSV lookups take `~1.4s` (exceeding the aspirational 200ms p95 budget). Ships with **14 curated `transformers` seed records** out of the box—other Python packages require `resync ingest`. |
| **Automated API Diff Ingestion** | ✅ **Ready (Python only)** | `resync ingest <pkg> <old> <new> --apply` downloads zero-dep source tarballs and diffs public ASTs with `griffe` (`transformers` 4.31→4.32, `peft` 0.10→0.12 verified end-to-end). | **Python only**. Non-Python adapters raise `NotImplementedError` for `extract_api_diff`. Requires `pip` (via interpreter or `PATH`). Name correlation can pick lookalike sibling parameters when new params share substrings. |
| **Deterministic AST Codemods** | ✅ **Ready (Python)** | `ast-grep` rewrites keyword arg renames, classmethod/import symbol renames (preserving multi-import siblings), and positional reorders guarded by `AppliedFix` idempotency in `resync.toml`. | `resync sync` discovers `.py` files only. Aliased imports, star imports, and local variable shadowing are outside syntactic scope (flagged as semantic/residual risk). |
| **Supply-Chain Provenance & Resolve** | ✅ **Ready (Python)** | `resync resolve` wraps `uv pip compile` honoring `resync.toml` pins and validates PEP 740 PyPI Trusted Publishing attestations via `sigstore`. | Provenance attestation checks apply to Python (`uv.lock`/PyPI); other ecosystems check OSV advisories via `verify_package` without Sigstore checks. |
| **Governance & Review Dashboard** | ✅ **Ready** | `resync pin/unpin/exception`, time-bound `expires` enforcement, `resync check/run/sync --explain`, and Starlette Web Dashboard (`/dashboard`) with AST diffs and 1-click decision persistence. | `check_symbol_exists` / Dashboard UI trust breakdowns (`test_suite: 0.90`, `differential: 0.85`) currently use static heuristic weights alongside rule confidence unless live callables are evaluated separately. |
| **IDE & Antigravity Integration** | ✅ **Ready** | 8 editors supported via `resync mcp-config` (`antigravity`, `cursor`, `claude-code`, `vscode`, `zed`, `windsurf`, `claude-desktop`, `opencode`) + 2-tier handshake verification + native `.exe` Windows shim. | Antigravity IDE global config does not pass workspace `cwd` reliably across multi-project switches unless agents pass `repo_root` or workspace `.agents/mcp_config.json` is used. |
| **Polyglot Languages (7 Adapters)** | ⚠️ **Partial (Manifest + OSV)** | Manifest parsing (`Cargo.toml`, `package.json`, `go.mod`, `pom.xml`, `build.gradle.kts`, `conanfile.txt`, `vcpkg.json`) + multi-ecosystem OSV advisory scans work in `resync check`. | **Not feature-parity with Python**: Non-Python `resolve()` stubs return inputs unchanged; `extract_api_diff()` raises `NotImplementedError`; CLI symbol scans skip `.ts`/`.rs`/`.go`/`.java`/`.kt`/`.cpp` files (though `check_symbol_exists` supports `::` namespaces once seeded). |
| **Differential Sandbox & Local LLM** | 🧪 **Experimental / Scaffold** | `verification/differential.py` (`Hypothesis` property-based signature checks), `llm/llama_server.py`, `llm/generator.py`, and `LlamaServerCritic` compile and pass isolated tests. | `sandbox-runtime` (v0.2.0) is **Linux/macOS-only** (unsupported on Windows due to missing Unix `resource` module) and is not yet wired into live MCP calls; Docker+gVisor fallback requires host Docker+`runsc`. `--tier semantic` requires manually downloading `llama-server` + GGUF model weights. |
| **Blast-Radius Impact Map & Graph** | 📐 **Placeholder / Incomplete** | `graph_store.py` (Kùzu) initializes and populates intra-repo Python import edges during `resync seed`. | `src/resync/impact_map/__init__.py` is currently **empty**; `importers_of()` is never queried by CLI/MCP/Dashboard. Horizontal multi-node HTTP deployment & shared cache invalidation (Phase 8) are not yet packaged. |

---

### 4. ROI, Resource Profile & Phased Adoption Strategy

**Zero Marginal Cloud SaaS Cost:** Core embeddings (`fastembed`), vector search (`LanceDB`), graph storage (`Kùzu`), AST rewrites (`ast-grep`), and optional semantic inference (`llama-server`) run **100% locally**—keeping source code private and eliminating recurring token fees for routine compatibility gates.

**Recommended Enterprise Rollout:**
1. **Phase A — Immediate Safe Value (Week 1):**
   - Enable Resync MCP across developer IDEs (`resync mcp-config-auto` + global Antigravity config).
   - Add `resync check --no-provenance` (or full `--provenance` where outbound HTTPS is allowed) to CI / pre-commit for OSV vulnerability checks across all 7 manifest ecosystems and pin-ceiling checks.
2. **Phase B — Python Migration Automation (Weeks 2–4):**
   - Run `resync ingest <critical-internal-or-ml-pkg> <old> <new> --apply` on upgraded dependencies to populate `.resync/knowledge.lancedb`, then review mechanical patches via `resync dashboard` or `resync run --explain`.
   - Enforce `resync.toml` `[[pin]]` and 90-day `[[exception]]` governance in PR reviews.
3. **Phase C — Advanced Automation (Future / Linux Runners):**
   - Deploy shared Streamable HTTP MCP servers with authentication at the reverse-proxy gateway once team concurrency grows, and run sandboxed differential/semantic verification on Linux CI/workstations with `llama-server` + local GPU.

---

## Part II — For Technical Teams & System Architects

### 5. Verified Architecture & Data Flow

```text
AI Coding Agent (Antigravity / Cursor / Claude Code / VS Code)
   │
   ├─► Workspace Skill (.agents/skills/resync/SKILL.md) + MCP Instructions
   │
   ▼ JSON-RPC 2.0 (stdio) or Stateless Streamable HTTP (/mcp)
Resync MCP Gateway (src/resync/server/app.py)
   ├── verify_package(package, ecosystem="pypi", repo_root=None)
   │      └── resync.toml pins ─► PyPI / npm JSON ─► OSV.dev API (cached per TTL)
   ├── check_symbol_exists(fully_qualified_symbol, pinned_version, repo_root=None)
   │      └── resync.toml pins/exceptions ─► Router (. or ::) ─► LanceDB exact + parent fallback ─► PEP 440 check
   ├── verify_patch_equivalence(symbol, old_source, new_source, pinned_version, repo_root=None)
   │      └── ast.parse ─► AST call/keyword/alias validation + unified diff preview (static, execution-free)
   ├── explain_change(target, pinned_version=None, ecosystem=None, repo_root=None)
   │      ├── Free-text / "?" ─► LanceDB Hybrid Search (FastEmbed ONNX + BM25 RRF)
   │      ├── Qualified symbol (a.b / a::b) ─► Manifest/lockfile version inference ─► check_symbol_exists
   │      └── Package name ─► Ecosystem auto-detection ─► verify_package
   └── get_compatibility_report(items, repo_root=None)
          └── Batch explain_change aggregation with decomposed markdown summary
```

### 6. Module Inventory (`src/resync/`)

- **`server/` (`app.py`, `tools.py`, `patch_verification.py`, `dashboard.py`)**: Stateless `MCPServer` (MCP SDK 2.x), tool business logic, Starlette REST API & Review Dashboard (`/dashboard`).
- **`knowledge/` (`schema.py`, `store.py`, `router.py`, `query.py`, `embeddings.py`, `graph_store.py`, `seed_data.py`)**: Pydantic `KnowledgeRecord`, LanceDB vector+FTS hybrid store (`open_existing_table` read guard), `nomic-embed-text-v1.5-Q` FastEmbed ONNX wrapper, polyglot router supporting both `.` and `::` qualifiers, Kùzu `File/IMPORTS` store, and 14 cited `transformers` seed records.
- **`patch/` (`ast_grep_runner.py`, `taxonomy.py`)**: Subprocess `ast-grep` rule engine (`RENAME`, `REORDER`) gated by AST import guards (`_package_is_imported`) and `resync.toml` `AppliedFix` idempotency tracking.
- **`config/` (`schema.py`, `loader.py`)**: `resync.toml` Pydantic schema (`ProjectConfig`, `ConfidenceConfig`, `Pin`, `Exception_`, `AppliedFix`, `Policy`) with PEP 503 package boundary normalization, `expires >= today()` enforcement, and upsert/remove helpers.
- **`verification/` (`tier.py`, `differential.py`, `trust_score.py`, `provenance.py`, `sandbox.py`, `critic.py`)**: Verification tier routing, Hypothesis signature-bind harness (`DeprecationWindowDifferential`, `OracleSignatureCheck`), `TrustScore` builder, real PyPI PEP 740 / Sigstore verification, OS-aware `sandbox-runtime` (v0.2.0) / Docker+gVisor wrapper, and adversarial `LlamaServerCritic`.
- **`llm/` (`llama_server.py`, `generator.py`)**: `llama-server` subprocess lifecycle with deadlocking pipe-drainer protection (`_OutputDrainer`), plus OpenAI-compatible `/v1/chat/completions` patch drafter.
- **`adapters/` (`base.py`, `registry.py`, `python/`, `rust/`, `typescript/`, `go/`, `java/`, `kotlin/`, `c_cpp/`)**: 3-tier plugin engine (`entry-points`, built-in scan, `shutil.which` tool gates), monorepo recursive manifest discovery, Python `uv` resolver & `griffe` static API diff extractor.
- **`cli/` (`main.py`, `scan.py`, `init_wizard.py`, `mcp_config.py`, `mcp_verify.py`)**: 17 Typer commands (`run`, `check`, `explain`, `sync`, `dashboard`, `serve`, `init`, `doctor`, `resolve`, `ingest`, `seed`, `pin`, `unpin`, `exception`, `mcp-config`, `mcp-config-auto`, `mcp-config-list`), Python AST symbol extractor, and multi-IDE JSON configurator + subprocess verifier.
- **`impact_map/` (`__init__.py`, `README.md`)**: Design placeholder (empty module; blast-radius policy clustering deferred pending graph/verification integration).

### 7. Measured Operational Performance (`D:\Resync`, Python 3.13, Windows)

- **MCP Server Stdio Boot + Handshake**: **~2.2 s** (`build_server(include_dashboard=False)` after lazily importing `lancedb` and `fastembed` on demand — down from ~12.1 s cold import that previously risked 15s IDE startup timeouts).
- **Cached `verify_package` (repeat within cache TTL)**: **~0.7 ms** (meets <200ms target).
- **Cold `verify_package` (live PyPI + OSV.dev HTTP roundtrip)**: **~1.45 s** (network bound).
- **Warm `check_symbol_exists` (exact symbol lookup in LanceDB)**: **~16.3 ms** (meets <200ms target).
- **Cold `check_symbol_exists` (initial LanceDB open)**: **~307 ms**.
- **Cold `explain_change` free-text query (initial FastEmbed ONNX model load + LanceDB RRF search)**: **~1.4 s** on first vector call per process.
- **`resync ingest transformers 4.31.0 4.32.0`**: ~2–2.5 min (downloads source tarballs via `pip download --no-deps` and runs full static `griffe` AST diff).

### 8. Google Antigravity IDE & Cross-Client Integration Checklist

1. **Native Executable Launcher**:
   - Windows: Run `.\installer\resync.exe --local --dev` (installs native `.venv\Scripts\resync.exe` trampoline copy to `%USERPROFILE%\.local\bin\resync.exe` without fragile `.cmd` shims).
   - POSIX: Run `./installer/resync.sh --local --dev`.
2. **Global + Workspace Antigravity Setup**:
   - Global host config (`~/.gemini/config/mcp_config.json`): configures `"resync": {"command": "resync", "args": ["serve", "--transport", "stdio"]}`. Always pass `repo_root` when invoking tools across different workspaces if Antigravity does not reset server `cwd`.
   - Workspace config (`.agents/mcp_config.json`) + Workspace Skill (`.agents/skills/resync/SKILL.md`): enables native skill discovery inside Antigravity.
   - Run `resync doctor` to verify binaries (`ast-grep`, `uv`, `resync`), seeded LanceDB records, and host IDE registration.
   - **Important after upgrading Resync**: Restart/refresh the MCP server in Antigravity's *Manage MCP Servers* menu so cached tool schemas (`<appDataDir>\mcp\resync\*.json`) pick up newly added parameters or descriptions.
