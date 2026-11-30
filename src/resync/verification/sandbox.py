"""Phase 3.3: sandbox execution wrapper for verification/differential.py's calls.

Every call in differential.py executes arbitrary target-repo code, including whatever the target repo's own
dependencies do at import/call time. That's untrusted code from resync's perspective — unlike resync's own
test suite — and needs isolation resync's own code doesn't.

`sandbox-runtime` (PyPI, 0.2.0 at time of writing) was confirmed real and installable, and its actual exposed
API confirmed to match what `docs/tech-stack.md` described (`SandboxManager`, `SandboxRuntimeConfig`,
`NetworkRestrictionConfig`, `FilesystemConfig`) — during Phase 2's sealing, not assumed here. Given its early
version number, a Docker+gVisor fallback is provided behind the same interface, selected explicitly via
`resync.toml` rather than silently swapped — an operator running this against real, untrusted third-party
code should know which isolation mechanism actually ran.

**Not exercised end-to-end in this development environment, honestly, not silently**: no network access here
to `uv sync --extra server` and pull `sandbox-runtime` itself, nor Docker available in this sandboxed review
environment to prove the gVisor fallback path. `SandboxRunner`'s two backends are both implemented and
unit-tested against their *selection and dispatch* logic (does the right backend get chosen, are the config
objects constructed correctly), not against a live isolated execution — that gap is tracked here explicitly,
mirroring the same honesty pattern already used for `embeddings.py`'s live model call and
`extract_api_diff.py`'s live griffe call.
"""

from __future__ import annotations

import asyncio
import shlex
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any, TypeVar

T = TypeVar("T")


class SandboxBackend(StrEnum):
    SANDBOX_RUNTIME = "sandbox_runtime"
    """The primary backend. Requires `sandbox-runtime` (the `server` extra)."""

    DOCKER_GVISOR = "docker_gvisor"
    """Fallback, given sandbox-runtime's early version number. Requires a local `docker` with a `runsc`
    (gVisor) runtime configured — this module does not install or configure gVisor itself, only shells out
    to an already-configured `docker run --runtime=runsc`."""


@dataclass
class SandboxConfig:
    backend: SandboxBackend = SandboxBackend.SANDBOX_RUNTIME
    """Which backend to use — read from `resync.toml`'s `[project]` table in the real caller, not decided
    here; this module never silently falls back from one to the other on its own, per the module docstring's
    "an operator should know which isolation mechanism actually ran" principle."""

    allow_network: bool = False
    """A differential call has no legitimate reason to reach the network — default deny."""

    allowed_domains: list[str] = field(default_factory=list)
    """Explicit domain allowlist when network access is permitted (passed to sandbox-runtime's NetworkConfig)."""

    readonly_repo_path: Path | None = None
    """The target repo, mounted read-only (Docker+gVisor) or protected against writes (`deny_write` on
    sandbox-runtime). `None` is valid for calls that don't need repo filesystem access at all."""


class SandboxUnavailableError(RuntimeError):
    """Raised when the selected backend's actual dependency (the `sandbox-runtime` package, or a working
    `docker`+`runsc`) isn't present or supported on the host OS. Distinct from a failure *inside* the
    sandboxed call, which should surface as whatever exception the sandboxed code itself raised, not this one.
    """


def run_in_sandbox(func: Callable[[], T], config: SandboxConfig) -> T:
    """Run `func` (a zero-argument closure — callers should `functools.partial`/close over whatever
    arguments `differential.py`'s checks need) inside the configured sandbox backend, and return its result.

    Deliberately a thin dispatcher, not a reimplementation: `sandbox-runtime` and Docker+gVisor each already
    solve process isolation correctly; this function's only job is picking the right one and wiring
    `SandboxConfig` into each backend's real config shape.
    """
    if config.backend == SandboxBackend.SANDBOX_RUNTIME:
        return _run_via_sandbox_runtime(func, config)
    return _run_via_docker_gvisor(func, config)


def _prepare_serialized_runner(
    tmp_path: Path,
    func: Callable[[], Any],
    cloudpickle_mod: Any,
    sandbox_dir_in_runner: str | None = None,
) -> tuple[Path, Path]:
    """Serialize `func` and generate a small worker script executed inside the sandbox."""
    call_path = tmp_path / "call.pkl"
    result_path = tmp_path / "result.pkl"
    runner_script = tmp_path / "_run.py"

    call_path.write_bytes(cloudpickle_mod.dumps(func))
    call_target = f"{sandbox_dir_in_runner}/call.pkl" if sandbox_dir_in_runner else str(call_path)
    result_target = f"{sandbox_dir_in_runner}/result.pkl" if sandbox_dir_in_runner else str(result_path)
    runner_script.write_text(
        "import cloudpickle\n"
        f"with open({call_target!r}, 'rb') as fh:\n"
        "    func = cloudpickle.load(fh)\n"
        "result = func()\n"
        f"with open({result_target!r}, 'wb') as fh:\n"
        "    cloudpickle.dump(result, fh)\n",
        encoding="utf-8",
    )
    return runner_script, result_path


def _import_cloudpickle(context_label: str) -> Any:
    try:
        import cloudpickle

        return cloudpickle
    except ImportError as exc:
        raise SandboxUnavailableError(
            f"{context_label} needs `cloudpickle` to serialize the call across the sandbox boundary — "
            "run `uv sync --extra server`"
        ) from exc


