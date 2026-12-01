"""Unit tests for the CLI explain and dashboard commands."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from resync.cli.main import app

runner = CliRunner()


def test_cli_explain_symbol(tmp_path: Path) -> None:
    result = runner.invoke(app, ["explain", "transformers.pipeline", "--repo", str(tmp_path)])
    assert result.exit_code == 0
    assert "Explainability Report" in result.output
    assert "transformers.pipeline" in result.output
    assert "Decomposed Trust Score" in result.output


def test_cli_explain_preserves_toml_double_brackets(tmp_path: Path, monkeypatch: object) -> None:
    """Rich markup rendering must preserve literal [[pin]] and [[exception]] TOML section labels."""
    from resync.knowledge import store
    from resync.knowledge.seed_data import SEED_RECORDS

    monkeypatch.setattr(store, "embed_document", lambda _t: [0.0] * store.EMBEDDING_DIM)  # type: ignore[attr-defined]
    db_path = store.default_db_path(tmp_path)
    db_path.parent.mkdir(parents=True)
    store.upsert(store.get_or_create_table(store.connect(db_path)), SEED_RECORDS)

    result = runner.invoke(
        app,
        ["explain", "transformers.PreTrainedModel.from_pretrained", "--repo", str(tmp_path)],
    )
    assert result.exit_code == 0, result.output
    assert "[[pin]]" in result.output
    assert "[[exception]]" in result.output


def test_cli_dashboard_help() -> None:
    result = runner.invoke(app, ["dashboard", "--help"])
    assert result.exit_code == 0
    assert "Launch the interactive Resync Review & Explainability Dashboard" in result.output
    assert "--port" in result.output
    assert "--browser" in result.output


def test_cli_check_explain_flag(tmp_path: Path) -> None:
    # A fresh empty repo should pass with no issues
    result = runner.invoke(app, ["check", str(tmp_path), "--no-provenance", "--explain"])
    assert result.exit_code == 0
    assert "Scanning" in result.output
    assert "No dependency issues" in result.output


def test_cli_sync_explain_flag(tmp_path: Path) -> None:
    result = runner.invoke(app, ["sync", str(tmp_path), "--explain"])
    assert result.exit_code == 0


def test_cli_pin_unpin_and_exception_round_trip(tmp_path: Path) -> None:
    pin_res = runner.invoke(
        app,
        [
            "pin",
            "transformers.TrainingArguments",
            "--max-version",
            "4.50.0",
            "--reason",
            "stay on 4.x",
            "--repo",
            str(tmp_path),
        ],
    )
    assert pin_res.exit_code == 0, pin_res.output
    # Second pin for same normalized name updates rather than duplicating
    pin_res2 = runner.invoke(
        app,
        ["pin", "transformers", "--max-version", "4.51.0", "--reason", "updated cap", "--repo", str(tmp_path)],
    )
    assert pin_res2.exit_code == 0, pin_res2.output

    exc_res = runner.invoke(
        app,
        ["exception", "src/legacy.py", "--expires", "2099-01-01", "--reason", "frozen file", "--repo", str(tmp_path)],
    )
    assert exc_res.exit_code == 0, exc_res.output

    from resync.config.loader import load

    cfg = load(tmp_path)
    assert len(cfg.pin) == 1
    assert cfg.pin[0].max_version == "4.51.0"
    assert len(cfg.exception) == 1
    assert cfg.is_pinned_or_frozen("anything", file="src/legacy.py") is True

    unpin_res = runner.invoke(app, ["unpin", "transformers", "--repo", str(tmp_path)])
    assert unpin_res.exit_code == 0, unpin_res.output
    assert len(load(tmp_path).pin) == 0

    # Unpinning absent entry exits cleanly with code 1
    unpin_missing = runner.invoke(app, ["unpin", "transformers", "--repo", str(tmp_path)])
    assert unpin_missing.exit_code == 1


def test_cli_sync_and_run_explain_with_matching_mechanical_fix(tmp_path: Path, monkeypatch: object) -> None:
    """Regression test: `sync --explain` and `run --explain` must use real `TrustScore` fields when
    mechanical fixes match instead of crashing with AttributeError."""
    import shutil

    import pytest

    if shutil.which("ast-grep") is None:
        pytest.skip("ast-grep binary required for matching mechanical sync explain test")

    from resync.knowledge import store
    from resync.knowledge.seed_data import SEED_RECORDS

    monkeypatch.setattr(store, "embed_document", lambda _t: [0.0] * store.EMBEDDING_DIM)  # type: ignore[attr-defined]
    db_path = store.default_db_path(tmp_path)
    db_path.parent.mkdir(parents=True)
    tbl = store.get_or_create_table(store.connect(db_path))
    store.upsert(tbl, SEED_RECORDS)

    (tmp_path / "pyproject.toml").write_text('[project]\nname="demo"\nversion="0.1.0"\n')
    (tmp_path / "app.py").write_text(
        'from transformers import PreTrainedModel\nPreTrainedModel.from_pretrained("x", use_auth_token="t")\n'
    )

    sync_res = runner.invoke(app, ["sync", str(tmp_path), "--tier", "mechanical", "--explain"])
    assert sync_res.exit_code == 0, sync_res.output
    assert "Decomposed Trust Breakdown" in sync_res.output
    assert "Static Rule Match" in sync_res.output

    run_res = runner.invoke(app, ["run", str(tmp_path), "--no-provenance", "--explain"])
    assert run_res.exit_code == 0, run_res.output
    assert "Static Rule Match" in run_res.output
