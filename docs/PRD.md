# Product Requirements Document — Resync

This document is the *what and why*. `docs/architecture.md` is the *how*. If
the two ever disagree, that's a bug in one of them — flag it, don't quietly pick one.

## Problem statement

Two failure modes motivate this project, detailed in full with citations in `docs/architecture.md#the-problem`:

1. **Old code rots.** Libraries deprecate and remove APIs; codebases accumulate calls into functions no
   longer present in the pinned version. Flagship example: `peft`/`bitsandbytes`/`transformers`/`torch`
   version incompatibilities — one of the most common failure classes in ML development.
2. **New code is born broken.** AI coding agents hallucinate package names and deprecated API calls at
   measured, documented rates (research term: "slopsquatting" — see `docs/architecture.md` for citations).

No existing tool treats these as the same problem and fixes both directions — see
`docs/architecture.md#6-prior-art--competitive-landscape` for what was reviewed and rejected as insufficient.

## Target users

- **Individual developers on an ML/AI Python stack** who hit dependency-version breakage regularly — the
  flagship demo persona.
- **Teams running AI coding agents** (Claude Code, OpenCode, Google Antigravity) against a shared codebase,
  who want agent-authored code checked against the actual pinned lockfile before it lands, not after.
- **Maintainers of brownfield repos** with accumulated deprecation debt who want it triaged and fixed with
  evidence, not just flagged.

Explicitly not the target for v0.1.0: a **hosted, multi-tenant** SaaS deployment serving many unrelated organizations from one shared instance with billing and
tenant isolation. That's a different property from **horizontal scaling of one team's own self-hosted
deployment** (Phase 8, `docs/architecture.md#horizontal-scaling`), which *is* in scope — running multiple replicas of
one team's server behind a load balancer for that team's own throughput and reliability needs, with no
customer-isolation or billing concerns, is a natural consequence of the stateless MCP architecture
(`docs/architecture.md#decision-1-single-mcp-server-with-transport-duality`) already chosen.

Note on multi-language support: While initial planning scoped v0.1.0 to Python, a **3-tier plugin adapter framework** spanning 7 languages (**Python**, **Rust**, **TypeScript**, **Kotlin**, **Java**, **Go**, **C/C++**) has been added in `src/resync/adapters/`. Today, **Python** is feature-complete across manifest parsing, `uv` lock resolution, `griffe` API diffing, `ast-grep` scanning/patching, and PEP 740 provenance; the 6 non-Python adapters currently implement **manifest parsing, OSV dependency checks, compiler warning regexes (Go/Java/Kotlin/C++), and `ast-grep` rule wrappers** while `resolve()` pass-throughs, `extract_api_diff()`, and non-Python CLI symbol extraction remain unimplemented (`NotImplementedError` / roadmap). See [`multi-language-adapters.md`](multi-language-adapters.md) for the exact per-capability matrix.

## Goals and success criteria

| Goal | How it's measured | Status |
|---|---|---|
| Real-time prevention: block an agent from writing a known-bad import/call | MCP gate integration test against a live agent session | **Met** — Five MCP tools (`verify_package`, `check_symbol_exists`, `verify_patch_equivalence`, `explain_change`, `get_compatibility_report`) are built and verified over stdio and Streamable HTTP (stateless core 2026-07-28); optional `repo_root` supports global Antigravity/IDE configs; companion Skill at `skills/resync/SKILL.md` + `.agents/skills/resync/SKILL.md`; 8 client formats configured via `resync mcp-config` |
| Scheduled correction: detect and fix drift in an existing repo | End-to-end fixture test (detect → retrieve → patch → verify) | **Met for Python** — Real end-to-end loop (`extract` → `store` → `taxonomy` → `ast-grep`) proven in `tests/integration/test_full_loop.py` using real `pip download`, `griffe`, and `ast-grep`, plus `resync check` and `resync sync --tier mechanical`. `--tier semantic` wiring is built/tested against mocked HTTP & subprocesses (requires external `llama-server` + GGUF model to run live) |
| Mechanical fixes never touch the LLM | `patch/taxonomy.py` classification + `patch/ast_grep_runner.py` | **Met**, for Python RENAME and REORDER. REORDER's unattended-scheduling gap is closed by the applied-already ledger (`config.schema.AppliedFix`, `ast_grep_runner.apply(..., repo_root=...)`) |
| No fix ships without evidence of correctness | Differential/property-based equivalence layer | **Modules built; live gating partial** — `verification/` implements `COMPILE_CHECK`, `DEPRECATION_WINDOW_DIFFERENTIAL` (Hypothesis), `ORACLE_SIGNATURE_CHECK`, and `LlamaServerCritic`. In live MCP/Dashboard surfaces, `trust_breakdown` mixes `record.confidence` with fixed UI heuristics (`test_suite=0.90`, `differential=0.85`), and `sandbox-runtime` (v0.2.0) is Linux/macOS-only (unwired into MCP tool calls) |
| Knowledge base contains only verified facts, never fabricated ones | `knowledge/seed_data.py`'s discipline + automated AST diffing | **Met (methodology); small default seed set** — 14 curated `transformers` seed records, plus live `resync ingest` backed by `griffe` (`extract_api_diff.py`, Python only) extracting real breaking changes (`transformers`, `peft`). Built-in seed set remains below the ~30–50 multi-library target |
| Polyglot multi-directory monorepo support | Auto-discovery across multi-language manifests | **Partial (Manifest & OSV ready; AST scan Python-only)** — 7 adapters auto-discover monorepo manifests and run OSV dependency checks (`goprivate`, `HacktT`). Non-Python AST symbol scanning (`cli/scan.py`), `resolve()`, and `extract_api_diff()` remain Python-only |
| Horizontal scaling with no architectural redesign | Multiple MCP server instances behind a load balancer, measured latency under concurrent load | **Stateless core built; ops remaining** — 100-concurrent tool calls verified stateless in `test_load_multi_instance.py`. Container images, external cache invalidation, and distributed store sharing remain Phase 8 work |
| Shipped and installable | Clean installation + `doctor` diagnostics | **Built** — Standalone C Windows installer (`installer/resync.exe`), POSIX shell installer (`installer/resync.sh`), and `pyproject.toml` distribution |

