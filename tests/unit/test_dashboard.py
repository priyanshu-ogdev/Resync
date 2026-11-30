"""Unit tests for the Resync review dashboard and REST APIs."""

from __future__ import annotations

from pathlib import Path

from mcp.server.mcpserver import MCPServer
from starlette.testclient import TestClient

from resync.server.dashboard import (
    apply_dashboard_decision,
    attach_dashboard,
    get_dashboard_decisions,
    get_dashboard_status,
    render_dashboard_html,
)


def test_get_dashboard_status(tmp_path: Path) -> None:
    status = get_dashboard_status(tmp_path)
    assert "repo_root" in status
    assert "mode" in status
    assert "tools" in status
    assert "kpis" in status
    kpis = status["kpis"]
    assert "breakages_detected" in kpis
    assert "trust_score" in kpis


def test_get_dashboard_decisions_empty(tmp_path: Path) -> None:
    decisions = get_dashboard_decisions(tmp_path)
    assert isinstance(decisions, list)


def test_apply_dashboard_decision_pin_and_exception(tmp_path: Path) -> None:
    pin_res = apply_dashboard_decision(tmp_path, {"action": "pin", "target": "transformers.pipeline"})
    assert pin_res["success"] is True

    config_content = (tmp_path / "resync.toml").read_text(encoding="utf-8")
    assert "transformers.pipeline" in config_content
    assert "[[pin]]" in config_content

    exc_res = apply_dashboard_decision(tmp_path, {"action": "exception", "target": "requests.get"})
    assert exc_res["success"] is True
    config_content = (tmp_path / "resync.toml").read_text(encoding="utf-8")
    assert "requests.get" in config_content
    assert "[[exception]]" in config_content


def test_apply_dashboard_decision_invalid(tmp_path: Path) -> None:
    res = apply_dashboard_decision(tmp_path, {})
    assert res["success"] is False


def test_render_dashboard_html(tmp_path: Path) -> None:
    html = render_dashboard_html(tmp_path)
    assert "<!DOCTYPE html>" in html
    assert "Resync Engine" in html
    assert "#0b0f19" in html
    assert "JetBrains Mono" in html
    assert "Pending Compatibility Decisions" in html


def test_dashboard_routes_integration(tmp_path: Path) -> None:
    server = MCPServer(name="resync-test", version="0.1.0")
    attach_dashboard(server, tmp_path)

    app = server.streamable_http_app(stateless_http=True)
    client = TestClient(app)

    # Root redirect
    resp_root = client.get("/", follow_redirects=False)
    assert resp_root.status_code == 307
    assert resp_root.headers["location"] == "/dashboard"

    # Dashboard UI
    resp_ui = client.get("/dashboard")
    assert resp_ui.status_code == 200
    assert "Resync Engine" in resp_ui.text

    # Status API
    resp_status = client.get("/api/dashboard/status")
    assert resp_status.status_code == 200
    data = resp_status.json()
    assert "kpis" in data

    # Decisions API
    resp_decisions = client.get("/api/dashboard/decisions")
    assert resp_decisions.status_code == 200
    assert isinstance(resp_decisions.json(), list)

    # Apply Decision API
    resp_apply = client.post("/api/dashboard/decisions/apply", json={"action": "pin", "target": "my.symbol"})
    assert resp_apply.status_code == 200
    assert resp_apply.json()["success"] is True


def test_dashboard_seeded_honors_pins_posix_paths_and_safe_mixed_sync(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from datetime import date

    from resync.config import loader as config_loader
    from resync.config.schema import Exception_, Pin
    from resync.knowledge import store
    from resync.knowledge.seed_data import SEED_RECORDS

    monkeypatch.setattr(store, "embed_document", lambda _text: [0.0] * store.EMBEDDING_DIM)
    db_path = store.default_db_path(tmp_path)
    db_path.parent.mkdir(parents=True)
    table = store.get_or_create_table(store.connect(db_path))
    store.upsert(table, SEED_RECORDS)

    sub = tmp_path / "pkg"
    sub.mkdir()
    sample = sub / "train.py"
    sample.write_text(
        "from transformers import TrainingArguments, AutoModelWithLMHead\n"
        "args = TrainingArguments(no_cuda=True)\n"
        "m = AutoModelWithLMHead.from_pretrained('gpt2')\n",
        encoding="utf-8",
    )

    decisions = get_dashboard_decisions(tmp_path)
    assert any(d["target"] == "transformers.TrainingArguments" for d in decisions)
    assert any(d["target"] == "transformers.AutoModelWithLMHead" and not d["is_mechanical"] for d in decisions)
    ta = next(d for d in decisions if d["target"] == "transformers.TrainingArguments")
    assert ta["file"] == "pkg/train.py"
    assert ta["line"] == 2
    assert "use_cpu=True" in ta["diff"]

    # Render HTML should use Ready (N records) and dataset attributes instead of backslash JS literals
    html = render_dashboard_html(tmp_path)
    assert "Ready (" in html
    assert "handleCardAction(this)" in html

    # Path traversal is rejected
    bad_sync = apply_dashboard_decision(tmp_path, {"action": "sync", "target": "x.y", "file": "../outside.py"})
    assert bad_sync["success"] is False

    # Syncing mixed RENAME+MERGE symbol applies mechanical fix cleanly without crashing
    sync_res = apply_dashboard_decision(
        tmp_path,
        {"action": "sync", "target": "transformers.TrainingArguments", "file": "pkg/train.py"},
    )
    assert sync_res["success"] is True
    assert "use_cpu=True" in sample.read_text(encoding="utf-8")

    # Non-mechanical symbol refuses mechanical sync cleanly
    non_mech_sync = apply_dashboard_decision(
        tmp_path,
        {"action": "sync", "target": "transformers.AutoModelWithLMHead", "file": "pkg/train.py"},
    )
    assert non_mech_sync["success"] is False

    # Expired exception does NOT hide AutoModelWithLMHead; file-level active exception DOES hide it
    config_loader.persist_exception(
        tmp_path,
        Exception_(path="transformers.AutoModelWithLMHead", reason="old", expires=date(2020, 1, 1)),
    )
    assert any(d["target"] == "transformers.AutoModelWithLMHead" for d in get_dashboard_decisions(tmp_path))

    config_loader.persist_pin(tmp_path, Pin(package="transformers", max_version="4.50.0", reason="frozen"))
    assert get_dashboard_decisions(tmp_path) == []
