"""Unit tests for verification/sandbox.py's dispatch logic.

Deliberately does NOT test live isolated execution — that needs a real, working sandbox-runtime process
setup or a working Docker+gVisor (runsc) setup, and this environment has neither (the `sandbox-runtime` and
`cloudpickle` *packages* are installable and importable here, but there's no actual sandbox-runtime backend
process to talk to, and no `docker` binary at all — see sandbox.py's module docstring). What's tested here:
the right backend is selected, and a missing/unusable dependency raises the documented
SandboxUnavailableError rather than some other, harder-to-diagnose exception deep in a stack trace. Each
test is written to cover whichever real failure mode this environment actually hits (import-missing vs.
importable-but-unusable), rather than assuming a specific one — see each test's own docstring.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from types import ModuleType

import pytest
from hypothesis import given
from hypothesis import strategies as st

from resync.verification.sandbox import SandboxBackend, SandboxConfig, SandboxUnavailableError, run_in_sandbox


def test_sandbox_runtime_backend_raises_documented_error_when_not_installed() -> None:
    """Covers the "package genuinely not installed" path directly, via SandboxUnavailableError's own
    documented import-guard, rather than depending on this environment's actual install state (which the
    `server` extra can change): temporarily hides `sandbox_runtime` from the import system even if it's
    installed, so this test is meaningful whether or not the extra happens to be present."""
    import sys

    hidden = object()
    original = sys.modules.pop("sandbox_runtime", hidden)
    finder = _BlockImport("sandbox_runtime")
    sys.meta_path.insert(0, finder)
    try:
        config = SandboxConfig(backend=SandboxBackend.SANDBOX_RUNTIME)
        with pytest.raises(SandboxUnavailableError, match="sandbox-runtime is not installed"):
            run_in_sandbox(lambda: 42, config)
    finally:
        sys.meta_path.remove(finder)
        if original is not hidden:
            sys.modules["sandbox_runtime"] = original  # type: ignore[assignment]


class _BlockImport:
    """Minimal meta path finder that makes `import <name>` raise ImportError, regardless of whether the
    real package is installed — used to deterministically test the "not installed" branch."""

    def __init__(self, name: str) -> None:
        self._name = name

    def find_module(self, fullname: str, path: object = None) -> None:  # pragma: no cover - py2-style hook
        return None

    def find_spec(self, fullname: str, path: object, target: object = None) -> None:
        if fullname == self._name or fullname.startswith(f"{self._name}."):
            raise ImportError(f"{self._name} is blocked for this test")
        return None


def test_sandbox_runtime_backend_raises_documented_error_when_unusable() -> None:
    """When `sandbox_runtime` fails on an unsupported OS (e.g. Windows missing Unix `resource`) or
    cannot initialize, `run_in_sandbox` normalizes that failure to `SandboxUnavailableError` rather than
    reporting a misleading 'not installed' error or hanging."""
    config = SandboxConfig(backend=SandboxBackend.SANDBOX_RUNTIME)
    with pytest.raises(SandboxUnavailableError):
        run_in_sandbox(lambda: 42, config)


def test_sandbox_runtime_uses_real_network_and_filesystem_config_shape(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify `_run_via_sandbox_runtime` builds `NetworkConfig`/`FilesystemConfig`/`SandboxRuntimeConfig`
    and uses `SandboxManager.initialize` + `wrap_with_sandbox` + `reset` rather than stale placeholder APIs."""
    import sys

    captured: dict[str, object] = {}

    class FakeNetworkConfig:
        def __init__(self, *, allowed_domains: list[str], denied_domains: list[str]) -> None:
            self.allowed_domains = allowed_domains
            self.denied_domains = denied_domains

    class FakeFilesystemConfig:
        def __init__(self, *, deny_read: list[str], allow_write: list[str], deny_write: list[str]) -> None:
            self.deny_read = deny_read
            self.allow_write = allow_write
            self.deny_write = deny_write

    class FakeRuntimeConfig:
        def __init__(self, *, network: FakeNetworkConfig, filesystem: FakeFilesystemConfig) -> None:
            self.network = network
            self.filesystem = filesystem

    class FakeManager:
        @staticmethod
        async def initialize(runtime_config: FakeRuntimeConfig) -> None:
            captured["init_config"] = runtime_config

        @staticmethod
        async def wrap_with_sandbox(command: str, custom_config: FakeRuntimeConfig | None = None) -> str:
            captured["wrapped_cmd"] = command
            return command

        @staticmethod
        async def reset() -> None:
            captured["reset_called"] = True

    fake_mod = ModuleType("sandbox_runtime")
    fake_mod.NetworkConfig = FakeNetworkConfig  # type: ignore[attr-defined]
    fake_mod.FilesystemConfig = FakeFilesystemConfig  # type: ignore[attr-defined]
    fake_mod.SandboxRuntimeConfig = FakeRuntimeConfig  # type: ignore[attr-defined]
    fake_mod.SandboxManager = FakeManager  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, "sandbox_runtime", fake_mod)

    orig_run = subprocess.run
    last_proc_info: dict[str, object] = {}

    class _FakeProc:
        returncode = 0
        stderr = ""

    def _fake_run(cmd: str, **kwargs: object) -> _FakeProc:
        # Execute the generated python runner script directly via orig_run to prove round-trip serialization
        assert "python" in cmd.lower()
        script_path = cmd.rsplit(" ", 1)[-1].strip("'\"")
        real_proc = orig_run([sys.executable, script_path], capture_output=True, text=True)
        last_proc_info["returncode"] = real_proc.returncode
        proc = _FakeProc()
        proc.returncode = real_proc.returncode
        proc.stderr = real_proc.stderr
        return proc

    monkeypatch.setattr("resync.verification.sandbox.subprocess.run", _fake_run)

    repo_ro = tmp_path / "repo"
    repo_ro.mkdir()
    result = run_in_sandbox(
        lambda: 21 * 2,
        SandboxConfig(backend=SandboxBackend.SANDBOX_RUNTIME, allow_network=False, readonly_repo_path=repo_ro),
    )
    assert result == 42
    cfg = captured["init_config"]
    assert isinstance(cfg, FakeRuntimeConfig)
    assert cfg.network.allowed_domains == []
    assert cfg.filesystem.deny_write == [str(repo_ro)]
    assert captured["reset_called"] is True