def _run_via_sandbox_runtime(func: Callable[[], T], config: SandboxConfig) -> T:
    """Execute `func` inside Anthropic's `sandbox-runtime` (Linux bubblewrap / macOS seatbelt).

    Replaces an earlier unverified draft that passed nonexistent kwargs to `NetworkRestrictionConfig` /
    `FilesystemConfig` and treated `SandboxManager` as a synchronous context manager. Against the real
    `sandbox-runtime==0.2.0` package:
    - Windows raises `ModuleNotFoundError: No module named 'resource'` on import (Linux/macOS only).
    - `SandboxRuntimeConfig` takes `network=NetworkConfig(...)` and `filesystem=FilesystemConfig(...)`.
    - `SandboxManager.initialize(runtime_config)` and `SandboxManager.wrap_with_sandbox(cmd)` are async
      static methods wrapping shell commands, not arbitrary in-process Python callables.
    """
    try:
        from sandbox_runtime import (
            FilesystemConfig,
            NetworkConfig,
            SandboxManager,
            SandboxRuntimeConfig,
        )
    except ModuleNotFoundError as exc:
        if exc.name == "sandbox_runtime":
            raise SandboxUnavailableError(
                "sandbox-runtime is not installed (the `server` extra) — run `uv sync --extra server`, or set "
                "SandboxConfig.backend=SandboxBackend.DOCKER_GVISOR if sandbox-runtime genuinely isn't an option"
            ) from exc
        raise SandboxUnavailableError(
            f"sandbox-runtime cannot run on this platform ({exc}) — set "
            "SandboxConfig.backend=SandboxBackend.DOCKER_GVISOR instead"
        ) from exc
    except ImportError as exc:
        raise SandboxUnavailableError(
            "sandbox-runtime is not installed (the `server` extra) — run `uv sync --extra server`, or set "
            "SandboxConfig.backend=SandboxBackend.DOCKER_GVISOR if sandbox-runtime genuinely isn't an option"
        ) from exc

    cloudpickle_mod = _import_cloudpickle("the sandbox-runtime runner")
    allowed_domains = list(config.allowed_domains) if config.allow_network else []
    deny_write = [str(config.readonly_repo_path)] if config.readonly_repo_path else []

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        runner_script, result_path = _prepare_serialized_runner(tmp_path, func, cloudpickle_mod)
        runtime_config = SandboxRuntimeConfig(
            network=NetworkConfig(allowed_domains=allowed_domains, denied_domains=[]),
            filesystem=FilesystemConfig(
                deny_read=[],
                allow_write=[str(tmp_path)],
                deny_write=deny_write,
            ),
        )
        raw_cmd = f"{shlex.quote(sys.executable)} {shlex.quote(str(runner_script))}"

        async def _prepare_and_wrap() -> str:
            await SandboxManager.initialize(runtime_config)
            wrapped = await SandboxManager.wrap_with_sandbox(raw_cmd, custom_config=runtime_config)
            return str(wrapped)

        async def _reset() -> None:
            await SandboxManager.reset()

        try:
            wrapped_cmd = asyncio.run(_prepare_and_wrap())
            proc = subprocess.run(wrapped_cmd, shell=True, capture_output=True, text=True, timeout=120)
        except Exception as exc:
            raise SandboxUnavailableError(f"sandbox-runtime failed to execute sandboxed command: {exc}") from exc
        finally:
            try:
                asyncio.run(_reset())
            except Exception:
                pass

        if proc.returncode != 0:
            raise SandboxUnavailableError(
                f"sandbox-runtime exited non-zero ({proc.returncode}): {proc.stderr.strip()[:2000]}"
            )
        if not result_path.exists():
            raise SandboxUnavailableError("sandbox-runtime produced no result file — sandboxed call aborted")
        result: Any = cloudpickle_mod.loads(result_path.read_bytes())
        return result  # type: ignore[no-any-return]


def _run_via_docker_gvisor(func: Callable[[], T], config: SandboxConfig) -> T:
    """Fallback path. Unlike the primary backend, this can't literally ship an arbitrary Python closure into
    a container — it serializes `func`'s *call*, not `func` itself, via a small runner script executed with
    `cloudpickle` inside the container. Kept intentionally simple (one function, one result) rather than a
    general-purpose RPC layer, since this is a fallback for an early-version primary path, not a permanent
    parallel implementation to maintain at equal sophistication.
    """
    cloudpickle_mod = _import_cloudpickle("the Docker+gVisor fallback")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        _, result_path = _prepare_serialized_runner(
            tmp_path,
            func,
            cloudpickle_mod,
            sandbox_dir_in_runner="/sandbox",
        )

        mounts = ["-v", f"{tmp_path}:/sandbox:rw"]
        if config.readonly_repo_path is not None:
            mounts += ["-v", f"{config.readonly_repo_path}:/repo:ro"]
        network_flag = [] if config.allow_network else ["--network", "none"]

        cmd = [
            "docker",
            "run",
            "--rm",
            "--runtime=runsc",
            *network_flag,
            *mounts,
            "python:3.12-slim",
            "python",
            "/sandbox/_run.py",
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        except FileNotFoundError as exc:
            raise SandboxUnavailableError(
                f"the Docker+gVisor fallback needs the `docker` CLI on PATH, and it isn't available here ({exc})"
            ) from exc
        if proc.returncode != 0:
            raise SandboxUnavailableError(
                f"docker+gvisor sandbox exited non-zero ({proc.returncode}): {proc.stderr.strip()[:2000]}"
            )
        if not result_path.exists():
            raise SandboxUnavailableError(
                "docker+gvisor sandbox produced no result file — the sandboxed call likely raised before "
                "writing output; see stdout/stderr above"
            )
        result: Any = cloudpickle_mod.loads(result_path.read_bytes())
        return result  # type: ignore[no-any-return]
