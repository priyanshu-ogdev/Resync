"""Repo-scanning helpers behind `resync check` and `resync sync`.

Two real, separate scans, matching server/tools.py's two MCP tools:

1. **Dependencies** — every package this repo actually declares (`pyproject.toml`'s `[project.dependencies]`
   and `[project.optional-dependencies]`), checked with `verify_package`.
2. **Symbols** — every fully-qualified `module.attr[.attr...]` expression actually used in the repo's Python
   source, resolved back to real import statements (not guessed from bare names), checked with
   `check_symbol_exists` against a real pinned version.

Both reuse `server/tools.py`'s functions directly rather than duplicating their pin/exception/store logic —
this module's job is purely "what should we ask", not "how do we answer".
"""

from __future__ import annotations

import ast
import importlib.metadata
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from resync.adapters.base import DEFAULT_EXCLUDE_DIRS, find_manifest_files
from resync.adapters.registry import get_adapters
from resync.server.tools import (
    VerificationOutcome,
    VerificationResult,
    check_symbol_exists,
    verify_package,
)

_EXCLUDED_DIR_NAMES = set(DEFAULT_EXCLUDE_DIRS) | {"out", ".next"}

# PEP 508 requirement strings look like "name[extra]>=1.0,<2" or "name @ url" — only the bare distribution
# name is needed here (verify_package checks existence/advisories for the package itself, not a version
# range), so this deliberately stops at the first character that isn't part of a valid distribution name
# rather than writing a full PEP 508 parser for a CLI scan.
_NAME_STOP_CHARS = set("[]<>=!~; @")


@dataclass
class DiscoveredDependencies:
    names: list[str]
    ecosystem: str
    items: list[tuple[str, str]] = field(default_factory=list)  # (package_name, ecosystem)
    locked_versions: dict[tuple[str, str], str] = field(default_factory=dict)


def _match_cargo_lock_version(spec: str, candidates: list[str]) -> str | None:
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]
    clean_spec = spec.lstrip("^~=<>v ").split(",", 1)[0].strip()
    if clean_spec and clean_spec != "*":
        matching = [c for c in candidates if c == clean_spec or c.startswith(f"{clean_spec}.")]
        if matching:
            return matching[-1]
    return candidates[-1]


def _resolve_declared_lock_versions(repo_root: Path) -> tuple[dict[str, str], dict[str, list[str]], dict[str, str]]:
    """Collect concrete locked versions from uv.lock, Cargo.lock, and package-lock.json cleanly."""
    from resync.adapters.rust.adapter import RustAdapter
    from resync.adapters.typescript.adapter import TypeScriptAdapter

    uv_locked: dict[str, str] = {}
    uv_lock_path = repo_root / "uv.lock"
    if uv_lock_path.exists():
        try:
            with uv_lock_path.open("rb") as fh:
                lock_data = tomllib.load(fh)
            for entry in lock_data.get("package", []):
                if isinstance(entry, dict) and entry.get("name") and entry.get("version"):
                    uv_locked[_norm_pkg_name(str(entry["name"]))] = str(entry["version"])
        except Exception:
            pass

    cargo_locked = RustAdapter.parse_cargo_lock(repo_root)
    npm_locked = TypeScriptAdapter.parse_package_lock(repo_root)
    return uv_locked, cargo_locked, npm_locked


