"""Read and write resync.toml.

Reading uses the stdlib `tomllib` (Python 3.11+, read-only by design). Writing uses `tomli_w`, the standard
companion library, since the Impact Map's policy-persistence loop (docs/architecture.md#the-impact-map) needs
to append confirmed decisions back into the file, not just parse it once at startup.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

import tomli_w

from resync.config.schema import AppliedFix, Exception_, Pin, Policy, ResyncConfig

DEFAULT_FILENAME = "resync.toml"


def load(repo_root: Path) -> ResyncConfig:
    """Load resync.toml from a repo root, or return defaults if it doesn't exist yet.

    A missing file is not an error: a project with no resync.toml simply gets Resync's default behavior
    (hybrid mode, no pins, no exceptions) rather than being rejected outright.
    """
    path = repo_root / DEFAULT_FILENAME
    if not path.exists():
        return ResyncConfig()
    with path.open("rb") as f:
        raw = tomllib.load(f)
    return ResyncConfig.model_validate(raw)


def persist_policy(repo_root: Path, policy: Policy) -> None:
    """Append a confirmed sync-vs-shift decision back into resync.toml.

    Called once, at the point a human answers the Impact Map's MCP `input_required` elicitation — see
    docs/architecture.md#decision-5. This must never silently overwrite an existing policy for
    the same (symbol, change_type) pair; a caller should check `ResyncConfig.policy_for` first.
    """
    config = load(repo_root)
    config.policy.append(policy)
    path = repo_root / DEFAULT_FILENAME
    with path.open("wb") as f:
        tomli_w.dump(config.model_dump(mode="json"), f)


def persist_applied_fix(repo_root: Path, applied_fix: AppliedFix) -> None:
    """Append a record of an applied mechanical fix back into resync.toml.

    Called by patch/ast_grep_runner.py's apply() right after a non-idempotent mechanical fix (currently
    only REORDER) is successfully written to disk — see AppliedFix's docstring for why this exists and
    docs/architecture.md#decision-5 for why resync.toml, not a separate side-car file, is the persistence layer:
    it's the same "confirmed decisions live here" contract `persist_policy` already established, kept in one place
    rather than split across two files a reviewer would have to cross-reference.

    Mirrors persist_policy's read-modify-write shape deliberately, for the same reason: this must never
    silently overwrite prior applied-fix history, only append to it.
    """
    config = load(repo_root)
    config.applied.append(applied_fix)
    path = repo_root / DEFAULT_FILENAME
    with path.open("wb") as f:
        tomli_w.dump(config.model_dump(mode="json"), f)


def persist_pin(repo_root: Path, pin: Pin) -> None:
    """Upsert a Pin record into resync.toml using tomli_w (updates matching package rather than duplicating)."""
    from resync.config.schema import _normalize_pkg_token

    config = load(repo_root)
    norm_new = _normalize_pkg_token(pin.package)
    config.pin = [p for p in config.pin if _normalize_pkg_token(p.package) != norm_new]
    config.pin.append(pin)
    path = repo_root / DEFAULT_FILENAME
    with path.open("wb") as f:
        tomli_w.dump(config.model_dump(mode="json"), f)


def remove_pin(repo_root: Path, package: str) -> bool:
    """Remove a matching Pin record from resync.toml. Returns True if at least one entry was removed."""
    from resync.config.schema import _normalize_pkg_token

    config = load(repo_root)
    norm_target = _normalize_pkg_token(package)
    remaining = [p for p in config.pin if _normalize_pkg_token(p.package) != norm_target]
    if len(remaining) == len(config.pin):
        return False
    config.pin = remaining
    path = repo_root / DEFAULT_FILENAME
    with path.open("wb") as f:
        tomli_w.dump(config.model_dump(mode="json"), f)
    return True


def persist_exception(repo_root: Path, exception_: Exception_) -> None:
    """Upsert an Exception_ record into resync.toml using tomli_w (updates matching path rather than duplicating)."""
    config = load(repo_root)
    norm_new = exception_.path.strip().replace("\\", "/")
    normalized_exc = exception_.model_copy(update={"path": norm_new})
    config.exception = [e for e in config.exception if e.path.strip().replace("\\", "/") != norm_new]
    config.exception.append(normalized_exc)
    path = repo_root / DEFAULT_FILENAME
    with path.open("wb") as f:
        tomli_w.dump(config.model_dump(mode="json"), f)
