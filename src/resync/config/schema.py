"""Pydantic models for resync.toml.

See docs/architecture.md#decision-5 for why this file exists and why every check against it
must happen before a potential issue is flagged, not after.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

_SYMBOL_BOUNDARY_RE = re.compile(r"(?:\.|::|:|/)")


def _normalize_pkg_token(name: str) -> str:
    """Normalize package tokens per PEP 503 hyphen/underscore/case folding."""
    return name.strip().lower().replace("_", "-")


def _matches_pin(pin_package: str, target: str) -> bool:
    pin_clean = pin_package.strip()
    target_clean = target.strip()
    if not pin_clean or not target_clean:
        return False

    if _normalize_pkg_token(pin_clean) == _normalize_pkg_token(target_clean):
        return True

    parts = _SYMBOL_BOUNDARY_RE.split(target_clean, maxsplit=1)
    if len(parts) > 1 and _normalize_pkg_token(parts[0]) == _normalize_pkg_token(pin_clean):
        return True

    pin_lower = pin_clean.lower()
    target_lower = target_clean.lower()
    return any(target_lower.startswith(f"{pin_lower}{sep}") for sep in (".", "::", ":", "/"))


def _matches_exception(exc_path: str, candidate: str) -> bool:
    exc_norm = exc_path.strip().replace("\\", "/")
    cand_norm = candidate.strip().replace("\\", "/")
    if not exc_norm or not cand_norm:
        return False
    if exc_norm == cand_norm:
        return True
    exc_lower = exc_norm.lower()
    cand_lower = cand_norm.lower()
    return any(cand_lower.startswith(f"{exc_lower}{sep}") for sep in (".", "/"))


class ProjectConfig(BaseModel):
    mode: Literal["realtime", "scheduled", "hybrid"] = "hybrid"
    target_profile: str = "pinned"  # "latest" | "pinned" | "security-only" | "YYYY-MM"
    agents: list[str] = Field(default_factory=list)


class ScheduleConfig(BaseModel):
    mechanical: str = "daily"
    semantic: str = "weekly"
    critical_cve: str = "instant"


class ConfidenceConfig(BaseModel):
    auto_apply_above: float = Field(default=0.95, ge=0.0, le=1.0)
    review_required_below: float = Field(default=0.95, ge=0.0, le=1.0)


class Pin(BaseModel):
    """A version ceiling Resync must never propose upgrading past."""

    package: str
    max_version: str
    reason: str


class Exception_(BaseModel):
    """A file/symbol-level exception for deliberately frozen legacy code.

    `expires` is mandatory by design, not by convention — see docs/architecture.md#decision-5:
    an exception with no forced re-review date is exactly the kind of silently-ignored warning
    this project exists to prevent.
    """

    path: str
    reason: str
    expires: date


class Policy(BaseModel):
    """A persisted sync-vs-shift decision from the Impact Map (docs/architecture.md#the-impact-map).

    Set once via the MCP `input_required` elicitation flow; matching future cases reuse this instead of
    asking again.
    """

    symbol: str
    change_type: str
    decision: Literal["sync", "shift"]
    confirmed_by: str
    last_confirmed: date


class AppliedFix(BaseModel):
    """A record that a specific mechanical fix was already applied to a specific file.

    This is the applied-already guard promised (but not yet built) in `ast_grep_runner.py`'s module
    docstring and `taxonomy.py`'s PatchStrategy.MECHANICAL caveat — the natural extension of the
    `[[policy]]` mechanism above, per docs/architecture.md#decision-5: both exist to record "this was already decided or
    done, don't re-litigate it on the next scheduled pass."

    It exists specifically because REORDER is not naturally idempotent (ast_grep_runner.py's finding 7): a
    positional-swap pattern matches its own already-fixed output just as validly as the original broken
    code, so an unattended scheduled sweep would swap it back and forth forever with no external state to
    check against. RENAME doesn't strictly need this (the old name stops existing once fixed, so the
    pattern naturally stops matching), but the guard is written generically so any future non-idempotent
    mechanical rule type is protected by the same mechanism rather than a new one-off.

    `fingerprint` deliberately encodes the *specific transition* (e.g. host/port -> port/host), not just the
    symbol — so if a future library version reorders the same symbol's arguments again, that is a genuinely
    new fix and must not be silently skipped as "already applied".
    """

    file: str
    symbol: str
    change_type: str
    fingerprint: str
    applied_at: date


class ResyncConfig(BaseModel):
    """The full parsed contents of a resync.toml file."""

    project: ProjectConfig = Field(default_factory=ProjectConfig)
    schedule: ScheduleConfig = Field(default_factory=ScheduleConfig)
    confidence: ConfidenceConfig = Field(default_factory=ConfidenceConfig)
    pin: list[Pin] = Field(default_factory=list)
    exception: list[Exception_] = Field(default_factory=list)
    policy: list[Policy] = Field(default_factory=list)
    applied: list[AppliedFix] = Field(default_factory=list)

    def is_pinned_or_frozen(self, symbol: str, *, file: str | None = None) -> bool:
        """The single check every code path must run before flagging a symbol as an issue.

        Checking this *before* raising a finding — not filtering findings after the fact — is what keeps
        intentionally-frozen code out of the trust dashboard entirely, per docs/architecture.md#decision-5.
        Expired `[[exception]]` entries (`expires < today`) are ignored so forced re-review dates hold.
        """
        if any(_matches_pin(p.package, symbol) for p in self.pin):
            return True

        today = date.today()
        active_exceptions = [e for e in self.exception if e.expires >= today]
        if any(_matches_exception(e.path, symbol) for e in active_exceptions):
            return True
        if file is not None and any(_matches_exception(e.path, file) for e in active_exceptions):
            return True
        return False

    def policy_for(self, symbol: str, change_type: str) -> Policy | None:
        return next(
            (p for p in self.policy if p.symbol == symbol and p.change_type == change_type),
            None,
        )

    def already_applied(self, file: str, symbol: str, change_type: str, fingerprint: str) -> bool:
        """The applied-already guard — see AppliedFix's docstring for why this exists.

        Matches on all four fields, not just (file, symbol): a *different* fingerprint for the same
        (file, symbol, change_type) means the upstream package changed the same symbol again since the
        last applied fix, which is a new, legitimate fix to apply, not a repeat of the old one.
        Path separators are normalized so fixes recorded on Windows match on Linux/CI and vice versa.
        """
        norm_file = file.replace("\\", "/")
        return any(
            a.file.replace("\\", "/") == norm_file
            and a.symbol == symbol
            and a.change_type == change_type
            and a.fingerprint == fingerprint
            for a in self.applied
        )