def discover_dependencies(repo_root: Path) -> DiscoveredDependencies:
    """Package names, ecosystems, and lockfile-resolved versions from repository manifests.

    In polyglot repositories, parses all present manifests across detected adapters cleanly and pairs
    external dependencies with their locked versions (`uv.lock`, `Cargo.lock`, `package-lock.json`)."""
    adapters = get_adapters(repo_root)
    all_names: list[str] = []
    items: list[tuple[str, str]] = []
    locked_versions: dict[tuple[str, str], str] = {}
    seen: set[tuple[str, str]] = set()

    uv_locked, cargo_locked, npm_locked = _resolve_declared_lock_versions(repo_root)

    for adapter in adapters:
        dependencies = adapter.parse_manifest(repo_root)
        eco = adapter.ecosystem
        for dep in dependencies:
            key = (dep.name, eco)
            if key not in seen:
                seen.add(key)
                items.append(key)
                all_names.append(dep.name)
            if key not in locked_versions:
                if eco == "pypi":
                    ver = uv_locked.get(_norm_pkg_name(dep.name))
                    if ver is None and dep.version and dep.version.startswith("=="):
                        ver = dep.version[2:].split(";", 1)[0].strip()
                    if ver:
                        locked_versions[key] = ver
                elif eco == "crates":
                    ver = _match_cargo_lock_version(dep.version, cargo_locked.get(dep.name, []))
                    if ver:
                        locked_versions[key] = ver
                elif eco == "npm":
                    ver = npm_locked.get(dep.name)
                    if ver:
                        locked_versions[key] = ver

    primary_eco = adapters[0].ecosystem if adapters else "pypi"
    return DiscoveredDependencies(
        names=all_names,
        ecosystem=primary_eco,
        items=items,
        locked_versions=locked_versions,
    )


def discover_code_files(
    repo_root: Path,
    extensions: list[str] | tuple[str, ...] | None = None,
) -> list[Path]:
    """Every source file under `repo_root` matching `extensions` (or all files if None),
    skipping directories no scan should ever touch (VCS metadata, virtualenvs, caches, Resync's
    own `.resync/` state directory)."""
    valid_exts = (
        {ext.lower() if ext.startswith(".") else f".{ext.lower()}" for ext in extensions}
        if extensions is not None
        else None
    )
    files: list[Path] = []
    try:
        for path in repo_root.rglob("*"):
            if not path.is_file():
                continue
            try:
                rel = path.relative_to(repo_root)
            except ValueError:
                continue
            if any(part in _EXCLUDED_DIR_NAMES for part in rel.parts[:-1]):
                continue
            if valid_exts is None or path.suffix.lower() in valid_exts:
                files.append(path)
    except OSError:
        pass
    return sorted(files)


def discover_python_files(repo_root: Path) -> list[Path]:
    """Every `.py` file under `repo_root`, skipping directories no scan should ever touch (VCS metadata,
    virtualenvs, caches, Resync's own `.resync/` state directory)."""
    return discover_code_files(repo_root, extensions=[".py"])


def discover_adapter_source_files(repo_root: Path) -> list[Path]:
    """Every source file under `repo_root` belonging to any detected language adapter's ecosystem."""
    from resync.patch.ast_grep_runner import language_and_ecosystem_for_file

    active_ecosystems = {adapter.ecosystem for adapter in get_adapters(repo_root)}
    all_files = discover_code_files(repo_root)
    return [
        path
        for path in all_files
        if (info := language_and_ecosystem_for_file(path)) is not None and info[1] in active_ecosystems
    ]


def _norm_pkg_name(name: str) -> str:
    """Normalize distribution names per PEP 503 (`[-_.]+` -> `-`, lowercase)."""
    return re.sub(r"[-_.]+", "-", name.strip()).lower()


