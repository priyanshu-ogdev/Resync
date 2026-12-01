# Resync

<div align="center">

**An AI-native compatibility engine for dependencies, APIs, and the agents that write your code.**

[![Tests](https://img.shields.io/badge/tests-417%20passed-brightgreen.svg)](tests/)
[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue.svg)](pyproject.toml)
[![MCP](https://img.shields.io/badge/MCP-2.0%2B%20Stateless%20Core-blueviolet.svg)](docs/architecture.md#decision-1)
[![Zero-Torch](https://img.shields.io/badge/core-zero--torch%20%7C%20fastembed-orange.svg)](docs/tech-stack.md)
[![Adapters](https://img.shields.io/badge/adapters-7%20languages-teal.svg)](docs/multi-language-adapters.md)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

<br><br>
<a href="https://priyanshu-ogdev.github.io/Resync/">
  <img src="assets/projects/resync.webp" alt="Resync: AI-Native Dependency Compatibility & Real-Time MCP AST Engine" width="840" />
</a>

</div>

---

Resync keeps a codebase's dependencies, lockfiles, and API call sites synchronized with reality — both for code an AI coding agent is about to write (**Speed 1: Real-Time Prevention Gate**) and for code that has already drifted out of date (**Speed 2: Scheduled Correction & Review Dashboard**).

Unlike conventional linters or automated bots that blindly rely on "the tests passed," Resync backs every proposed change with a **deterministic-first AST rewrite layer**, an **explicit verification tier & trust model**, and a **supply-chain provenance gate** (PEP 740 / Sigstore / SLSA).

> **Leadership & Engineering Evaluation (`v0.1.0` Alpha):** See **[`docs/executive-and-technical-guide.md`](docs/executive-and-technical-guide.md)** for the **Executive Brief** (business ROI, honest readiness matrix separating production-ready features from experimental/placeholder subsystems, and phased adoption roadmap) alongside the **Technical Reference** (measured cold/warm latencies and Antigravity setup).

---

## 💡 Why Resync?

Modern software engineering faces two asymmetric failure modes:

1. **Old code rots (Dependency Drift):** Upstream libraries deprecate and remove public APIs. Codebases silently accumulate call sites targeting obsolete signatures that fail immediately upon upgrade.
2. **New code is born broken (AI Slopsquatting & Hallucinations):** LLM coding agents hallucinate non-existent packages and obsolete method signatures at documented rates of **4.6% to 19.7%** (*USENIX Security 2025*). Attackers pre-register these hallucinated package names with malicious payloads, creating acute supply-chain vectors.

Resync bridges both problems with an offline-first, dual-speed compatibility engine:

```
                       ┌────────────────────────────────────────┐
                       │           AI Coding Agents             │
                       │ (Claude Code, Cursor, Antigravity, Zed)│
                       └───────────────────┬────────────────────┘
                                           │
                    MCP Protocol (stdio / Streamable HTTP)
                                           │
                                           ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        Resync MCP Server (server/app.py)                               │
│                         Stateless Core (Spec 2026-07-28)                               │
├────────────────────────────────────────────────────────────────────────────────────────┤
│  ⚡ Speed 1: Real-Time MCP Prevention Gate (~0.7–16ms warm / ~1.4s cold HTTP/ONNX)     │
│     • verify_package: Pin check → PyPI/npm/crates.io existence → versioned OSV check   │
│     • check_symbol_exists: Pin check → Router (. or ::) → LanceDB → PEP 440 filter     │
│     • verify_patch_equivalence: Agent-drafted Python AST validation (non-speculative)  │
│     • explain_change: Symbol/package lookup OR LanceDB hybrid natural-language query   │
│     • get_compatibility_report: Consolidated multi-dependency compatibility report     │
├────────────────────────────────────────────────────────────────────────────────────────┤
│  🔄 Speed 2: Standalone Built-In Engine (Zero MCP / Zero LLM Required)                 │
│     • resync check: Lockfile-scoped OSV scan (uv/Cargo/npm) + Python AST symbol scan   │
│     • resync sync: Mechanical ast-grep sweeps (.py/.rs/.ts/.js) or local llama-server  │
│     • resync explain: Deep-dive into symbol/package/free-text compatibility checks     │
│     • Web Dashboard: Starlette UI (/dashboard) with polyglot AST diffs & pins          │
│     • resync resolve: uv compilation + PEP 740 Sigstore / SLSA provenance gate         │
└───────────────────┬────────────────────────────────────────────────┬───────────────────┘
                    │                                                │
                    ▼                                                ▼
┌────────────────────────────────────────┐       ┌───────────────────────────────────────┐
│     Hybrid Knowledge Store             │       │      Multi-Tier Verification Layer    │
├────────────────────────────────────────┤       ├───────────────────────────────────────┤
│ • LanceDB: Dense Vector + BM25 (RRF)   │       │ • Tier 1: Compile Check (ast.parse)   │
│ • Kùzu: Call/Import Graph Store (Cypher│       │ • Tier 2: Deprecation Window Diff     │
│ • FastEmbed: ONNX Quantized Embeddings │       │ • Tier 3: Oracle Signature Check      │
│ • Zero-Torch in Core Dependency Tree   │       │ • Tier 4: Adversarial LLM Critic      │
└────────────────────────────────────────┘       └───────────────────────────────────────┘
```

---

## 📖 End-to-End Walkthrough

Follow this step-by-step walkthrough to install Resync, diagnose your environment, configure AI coding agents, inspect breaking API shifts, and execute safe AST migrations.

```mermaid
sequenceDiagram
    autonumber
    actor Dev as Developer / Agent
    participant CLI as Resync CLI
    participant Config as resync.toml
    participant MCP as MCP Server
    participant DB as LanceDB + Kùzu
    participant AST as ast-grep (Native)
    participant UI as Review Dashboard

    Dev->>CLI: resync init --yes
    CLI->>Config: Generate configuration & scaffold MCP templates
    CLI->>DB: Seed verified breaking change facts
    Dev->>CLI: resync doctor --fix
    CLI-->>Dev: Environment healthy (11/11 checks OK)

    Note over Dev,MCP: Speed 1: Real-Time Agent Interception (<200ms)
    Dev->>MCP: check_symbol_exists("transformers.PreTrainedModel.from_pretrained")
    MCP->>Config: Check [[pin]] and [[exception]]
    MCP->>DB: Query LanceDB (Hybrid Vector + BM25)
    MCP-->>Dev: Suggested replacement: `token` keyword argument

    Note over Dev,UI: Speed 2: Scheduled Correction & Interactive Review
    Dev->>CLI: resync check --explain
    CLI->>AST: Scan AST call sites across repository
    CLI-->>Dev: Render Rich Explainability Cards & Trust Scores
    Dev->>CLI: resync dashboard
    CLI->>UI: Serve Starlette UI on http://127.0.0.1:8787/dashboard
    UI-->>Dev: Side-by-side AST diff preview
    Dev->>UI: Select [⚡ Sync] or [📌 Pin]
    UI->>AST: Execute mechanical fix & append AppliedFix to resync.toml
```

### Step 1: One-Way Installation

Resync provides standalone native installers that provision Astral `uv`, standalone Python 3.12 (if needed), the native `ast-grep` binary, pre-warms quantized ONNX embeddings, seeds the knowledge store, and links your active AI editors:

#### Windows (Native C Executable)
Run from PowerShell or Command Prompt (or double-click [`installer/resync.exe`](installer/resync.exe)):
```cmd
.\installer\resync.exe
```
*(Runs with zero execution-policy friction; automatically scaffolds `.agents/`, `.cursor/`, `.vscode/`, `.zed/`, and `.mcp.json`).*

#### Linux & macOS (POSIX Shell)
```bash
# One-liner:
curl -fsSL https://raw.githubusercontent.com/priyanshu-ogdev/Resync/main/installer/resync.sh | bash

# Or from cloned repository:
./installer/resync.sh
```

#### Manual Developer Setup
```bash
git clone https://github.com/priyanshu-ogdev/Resync.git
cd Resync
uv sync --extra server --extra cli --group dev --group verify
```

---

### Step 2: Guided Project Initialization (`resync init`)

Run the onboarding wizard in any project repository to generate [`resync.toml`](resync.toml) and scaffold client configs:

```bash
resync init
```
For unattended setups (e.g. CI/CD or devcontainers):
```bash
resync init --yes --seed --scaffold-mcp
```

This creates a declarative [`resync.toml`](resync.toml) defining your version ceilings, legacy freezes, and automation thresholds:

```toml
[project]
mode = "hybrid"               # "realtime" | "scheduled" | "hybrid"
target_profile = "pinned"     # "latest" | "pinned" | "security-only"
agents = ["claude", "cursor", "antigravity", "zed"]

[schedule]
mechanical = "daily"          # Daily sweeps for deterministic RENAME / REORDER
semantic = "weekly"           # Weekly sweeps for complex API refactorings
critical_cve = "instant"      # Immediate alerts on known vulnerability advisories

[confidence]
auto_apply_above = 0.95       # Automated migration threshold
review_required_below = 0.95  # Interactive review required threshold

[[pin]]
package = "transformers"
max_version = "4.35.0"
reason = "v4.36+ deprecates custom attention masks in internal models"

[[exception]]
path = "legacy/nlp_pipeline.py"
reason = "Legacy pipeline scheduled for retirement in Q4"
expires = 2026-12-31          # Mandatory expiration date prevents permanent technical debt
```

---

### Step 3: Diagnostic Health Audit (`resync doctor`)

Verify that your local environment, compilers, native binaries, and database files are fully operational:

```bash
resync doctor --fix
```

`resync doctor` inspects 11 diagnostics across environment, tooling, config, stores, agent links, and live endpoints:
- **Python Runtime:** Python 3.11+ verified.
- **Native Package Manager:** `uv` installed and on `PATH`.
- **AST Parser:** `ast-grep` native binary verified.
- **Configuration Hygiene:** `resync.toml` mode and pins validated.
- **Embedded Vector DB:** LanceDB store checked at `.resync/knowledge.lancedb` (populated via `resync seed` / `resync ingest`).
- **Project Manifest:** Active manifests and lockfiles detected (`pyproject.toml`, `uv.lock`, `Cargo.toml`, `package.json`, etc.).
- **Agent Configurations:** Global & workspace IDE registrations audited (Antigravity, Claude Code, Cursor, VS Code, Zed, Windsurf).
- **Upstream Reachability & Cache:** Live HTTP probes against PyPI, OSV.dev Advisory API, Sigstore TUF, plus local package cache stats.
- **Language Adapters:** All 7 built-in polyglot language adapters auto-discovered via entry-points.

---

### Step 4: Repository Scanning & Explainability Cards (`resync check` & `resync explain`)

Scan any repository's declared dependencies (lockfile-scoped via `uv.lock`, `requirements*.txt`, `Cargo.lock`, `package-lock.json` against PyPI, npm, `crates.io`, and OSV.dev) alongside Python AST call sites (use `--no-provenance` to skip Sigstore bundle verification):

```bash
resync check --explain
```

For any detected issue, Resync renders a syntax-highlighted **Explainability Card**:

```text
╭──────────────────────────── Resync Compatibility Diagnostic ────────────────────────────╮
│ Target: transformers.PreTrainedModel.from_pretrained                                    │
│ Affected File: src/models/encoder.py:42                                                  │
│                                                                                         │
│ Root Cause:                                                                             │
│   The `use_auth_token` parameter was deprecated in transformers v4.32.0 and removed in │
│   v5.0.0. Replaced by the unified `token` parameter.                                    │
│                                                                                         │
│ Decomposed Trust Score: [████████████████████] 1.00                                     │
│   • Syntactic Rule Match:          1.00 (AST taxonomy: RENAME)                          │
│   • Project Test Suite:            Passed (42/42 tests green)                            │
│   • Differential Equivalence:      Verified (Dual-execution invariant)                  │
│   • Upstream Source Citation:      huggingface/transformers#24874                       │
│                                                                                         │
│ Proposed AST Patch:                                                                     │
│   - model = AutoModel.from_pretrained("bert-base", use_auth_token=api_key)              │
│   + model = AutoModel.from_pretrained("bert-base", token=api_key)                       │
│                                                                                         │
│ Remediation Options:                                                                    │
│   [1] [⚡ Sync] Apply mechanical AST fix across all repository call sites                │
│   [2] [🔄 Shift] Migrate call site to alternate abstraction                              │
│   [3] [📌 Pin] Freeze transformers at <=4.31.0 in resync.toml                           │
│   [4] [⏳ Exception] Add temporary bypass for src/models/encoder.py (with expiry)        │
╰─────────────────────────────────────────────────────────────────────────────────────────╯
```

To inspect any symbol on demand:
```bash
resync explain peft.PeftModel.from_pretrained
```

---

### Step 5: Real-Time AI Agent Interception Gate (`resync serve`)

When AI coding agents (Claude Code, Cursor, Antigravity, VS Code, Zed) generate code, they can query Resync's MCP server before committing changes to disk.

Start the server locally (or configure your agent to spawn it automatically over `stdio`):
```bash
# stdio transport (default, zero-latency local IPC):
resync serve

# Streamable HTTP transport (shared team daemon on local network):
resync serve --transport http --port 8787
```

#### 5 Real-Time MCP Tools
All five MCP tools accept an optional `repo_root` argument (so a global host config in `~/.gemini/config/mcp_config.json`, Windsurf, or Claude Desktop can target specific project workspaces cleanly):
1. `verify_package`: Validates that a package exists on PyPI, npm (including scoped fallback), or `crates.io` (plus OSV advisory coverage across maven/go/conan/rubygems/nuget/etc.), scopes OSV.dev checks to an optional target/locked `version`, and emits ecosystem-accurate install commands (`uv add`, `npm install`, `cargo add`, `go get`).
2. `check_symbol_exists`: Verifies whether an imported function, class, method, or namespaced path (`module.Class.method` or `crate::module::symbol`) has been deprecated or removed in the pinned release — failing closed as `check_unavailable` when the knowledge store is unseeded.
3. `verify_patch_equivalence`: Evaluates an agent's drafted Python rewrite against known AST transformation rules (supporting call sites, import aliases, and multi-parameter checks) before committing edits.
4. `explain_change`: Supplies structured migration paths, inferred lockfile/manifest versions, optional `ecosystem` override, decomposed trust signals, and **LanceDB hybrid search for natural-language questions**.
5. `get_compatibility_report`: Evaluates mixed dependencies and symbols across the repository in a single batch report.

#### Auto-Configuring AI Editors & Google Antigravity Sync
Automatically register Resync with all installed AI editors (and unignore team-shared config files inside `.vscode/*`, `.cursor/*`, and `.agents/*` cleanly in `.gitignore`):
```bash
resync mcp-config-auto --all
```
Supported editors: **Google Antigravity** (two-layer sync: global `~/.gemini/config/mcp_config.json` + `~/.gemini/config/skills/resync/SKILL.md`, and workspace `.agents/mcp_config.json` + `.agents/skills/resync/SKILL.md`), **Claude Code**, **Cursor**, **VS Code / Copilot**, **Zed**, **Windsurf**, **Claude Desktop**, and **OpenCode**.

**How Antigravity Synchronization Affects Agentic Work:**
- Running Antigravity in any project (even an external repo like a Rust/TypeScript workspace without `resync init`) exposes all 5 MCP tools scoped to that workspace's `cwd` (plus explicit `repo_root` overrides) along with the synced `SKILL.md` workflow guidance—immediately guarding `verify_package` additions against slopsquatting and OSV CVEs, failing closed (`check_unavailable`) on unseeded symbol stores rather than guessing, and enforcing shared `resync.toml` `[[pin]]` / `[[exception]]` policies across both Antigravity agents and offline CLI commands.
> **Note for Antigravity / Electron Hosts**: On Windows, `installer/resync.exe` installs a native `.exe` trampoline to `%USERPROFILE%\.local\bin\resync.exe` so GUI hosts spawn `resync` directly without shell wrappers. After upgrading a local checkout, refresh/restart the MCP server in Antigravity's *Manage MCP Servers* UI to pick up updated tool schemas.

---

### Step 6: Risk-Tiered Modernization & Patching (`resync sync` & `resync run`)

Execute repository-wide migrations with strict tier separation (works **100% standalone via CLI/Python APIs** without MCP or LLMs for the mechanical tier):

```bash
# Preview mechanical AST fixes across active adapter files (.py, .rs, .ts, .js):
resync sync --tier mechanical

# Apply mechanical AST fixes directly to disk:
resync sync --tier mechanical --apply

# Run unified full workflow (lockfile-aware dep scan + Python AST scan + mechanical sync):
resync run --apply --explain
```

- **Tier 1 (Mechanical):** `RENAME` and `REORDER` rules matching `resync.toml`'s confidence threshold are applied directly via native `ast-grep` rules with zero LLM calls (matching source files by ecosystem across `.py`, `.rs`, `.ts`, `.tsx`, `.js`, and `.jsx`). An external `AppliedFix` ledger in `resync.toml` guarantees that argument swaps are strictly idempotent.
- **Tier 2–4 (Semantic / Experimental):** Complex migrations (`--tier semantic --model <gguf>`) synthesize patches via an external local `llama-server` (`Qwen2.5-Coder` GGUF) and pass through `LlamaServerCritic` + wide-diff guards. Standalone verification modules (`verification/differential.py`, Linux/macOS `sandbox-runtime` / Docker+gVisor wrappers) are tested in isolation and not yet wired into live MCP calls.

---

### Built-In Non-MCP Utilities & Python APIs (No AI Client Required)

Every core Resync diagnostic, knowledge lookup, and deterministic patch engine works offline/standalone without configuring any MCP client:

| Subsystem | Standalone CLI / Built-In Python API | What It Performs Without MCP |
|:---|:---|:---|
| **Adapters & Lockfiles** | `resync check`, `resync.adapters.registry.get_adapters()`, `scan.discover_dependencies()` | Parses manifests (`pyproject.toml`, `Cargo.toml`, `package.json`, `go.mod`, `pom.xml`, `build.gradle*`, `conanfile.txt`) and resolves concrete versions from `uv.lock`, `requirements*.txt`, `Cargo.lock`, and `package-lock.json` for version-scoped OSV.dev advisory filtering (skipping local Cargo `{ path = ... }` crates). |
| **Knowledge Store & Graph** | `resync seed`, `resync ingest`, `resync explain`, `knowledge.store`, `knowledge.query.find_knowledge()`, `knowledge.graph_store` | Generates 768-dim ONNX CPU embeddings via FastEmbed, stores/searches structured `KnowledgeRecord` entries in LanceDB (`exact` + hybrid RRF), and maintains Kùzu Cypher `File/IMPORTS` graphs. |
| **AST Patch Engine** | `resync sync --tier mechanical`, `ast_grep_runner.preview()` / `apply()`, `adapter.structural_patch()` | Executes deterministic `ast-grep` YAML/pattern rules across Python, Rust, TypeScript, Go, Java, Kotlin, and C/C++ files with unified diff output and `AppliedFix` idempotency. |
| **Governance & UI** | `resync pin` / `unpin` / `exception`, `resync dashboard` (`GET /dashboard`, `POST /api/dashboard/decisions/apply`) | Manages version caps and time-bound exceptions in `resync.toml`, displays multi-language AST diffs and trust breakdowns in the browser, and applies fixes or policies in one click. |
| **Resolve & Provenance** | `resync resolve`, `verification.provenance.check_provenance()`, `verification.differential` | Compiles dependencies via `uv pip compile`, checks PEP 740 Sigstore/Rekor wheel provenance, and verifies call signatures/deprecation windows via Hypothesis. |

---

### Step 7: Interactive Review Dashboard (`resync dashboard`)

Launch the web-based Review Dashboard to inspect side-by-side AST unified diffs and execute decisions interactively:

```bash
resync dashboard
```
Opens `http://127.0.0.1:8787/dashboard` in your browser.

- **Unified AST Diff Viewer:** Side-by-side visualization of old vs. proposed code.
- **Trust Score Badges:** Visual breakdown of rule match, test suite pass, and differential equivalence.
- **One-Click Decision Execution:**
  - **[⚡ Sync]:** Apply the AST patch directly to the target file.
  - **[🔄 Shift]:** Mark the API call site for functional migration.
  - **[📌 Pin]:** Freeze the dependency in `resync.toml`.
  - **[⏳ Exception]:** Create a time-bound exception with a mandatory expiration date.

---

### Step 8: Supply-Chain Provenance Gate (`resync resolve`)

Resolve dependency requirement strings using `uv` while cryptographically verifying PEP 740 Sigstore signatures and SLSA attestations:

```bash
resync resolve "transformers>=4.30"
```

Output:
```text
Resolved 3 package(s)
┏━━━━━━━━━━━━━━┳━━━━━━━━━┳━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Package      ┃ Version ┃ Provenance  ┃ Detail                                         ┃
┡━━━━━━━━━━━━━━╇━━━━━━━━━╇━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ transformers │ 4.35.0  │ VERIFIED    │ Sigstore certificate verified (GitHub Actions) │
│ huggingface  │ 0.19.4  │ VERIFIED    │ Sigstore certificate verified (GitHub Actions) │
│ tokenizers   │ 0.15.0  │ NO_ATTEST   │ Upstream release signed via legacy GPG         │
└──────────────┴─────────┴─────────────┴────────────────────────────────────────────────┘
```

---

## 🔌 Integration Walkthrough (Existing Projects, AI IDEs & CI/CD)

### 1. Integrating into Any Existing Project (Standalone, Zero-MCP)

Even without configuring an AI coding assistant, Resync runs as a standalone compatibility gate against any local codebase (Python, Rust, TypeScript/JS, Go, Kotlin, Java, or C/C++):

1. **Non-destructive baseline audit (zero files created in the target repo)**:
   ```bash
   resync doctor /path/to/your-project
   resync check /path/to/your-project --no-provenance --explain
   ```
   - Automatically detects polyglot manifests (`pyproject.toml`, `Cargo.toml`, `package.json`, `go.mod`, etc.), resolves concrete lockfile versions (`uv.lock`, `requirements*.txt`, `Cargo.lock`, `package-lock.json`), skips internal Cargo `{ path = ... }` workspace crates, and flags real advisories + stale Python call sites.
2. **Initialize repository policy & knowledge store**:
   ```bash
   resync init /path/to/your-project --yes
   # Optional: ingest API diffs between specific Python releases into .resync/knowledge.lancedb
   resync ingest transformers 4.31.0 4.32.0 --apply --repo /path/to/your-project
   ```
3. **Triage findings via CLI governance or the Review Dashboard**:
   ```bash
   # Preview or apply deterministic ast-grep fixes (.py, .rs, .ts, .js):
   resync sync /path/to/your-project --tier mechanical --explain
   resync sync /path/to/your-project --tier mechanical --apply

   # Or freeze / exempt specific dependencies or legacy files in resync.toml:
   resync pin tokio --max-version 1.53.1 --reason "defer upgrade" --repo /path/to/your-project
   resync exception src/legacy.py --days 90 --repo /path/to/your-project
   resync dashboard /path/to/your-project
   ```
4. **Automate in CI / GitHub Actions**:
   ```yaml
   - name: Run Resync Compatibility Gate
     run: resync check . --no-provenance --explain
   ```

### 2. Integrating with Google Antigravity, Cursor, Claude Code, VS Code & Zed

1. **One-command auto-configuration**:
   ```bash
   # Global + workspace config & skills for detected editors (add --all to scaffold all team templates):
   resync mcp-config-auto --repo /path/to/your-project
   ```
   - **Google Antigravity Two-Layer Sync**: Registers `"resync"` in `~/.gemini/config/mcp_config.json` (and `.agents/mcp_config.json`) **plus** copies behavioral workflow instructions (`SKILL.md`) into `~/.gemini/config/skills/resync/SKILL.md` and `.agents/skills/resync/SKILL.md` (automatically unignoring `.agents/skills/resync/SKILL.md` in `.gitignore` if `.agents/` is ignored).
   - **Multi-workspace targeting**: When running as a global stdio server, Antigravity inherits each workspace's root as `cwd`, and all 5 MCP tools accept an optional `repo_root` argument to query across repositories cleanly. In uninitialized repositories, package/CVE verification (`verify_package`, `get_compatibility_report`) works immediately while symbol checks fail closed (`check_unavailable`) until `resync seed` runs.
   - **Verify protocol & skill sync**: Run `python tools/verify_install.py` (confirms binaries, zero-torch hygiene, IDE config/skill paths, and a live `stdio` MCP handshake). After upgrading Resync, restart/reload the server inside Antigravity's *Manage MCP Servers* panel so cached tool schemas update.

### 3. Clean Uninstallation & Removal

To remove Resync's local MCP integration and temporary stores cleanly:
1. Remove `"resync"` from `"mcpServers"` in `~/.gemini/config/mcp_config.json` (and delete `~/.gemini/config/skills/resync/`) or project `.mcp.json` / `.agents/` / `.cursor/` / `.vscode/` / `.zed/` files.
2. Delete the local launcher binary (`~/.local/bin/resync.exe` on Windows or `~/.local/bin/resync` / `uv tool uninstall resync-mcp` on POSIX) after closing IDE hosts.
3. Run `python tools/clean.py --include-data` inside a checkout to purge `.resync/`, test caches, and bytecode.

---

## 🛠️ CLI Command Reference

Resync exposes a unified, scriptable CLI built with Typer and Rich:

| Command | Description | Example |
|:---|:---|:---|
| `resync run` | Unified execution of dependency check, static AST scan, and modernization. | `resync run --explain --apply` |
| `resync check` | Static scan of repository dependencies & AST call sites with trust scoring. | `resync check --explain` |
| `resync explain` | Deep-dive explanation of specific symbol/package with 4-tier trust score. | `resync explain transformers.Trainer` |
| `resync sync` | Execute mechanical or semantic patch modernization sweeps. | `resync sync --tier mechanical --apply` |
| `resync dashboard` | Launch the interactive Starlette Review Dashboard in your browser. | `resync dashboard --port 8787` |
| `resync serve` | Launch the live MCP server over stdio or Streamable HTTP. | `resync serve --transport stdio` |
| `resync init` | Guided interactive setup wizard; writes `resync.toml` and seeds stores. | `resync init --yes` |
| `resync doctor` | Diagnostics across 11 checks with interactive `--fix` repair. | `resync doctor --fix` |
| `resync resolve` | Resolve dependencies with uv and verify PEP 740 supply-chain provenance. | `resync resolve "transformers>=4.30"` |
| `resync ingest` | Ingest breaking API changes between package versions via static AST diffing. | `resync ingest transformers 4.31.0 4.32.0` |
| `resync seed` | Seed LanceDB & Kùzu with built-in verified breaking change records. | `resync seed --force` |
| `resync pin` | Pin a package or symbol prefix in `resync.toml` to freeze upgrades/rewrites. | `resync pin torch --max-version 2.5.0` |
| `resync unpin` | Remove a `[[pin]]` entry from `resync.toml` to re-enable checks. | `resync unpin torch` |
| `resync exception` | Record a time-bound `[[exception]]` with mandatory expiry in `resync.toml`. | `resync exception src/legacy.py --days 90` |
| `resync mcp-config` | Configure specific AI coding agent MCP client settings. | `resync mcp-config cursor` |
| `resync mcp-config-auto` | Auto-detect and configure all installed AI editors in the project. | `resync mcp-config-auto --all` |
| `resync mcp-config-list` | Display the registry of all supported AI clients and schema details. | `resync mcp-config-list` |

---

## 🌐 Polyglot Multi-Language Architecture (7 Adapters)

Resync discovers 7 built-in language adapters via dynamic entry-points (`resync.adapters`). **Manifest discovery and OSV.dev advisory scans operate across all 7 ecosystems**, while deep API diffing (`griffe`), `uv` lock resolution, PEP 740 provenance, and CLI AST symbol scanning currently target **Python**:

| Language | Ecosystem | Manifests, Lockfiles & OSV Dep Scan | Resolver / API Diff / CLI AST Scan | `ast-grep` (`sync`/Dashboard) |
|:---|:---|:---|:---|:---|
| **Python** | PyPI | **Built** (`pyproject.toml`, `uv.lock`, `requirements*`, `setup.py/cfg`) | **Built** (`uv` / `griffe` / `scan.py`) | **Built** (`--lang python`) |
| **Rust** | crates.io | **Built** (`Cargo.toml`, `Cargo.lock` OSV + `crates.io` check, path-crate skip) | Stub / `NotImplementedError` (`::` MCP lookups supported) | **Built** (`--lang rust`) |
| **TypeScript / JS** | npm | **Built** (`package.json`, `package-lock.json` OSV + npm check) | Stub / `NotImplementedError` | **Built** (`--lang ts/tsx/js`) |
| **Go** | Go Modules | **Built** (`go.mod`) | Stub / `NotImplementedError` | Wrapper (`--lang go`) |
| **Kotlin** | Maven / Gradle | **Built** (`build.gradle*`, `libs.versions.toml`, `pom.xml`) | Stub / `NotImplementedError` | Wrapper (`--lang kotlin`) |
| **Java** | Maven / Gradle | **Built** (`pom.xml`) | Stub / `NotImplementedError` | Wrapper (`--lang java`) |
| **C / C++** | Conan / vcpkg | **Built** (`conanfile.txt`, `vcpkg.json`) | Stub / `NotImplementedError` | Wrapper (`--lang c/cpp`) |

See [`docs/multi-language-adapters.md`](docs/multi-language-adapters.md) for the full per-capability matrix and third-party adapter contract.

---

## 🧪 Testing & Verification Rigor

Resync adheres to the strict standard that **every claim is backed by real execution against real tools**:

```bash
# Run full unit and integration test suites
uv run pytest tests/unit -q
uv run pytest tests/integration -q

# Format & typecheck
uv run ruff check .
uv run ruff format --check .
uv run mypy src/

# Run installation verification script
uv run python tools/verify_install.py
```

- **417 Automated Tests** (304 unit tests including Hypothesis property checks, 113 integration tests including live network `pip`/`griffe`/PyPI/Sigstore/resolver tests).
- Real subprocess tests exercising `ast-grep`, `uv`, `griffe`, and live MCP client handshakes (`stdio` & Streamable HTTP).
- Real embedded databases (`LanceDB` vector index and `Kùzu` Cypher graph) verified in integration tests.
- **Real-World Empirical Validation** across `goprivate` (Android Kotlin/Java/NDK), `HacktT` (Python/TS/Rust monorepo), and `CognitAI` (Rust Cargo workspace + TypeScript extension), plus live Antigravity synchronization logs in [`docs/verification-report.md`](docs/verification-report.md).

---

## 📚 Documentation Sitemap

Resync maintains a role-structured documentation suite for **leadership/management** and **technical teams**:

- **[`docs/executive-and-technical-guide.md`](docs/executive-and-technical-guide.md)** — **Executive Brief & Engineering Reference** (readiness matrix, ROI, caveats, measured latencies, Antigravity IDE integration).
- **[`docs/README.md`](docs/README.md)** — Master documentation index and navigation sitemap.
- **[`docs/PRD.md`](docs/PRD.md)** — Product Requirements Document: problem statement, personas, and verified scope boundaries.
- **[`docs/architecture.md`](docs/architecture.md)** — Core architectural blueprint: dual speeds, hybrid retrieval, signature taxonomy, Architectural Decisions (1–6), research foundations, competitive landscape, testing pyramid, and release strategy.
- **[`docs/workflow.md`](docs/workflow.md)** — Complete operational lifecycle and interaction surfaces (CLI explainability cards, PR comments, and the Starlette Review Dashboard).
- **[`docs/multi-language-adapters.md`](docs/multi-language-adapters.md)** — Polyglot adapter architecture, exact capability matrix, and manifest detection rules across 7 languages.
- **[`docs/tech-stack.md`](docs/tech-stack.md)** — Technical choices, zero-torch architecture, Kùzu graph index, and dependency hygiene rationale.
- **[`docs/verification-report.md`](docs/verification-report.md)** — Empirical verification report across `goprivate`, `HacktT`, and live IDE/Antigravity audit runs.
- **[`docs/implementation-plan.md`](docs/implementation-plan.md)** — Phased engineering roadmap history across Phases 0–9.
- **[`AGENTS.md`](AGENTS.md)** — Instructions and behavioral guidelines for AI coding agents contributing to Resync.
- **[`tools/README.md`](tools/README.md)** — Detailed guide to internal developer utilities, diagnostics, and build tools.

---

## 📄 License

Resync is distributed under the terms of the [MIT License](LICENSE).