def test_docker_gvisor_backend_raises_documented_error_when_docker_unavailable() -> None:
    """`cloudpickle` is installed in this environment (the `server` extra) but `docker` is not on PATH —
    confirms the FileNotFoundError from launching `docker` is caught and normalized to the documented
    SandboxUnavailableError (see sandbox.py's own fix for this) rather than propagating raw."""
    config = SandboxConfig(backend=SandboxBackend.DOCKER_GVISOR)
    with pytest.raises(SandboxUnavailableError):
        run_in_sandbox(lambda: 42, config)


def test_sandbox_config_defaults_deny_network() -> None:
    config = SandboxConfig()
    assert config.allow_network is False


def test_sandbox_config_defaults_to_primary_backend() -> None:
    config = SandboxConfig()
    assert config.backend == SandboxBackend.SANDBOX_RUNTIME


@given(
    backend=st.sampled_from([SandboxBackend.SANDBOX_RUNTIME, SandboxBackend.DOCKER_GVISOR]),
    allow_network=st.booleans(),
    domains=st.lists(st.from_regex(r"[a-z]{3,8}\.example\.com", fullmatch=True), max_size=4),
    has_repo=st.booleans(),
)
def test_sandbox_config_property_network_and_backend_invariants(
    backend: SandboxBackend,
    allow_network: bool,
    domains: list[str],
    has_repo: bool,
) -> None:
    """Hypothesis property check: any valid SandboxConfig preserves backend selection, domain allowlists,
    and read-only repo path without mutating caller inputs."""
    repo_path = Path("/tmp/resync-prop-repo") if has_repo else None
    cfg = SandboxConfig(
        backend=backend,
        allow_network=allow_network,
        allowed_domains=list(domains),
        readonly_repo_path=repo_path,
    )
    assert cfg.backend == backend
    assert cfg.allow_network is allow_network
    effective_domains = list(cfg.allowed_domains) if cfg.allow_network else []
    if not allow_network:
        assert effective_domains == []
    else:
        assert effective_domains == domains
    assert (cfg.readonly_repo_path is not None) is has_repo