def resolve_pinned_version(package: str, repo_root: Path) -> str | None:
    """The version of `package` this repo is actually pinned to, in priority order:

    1. `uv.lock`'s `[[package]]` table — the exact resolved version a real `uv sync` in this repo would
       install, which is the most trustworthy source when present.
    2. Exact pins (`==`) in `requirements*.txt`.
    3. The version actually installed in the running Python environment (`importlib.metadata.version`) —
       meaningful when this scan itself is running inside the repo's own venv (e.g. as a pre-commit hook).

    Returns `None`, not a guess, when neither source has an answer — `check_symbol_exists` and this module's
    callers must treat that as "can't check this one", never as "assume some version".
    """
    target_norm = _norm_pkg_name(package)

    uv_lock_path = repo_root / "uv.lock"
    if uv_lock_path.exists():
        with uv_lock_path.open("rb") as fh:
            lock_data = tomllib.load(fh)
        for entry in lock_data.get("package", []):
            if _norm_pkg_name(entry.get("name", "")) == target_norm:
                version = entry.get("version")
                if version:
                    return str(version)

    # Check for exact pin in requirements.txt (root or subdirectories)
    req_files: list[Path] = find_manifest_files(
        repo_root, ["requirements.txt", "requirements-dev.txt"], list(_EXCLUDED_DIR_NAMES)
    )

    for req_file in req_files:
        try:
            raw_bytes = req_file.read_bytes()
            text = (
                raw_bytes.decode("utf-16", errors="ignore")
                if b"\x00" in raw_bytes
                else raw_bytes.decode("utf-8", errors="ignore")
            )
            for line in text.splitlines():
                line = line.split("#", 1)[0].strip() if " @ " not in line else line.strip()
                if line and not line.startswith("#") and "==" in line:
                    req_name_part, version_part = line.split("==", 1)
                    clean_name = req_name_part.split("[", 1)[0].strip()
                    if _norm_pkg_name(clean_name) == target_norm:
                        clean_version = version_part.split(";", 1)[0].split("#", 1)[0].strip()
                        if clean_version:
                            return clean_version
        except OSError:
            continue

    candidates = [package, package.lower(), package.replace("_", "-"), package.replace("-", "_")]
    for candidate in dict.fromkeys(candidates):
        try:
            return importlib.metadata.version(candidate)
        except importlib.metadata.PackageNotFoundError:
            continue
    return None


class _ImportedSymbolCollector(ast.NodeVisitor):
    """Resolves imported symbols and `module.attr[.attr...]` usages back to real import statements
    in the same file — never guesses a fully-qualified path from an unimported bare name. Only
    `import x[.y]`/`import x[.y] as z` and `from x[.y] import name[ as alias]` create entries."""

    def __init__(self) -> None:
        self.aliases: dict[str, str] = {}  # local name -> fully-qualified base path
        self.from_imported_names: set[str] = set()  # local aliases created by `from x import y`
        self.symbols: set[str] = set()

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            local_name = alias.asname or alias.name.split(".")[0]
            self.aliases[local_name] = alias.name if alias.asname else alias.name.split(".")[0]

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.module is None or node.level != 0:  # skip relative imports — no fully-qualified base exists
            return
        for alias in node.names:
            if alias.name == "*":
                continue
            local_name = alias.asname or alias.name
            self.aliases[local_name] = f"{node.module}.{alias.name}"
            self.from_imported_names.add(local_name)

    def visit_Name(self, node: ast.Name) -> None:
        if node.id in self.from_imported_names:
            self.symbols.add(self.aliases[node.id])

    def visit_Attribute(self, node: ast.Attribute) -> None:
        chain = self._resolve_chain(node)
        if chain is not None:
            self.symbols.add(chain)
        self.generic_visit(node)

    def _resolve_chain(self, node: ast.Attribute) -> str | None:
        parts: list[str] = [node.attr]
        cursor: ast.expr = node.value
        while isinstance(cursor, ast.Attribute):
            parts.append(cursor.attr)
            cursor = cursor.value
        if not isinstance(cursor, ast.Name):
            return None
        base = self.aliases.get(cursor.id)
        if base is None:
            return None
        return ".".join([base, *reversed(parts)])


def extract_fully_qualified_symbols(py_file: Path) -> set[str]:
    """Every `module.attr[.attr...]` symbol reference in `py_file` that traces back to a real `import`
    statement in that same file. Returns an empty set, without raising, for a file that doesn't parse (a
    scan over a whole repo shouldn't crash on one syntactically invalid or non-UTF-8 file)."""
    try:
        source = py_file.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(py_file))
    except (SyntaxError, UnicodeDecodeError, OSError):
        return set()
    collector = _ImportedSymbolCollector()
    collector.visit(tree)
    return collector.symbols


@dataclass
class DependencyFinding:
    package: str
    result: VerificationResult


