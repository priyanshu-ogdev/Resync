"""Builds Resync's MCP server and wires verification tools and the patch-equivalence checker
up as real, callable MCP Tools.

Per docs/architecture.md#decision-1: one server binary, "local" vs. "server-based" is a transport
choice (stdio for a single developer, Streamable HTTP for a shared team deployment) on the same tool
implementations — not two separate designs. Built against `mcp>=2.0`, the SDK's stateless-core rewrite: the
old `mcp.server.fastmcp.FastMCP` class was renamed to `mcp.server.mcpserver.MCPServer` (confirmed against
this environment's actually-installed `mcp` package, not assumed from the `mcp>=1.0` pin that was still in
pyproject.toml — the exact gap that pin's own comment flagged and this pass now closes for real).

`repo_root` is resolved once, at server construction, rather than threaded through every MCP call: per
Decision 1 (docs/architecture.md#decision-1), the stdio transport is "a single trusted local caller" for
one developer's own checkout, so there is exactly one repo to check per running server process — an agent starts
`resync serve` from (or is pointed at) the repo it's working in, not a different one per tool call. This is a real,
load-bearing design choice, not an oversight: if multiple concurrent repos-per-process are ever needed (e.g. a future
shared HTTP deployment serving several repos), `repo_root` would need to move onto the MCP request/session instead —
flagged here rather than silently baked in as if it were the only possible design.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from resync.server.patch_verification import PatchVerificationResult, verify_patch_equivalence
from resync.server.tools import (
    VerificationResult,
    check_symbol_exists,
    explain_change,
    get_compatibility_report,
    verify_package,
)

_REPO_ROOT_ENV_VAR = "RESYNC_REPO_ROOT"


def resolve_repo_root(explicit: Path | None = None) -> Path:
    """The repo this server instance checks. Priority: an explicit path (e.g. `resync serve --repo`), then
    the `RESYNC_REPO_ROOT` environment variable (for process managers/MCP client configs that set env vars
    rather than CLI args), then the current working directory the server was launched from — the common
    case for an agent that just ran `resync serve` inside the repo it's editing.

    Deliberately does *not* walk up looking for a `.git` directory: `config.loader.load()` already treats
    `repo_root / "resync.toml"` as optional (a missing file just means defaults), so over-searching upward
    risks silently attaching to the wrong repo if the server happens to be started from a subdirectory. Any
    of the three explicit sources above is an intentional signal; walking up is a guess.
    """
    if explicit is not None:
        return explicit.resolve()
    env_value = os.environ.get(_REPO_ROOT_ENV_VAR)
    if env_value:
        return Path(env_value).resolve()
    return Path.cwd().resolve()


def _effective_repo_root(repo_root: str | None, default_root: Path) -> Path:
    return Path(repo_root).expanduser().resolve() if repo_root else default_root


def build_server(repo_root: Path | None = None, *, include_dashboard: bool = True) -> MCPServer:
    """Construct the MCPServer with the real-time gate tools registered
    (verify_package, check_symbol_exists, verify_patch_equivalence, explain_change, get_compatibility_report)
    and optionally attach the HTTP review dashboard endpoints.

    `repo_root` here is already-resolved (see `resolve_repo_root`); individual tool calls may also
    supply an optional `repo_root` override so a global MCP server (e.g. Antigravity, Cursor, or
    Claude Desktop across multiple workspaces) can still check the caller's active project.
    """
    resolved_root = repo_root if repo_root is not None else resolve_repo_root()
    server = MCPServer(
        name="resync",
        version="0.1.0",
        instructions=(
            "Call verify_package before adding a new import or dependency, and check_symbol_exists before "
            "calling a function from an existing dependency, to catch deprecated/removed/renamed APIs and "
            "known advisories before they land in code. Use explain_change to inspect root causes and options. "
            "When running as a global MCP server, pass repo_root to target a specific workspace. "
            "See docs/architecture.md#decision-3-deterministic-first-patching."
        ),
    )

    @server.tool(
        name="verify_package",
        description=(
            "Check whether a package is safe to add as a new dependency: confirms it exists on the "
            "registry (PyPI, npm, crates.io) and has no known security advisories for the target version "
            "(or latest if omitted), honoring resync.toml pins/exceptions first. Pass optional repo_root "
            "when running a global server across multiple projects."
        ),
    )
    def _verify_package(
        package: str,
        ecosystem: str = "pypi",
        version: str | None = None,
        repo_root: str | None = None,
    ) -> VerificationResult:
        return verify_package(package, ecosystem, _effective_repo_root(repo_root, resolved_root), version=version)

    @server.tool(
        name="check_symbol_exists",
        description=(
            "Check whether a fully-qualified symbol (module.Class.method or crate::module::symbol) has a "
            "known deprecation, removal, or rename affecting the given pinned version, honoring resync.toml "
            "pins/exceptions. Pass optional repo_root when running a global server across multiple projects."
        ),
    )
    def _check_symbol_exists(
        fully_qualified_symbol: str, pinned_version: str, repo_root: str | None = None
    ) -> VerificationResult:
        return check_symbol_exists(
            fully_qualified_symbol, pinned_version, _effective_repo_root(repo_root, resolved_root)
        )

    @server.tool(
        name="verify_patch_equivalence",
        description=(
            "After drafting your own rewrite of a call site affected by a known API change (using your own "
            "model — this tool does not draft anything itself), hand both the original and rewritten source "
            "here for a real, deterministic check against resync's knowledge store, rather than relying on "
            "your own self-assessment. Static checks only in this version — see the tool's own module "
            "docstring (server/patch_verification.py) for exactly what is and isn't verified. "
            "Pass optional repo_root when running a global server across multiple projects."
        ),
    )
    def _verify_patch_equivalence(
        fully_qualified_symbol: str,
        old_source: str,
        new_source: str,
        pinned_version: str,
        repo_root: str | None = None,
    ) -> PatchVerificationResult:
        return verify_patch_equivalence(
            fully_qualified_symbol,
            old_source,
            new_source,
            pinned_version,
            _effective_repo_root(repo_root, resolved_root),
        )

    @server.tool(
        name="explain_change",
        description=(
            "Provide deep explainability, root cause analysis, trust score breakdown, and remediation options "
            "([Sync], [Shift], [Pin], [Exception]) for a symbol, package, or natural-language compatibility question. "
            "Automatically resolves pinned versions from project manifests when pinned_version is omitted. "
            "Pass optional ecosystem or repo_root when needed."
        ),
    )
    def _explain_change(
        target: str,
        pinned_version: str | None = None,
        ecosystem: str | None = None,
        repo_root: str | None = None,
    ) -> dict[str, Any]:
        return explain_change(
            target,
            _effective_repo_root(repo_root, resolved_root),
            pinned_version=pinned_version,
            ecosystem=ecosystem,
        )

    @server.tool(
        name="get_compatibility_report",
        description=(
            "Generate a batch compatibility and explainability report across multiple dependencies or symbols, "
            "including decomposed trust scores, actionable options, and rich markdown formatting. "
            "Pass optional repo_root when running a global server across multiple projects."
        ),
    )
    def _get_compatibility_report(items: list[str], repo_root: str | None = None) -> dict[str, Any]:
        return get_compatibility_report(items, _effective_repo_root(repo_root, resolved_root))

    # Attach interactive web dashboard and REST API routes for HTTP transport
    if include_dashboard:
        from resync.server.dashboard import attach_dashboard

        attach_dashboard(server, resolved_root)

    return server


def run(transport: str = "stdio", *, repo_root: Path | None = None, port: int = 8787) -> None:
    """Entry point used by `resync serve` (cli/main.py). `transport` is `"stdio"` or `"http"` at the CLI
    surface — mapped to the SDK's own `"stdio"` / `"streamable-http"` literals here, since the CLI's own
    flag help text (`stdio | http`) predates and is simpler than the SDK's internal naming, and there's no
    reason to leak that naming difference into the user-facing flag.
    """
    server = build_server(repo_root, include_dashboard=(transport == "http"))
    if transport == "http":
        # stateless_http=True per ADR 0001: Resync's tools are single-shot request/response by design, with
        # no need for the SDK's session-affinity machinery, and stateless is what lets this deploy behind an
        # ordinary load balancer as the ADR describes.
        server.run(transport="streamable-http", port=port, stateless_http=True)
    else:
        server.run(transport="stdio")