## Requirements

### Functional
- FR1: Given a package and a pinned version, verify whether a symbol exists and is not deprecated
  (`server/tools.py::check_symbol_exists` — **built and tested** with real LanceDB lookups, PEP 440 version specifier evaluation, and multi-record matching in Phase 4).
- FR2: Given a known API change, classify it as mechanical, semantic, or requiring escalation
  (`patch/taxonomy.py` — **built and tested**).
- FR3: Apply a mechanical fix without an LLM call and without corrupting unrelated code
  (`patch/ast_grep_runner.py` — **built and tested**, including regression coverage for a real data-loss bug
  found and fixed during implementation).
- FR4: Persist a project's pins, exceptions, and sync-vs-shift policy decisions across runs (`resync.toml`,
  `config/schema.py` + `config/loader.py` — **built and tested**).
- FR5: Retrieve the correct knowledge record for a query via the cheapest sufficient path (`knowledge/router.py`
  + `knowledge/query.py` — **built and tested**).
- FR6: Verify a proposed patch's correctness at a tier appropriate to its risk, not just "the tests passed"
  (`verification/tier.py` + `verification/differential.py` + `verification/trust_score.py` + `verification/critic.py`
  — **built and tested across all four tiers**).

### Non-functional
- NFR1: The real-time gate should return before the calling agent's next token — target p95 < 200ms
  (`docs/architecture.md#7-testing-strategy--quality-pyramid`). **Warm vs. cold reality**: cached `verify_package` returns in ~0.7ms and warm `check_symbol_exists` in ~16ms; cold LanceDB opens (~307ms), cold FastEmbed vector inference (~1.4s), and uncached live PyPI/OSV HTTP lookups (~1.45s) exceed 200ms.
- NFR2: Runs locally without mandatory cloud API calls or PyTorch bloat (`docs/tech-stack.md`). **Verified for core & embeddings** — zero `torch` dependency in core/server; `llama-server` GGUF inference has not yet been benchmarked end-to-end against live GPU weights.
- NFR3: Every dependency choice is checked for current maintenance health (`Vela-Engineering/kuzu` fork decision).
- NFR4: The server scales horizontally without shared in-process state (MCP 2026-07-28 stateless core). Request concurrency verified in tests (`test_load_multi_instance.py`); multi-node containers and shared cache TTL invalidation remain Phase 8 work.

## Explicit scope boundaries (not oversights)

Documented in place rather than only here, so a reader hits the caveat exactly where the relevant code is:
- Aliased imports, star imports, and bare module-attribute access are not handled mechanically by `patch/ast_grep_runner.py`, and the namesake-collision import guard cannot detect local variable shadowing.
- Non-Python adapters implement manifest parsing, OSV dependency checking, and `ast-grep` rule wrappers, but `extract_api_diff()`, non-Python `resolve()`, and non-Python CLI AST symbol extraction (`cli/scan.py`, `cli/sync`) are **not yet implemented** (Python AST scanning and `griffe` diffing are verified end-to-end on real packages like `transformers` and `peft`).
- `adapters/python/extract_api_diff.py`'s rename correlation is a `difflib` name-similarity heuristic with a 0.15 margin guard that misses semantically-related renames with unrelated spellings (falling back safely to `REMOVED_NO_REPLACEMENT`) and can mis-correlate lookalike newly added parameters (`peft`'s `gather_params_ctx` regression fixture).
- `verification/`'s differential/oracle tiers verify call-compatibility and argument-forwarding equivalence, not deep numerical equivalence of ML model outputs. `sandbox-runtime` (v0.2.0) supports Linux/macOS only (`SandboxUnavailableError` on Windows due to Unix `resource`), Docker+gVisor fallback has not run against a live container host, and live `run_in_sandbox` isolation is not yet wired into MCP tool calls or `differential.py`.
- `src/resync/impact_map/` (`__init__.py` empty) and `graph_store.importers_of()` queries are architectural scaffolding not yet wired into live workflows.

## Open questions

- Should the real-time gate's registry/advisory lookups be cached, and for how long, given package-yank
  events need to invalidate a cache quickly? Not yet decided — relevant once Phase 4 is built.
- ~~Does the differential-equivalence layer's property-based test generation need per-type strategies beyond
  what Hypothesis infers automatically for common signatures?~~ **Answered, by building and testing it**: yes,
  two things beyond bare `st.from_type` inference were needed — a fixed-corpus fallback for parameters with
  no usable annotation (`Any`/missing), and resolving annotations via `typing.get_type_hints` rather than
  reading them straight off `inspect.signature`, since the latter leaves them as unevaluated strings under
  `from __future__ import annotations` (a real bug this project's own test suite caught on first run — see
  `docs/implementation-plan.md`'s Phase 3 entry).

## Related documents

`docs/architecture.md` (complete system design, architectural decisions, research foundations, and competitive analysis), `docs/workflow.md` (runtime flow & UI design), `docs/implementation-plan.md`
(phased build status), `docs/tech-stack.md`, `docs/multi-language-adapters.md`, and `docs/verification-report.md`.