@dataclass
class SymbolFinding:
    symbol: str
    files: list[Path]
    pinned_version: str | None
    result: VerificationResult | None  # None when pinned_version couldn't be resolved — not checked, not OK


def run_dependency_checks(repo_root: Path) -> list[DependencyFinding]:
    """Runs `verify_package` for every dependency `discover_dependencies` finds. One `httpx.Client` is
    shared across all calls (see `verify_package`'s own `client` parameter) so a repo with many dependencies
    doesn't open a new connection per package. The correct ecosystem is read per dependency from the
    discovered items, supporting polyglot repositories seamlessly."""
    import httpx

    discovered = discover_dependencies(repo_root)
    findings: list[DependencyFinding] = []
    with httpx.Client(timeout=10.0) as client:
        items = discovered.items or [(pkg, discovered.ecosystem) for pkg in discovered.names]
        for package, eco in items:
            locked_ver = discovered.locked_versions.get((package, eco))
            result = verify_package(package, eco, repo_root, version=locked_ver, client=client)
            findings.append(DependencyFinding(package=package, result=result))
    return findings


def run_symbol_checks(repo_root: Path) -> list[SymbolFinding]:
    """Runs `check_symbol_exists` for every fully-qualified symbol found across the repo's `.py` files,
    resolving each symbol's pinned version from its top-level package. A symbol used in more than one file
    is checked once and reported with every file it appears in, not once per occurrence."""
    symbol_to_files: dict[str, list[Path]] = {}
    for py_file in discover_python_files(repo_root):
        for symbol in extract_fully_qualified_symbols(py_file):
            symbol_to_files.setdefault(symbol, []).append(py_file)

    findings: list[SymbolFinding] = []
    version_cache: dict[str, str | None] = {}
    for symbol, files in sorted(symbol_to_files.items()):
        top_level_package = symbol.split(".")[0]
        if top_level_package not in version_cache:
            version_cache[top_level_package] = resolve_pinned_version(top_level_package, repo_root)
        pinned_version = version_cache[top_level_package]

        result = check_symbol_exists(symbol, pinned_version, repo_root) if pinned_version else None
        findings.append(SymbolFinding(symbol=symbol, files=files, pinned_version=pinned_version, result=result))
    return findings


def is_actionable(outcome: VerificationOutcome) -> bool:
    """True for outcomes a human should actually look at — excludes OK and PINNED, which are the two
    "nothing to do here" states. `CHECK_UNAVAILABLE` counts as actionable too: it's not a real finding, but
    silently dropping it would look identical to a clean OK, which is exactly the false reassurance this
    project's whole design exists to avoid — see server/tools.py's verify_package docstring."""
    return outcome not in (VerificationOutcome.OK, VerificationOutcome.PINNED)


@dataclass
class ProvenanceFinding:
    package: str
    version: str
    outcome: str
    detail: str


def run_provenance_checks(repo_root: Path) -> list[ProvenanceFinding]:
    """Run the Sigstore/SLSA provenance gate (verification/provenance.py) against every package whose
    resolved version can be found in uv.lock. Previously this was only called from `resync resolve`;
    adding it here makes `resync check` cover provenance alongside existence and advisory checks.

    Only runs when a uv.lock exists — provenance verification requires a specific resolved version, not
    just a declared dependency range. Returns [] (not an error) when uv.lock is absent.
    """
    from resync.verification.provenance import check_provenance

    uv_lock_path = repo_root / "uv.lock"
    if not uv_lock_path.exists():
        return []

    with uv_lock_path.open("rb") as fh:
        lock_data = tomllib.load(fh)

    findings: list[ProvenanceFinding] = []
    for entry in lock_data.get("package", []):
        name = entry.get("name", "")
        version = entry.get("version", "")
        if not name or not version:
            continue
        prov = check_provenance(name, version)
        findings.append(
            ProvenanceFinding(
                package=name,
                version=version,
                outcome=prov.outcome.value,
                detail=prov.files[0].detail if prov.files else "",
            )
        )
    return findings
