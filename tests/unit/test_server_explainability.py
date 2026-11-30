"""Unit tests for server explainability, decomposed trust breakdown, options, and new MCP tools."""

from __future__ import annotations

from pathlib import Path

import httpx

from resync.knowledge.schema import KnowledgeRecord, RecordSource, RuleType
from resync.server.patch_verification import PatchVerificationOutcome, verify_patch_equivalence
from resync.server.tools import (
    VerificationOutcome,
    _build_trust_breakdown,
    _format_markdown_card,
    _make_package_options,
    _make_symbol_options,
    clear_package_cache,
    explain_change,
    get_compatibility_report,
    verify_package,
)


def test_make_package_options_generates_remediation_actions() -> None:
    ok_opts = _make_package_options("requests", VerificationOutcome.OK, "2.31.0")
    assert any(o["action"] == "Sync" for o in ok_opts)

    advisory_opts = _make_package_options("vulnerable-pkg", VerificationOutcome.ADVISORY_FLAGGED)
    actions = {o["action"] for o in advisory_opts}
    assert {"Shift", "Pin", "Exception"}.issubset(actions)


def test_make_symbol_options_generates_remediation_actions() -> None:
    opts = _make_symbol_options("transformers.pipeline", VerificationOutcome.SYMBOL_DEPRECATED, "token")
    actions = {o["action"] for o in opts}
    assert {"Sync", "Shift", "Pin", "Exception"}.issubset(actions)
    sync_opt = next(o for o in opts if o["action"] == "Sync")
    assert "token" in sync_opt["description"]


def test_build_trust_breakdown_structure() -> None:
    tb_ok = _build_trust_breakdown(VerificationOutcome.OK)
    assert tb_ok["overall"] == 1.0
    assert tb_ok["rule_match"] == 1.0
    assert tb_ok["test_suite"] == 1.0
    assert tb_ok["differential_equivalence"] == 1.0
    assert tb_ok["source_citation"] == 1.0
    assert tb_ok["verdict"] == "Safe / Clean"

    record = KnowledgeRecord(
        package="testpkg",
        ecosystem="pypi",
        old_symbol="testpkg.foo",
        new_symbol="testpkg.bar",
        from_version="1.0.0",
        to_version="2.0.0",
        rule_type=RuleType.RENAME,
        source=RecordSource.CHANGELOG_EXTRACT,
        confidence=0.95,
    )
    tb_rec = _build_trust_breakdown(VerificationOutcome.SYMBOL_DEPRECATED, [record])
    assert 0.0 <= tb_rec["overall"] <= 1.0
    assert "verdict" in tb_rec


def test_format_markdown_card_rendering() -> None:
    md = _format_markdown_card(
        title="Package: requests",
        outcome=VerificationOutcome.OK,
        detail="Package verified on PyPI",
        explanation="Safe dependency with 0 advisories.",
        options=[{"action": "Sync", "title": "Add", "description": "Add package", "command": "uv add requests"}],
        trust_breakdown={
            "overall": 1.0,
            "verdict": "Safe",
            "rule_match": 1.0,
            "test_suite": 1.0,
            "differential_equivalence": 1.0,
            "source_citation": 1.0,
        },
    )
    assert "### 🟢 `VERIFIED` Package: requests" in md
    assert "**Trust Score**: `1.00 / 1.00`" in md
    assert "**[Sync]** **Add**" in md


def test_verify_package_enriches_result(tmp_path: Path) -> None:
    clear_package_cache()
    mock_transport = httpx.MockTransport(
        lambda request: (
            httpx.Response(200, json={"info": {"version": "2.31.0"}})
            if "pypi.org" in str(request.url)
            else httpx.Response(200, json={"vulns": []})
        )
    )
    client = httpx.Client(transport=mock_transport)
    result = verify_package("requests", "pypi", tmp_path, client=client)
    assert result.outcome == VerificationOutcome.OK
    assert result.explanation is not None
    assert len(result.options) > 0
    assert result.trust_breakdown is not None
    assert result.markdown_display is not None
    assert "🟢 `VERIFIED`" in result.markdown_display


def test_explain_change_and_compatibility_report(tmp_path: Path) -> None:
    clear_package_cache()
    mock_transport = httpx.MockTransport(
        lambda request: (
            httpx.Response(200, json={"info": {"version": "1.0.0"}})
            if "pypi.org" in str(request.url)
            else httpx.Response(200, json={"vulns": []})
        )
    )
    client = httpx.Client(transport=mock_transport)
    # Patch httpx.Client default
    orig_client = httpx.Client

    def _client_factory(*args: object, **kwargs: object) -> httpx.Client:
        return client

    httpx.Client = _client_factory  # type: ignore[misc]
    try:
        data = explain_change("requests", tmp_path)
        assert data["target"] == "requests"
        assert data["kind"] == "package"
        assert "explanation" in data
        assert "trust_breakdown" in data
        assert "options" in data

        report = get_compatibility_report(["requests"], tmp_path)
        assert report["summary"]["total"] == 1
        assert "markdown_display" in report
    finally:
        httpx.Client = orig_client  # type: ignore[misc]
        clear_package_cache()


def test_verify_patch_equivalence_enriches_result(tmp_path: Path) -> None:
    old_source = "foo(x=1)"
    new_source = "def syntax_error("
    res = verify_patch_equivalence("any.func", old_source, new_source, "1.0.0", tmp_path)
    assert res.outcome == PatchVerificationOutcome.INVALID_SYNTAX
    assert res.explanation is not None
    assert res.diff_preview is not None
    assert res.trust_breakdown is not None
    assert res.markdown_display is not None
    assert "🔴 `SYNTAX ERROR`" in res.markdown_display


def test_version_already_changed_supports_bare_ingested_versions_and_v_prefix() -> None:
    from resync.server.tools import _version_already_changed

    assert _version_already_changed("4.35.0", "4.32.0") is True
    assert _version_already_changed("v4.31.0", "4.32.0") is False
    assert _version_already_changed("v2.0.0", "v2.0.0") is True
    assert _version_already_changed("latest", ">=4.32.0") is None
    assert _version_already_changed("5.0.1", "main") is None


def test_npm_and_crates_options_use_native_ecosystem_install_commands() -> None:
    npm_opts = _make_package_options("@types/node", VerificationOutcome.OK, "22.0.0", ecosystem="npm")
    assert npm_opts[0]["command"] == "npm install @types/node@22.0.0"

    crates_opts = _make_package_options("serde", VerificationOutcome.OK, "1.0.0", ecosystem="crates")
    assert crates_opts[0]["command"] == "cargo add serde@1.0.0"


def test_verify_package_npm_scoped_fallback_and_pypi_extras(tmp_path: Path) -> None:
    clear_package_cache()
    npm_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda req: (
                httpx.Response(404)
                if req.url.path.endswith("/latest")
                else (
                    httpx.Response(200, json={"dist-tags": {"latest": "22.1.0"}})
                    if "registry.npmjs.org" in str(req.url)
                    else httpx.Response(200, json={"vulns": []})
                )
            )
        )
    )
    npm_res = verify_package("@types/node", "npm", tmp_path, client=npm_client)
    assert npm_res.outcome == VerificationOutcome.OK
    assert npm_res.options[0]["command"] == "npm install @types/node@22.1.0"

    pypi_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda req: (
                httpx.Response(200, json={"info": {"version": "0.115.0"}})
                if req.url.path == "/pypi/fastapi/json"
                else httpx.Response(200, json={"vulns": []})
            )
        )
    )
    pypi_res = verify_package("fastapi[standard]", "pypi", tmp_path, client=pypi_client)
    assert pypi_res.outcome == VerificationOutcome.OK
    assert pypi_res.options[0]["command"] == "uv add fastapi==0.115.0"
    clear_package_cache()


def test_check_symbol_exists_unseeded_fails_closed_without_creating_db(tmp_path: Path) -> None:
    from resync.server.tools import check_symbol_exists

    res = check_symbol_exists("transformers.TrainingArguments", "5.0.1", tmp_path)
    assert res.outcome == VerificationOutcome.CHECK_UNAVAILABLE
    assert "resync seed" in res.detail
    assert not (tmp_path / ".resync").exists()


def test_explain_change_handles_ecosystem_prefixes_lockfile_pins_and_unpinned_symbols(tmp_path: Path) -> None:
    from resync.knowledge import store
    from resync.knowledge.seed_data import SEED_RECORDS

    orig_embed = store.embed_document
    store.embed_document = lambda _text: [0.0] * store.EMBEDDING_DIM  # type: ignore[assignment]
    try:
        db_path = store.default_db_path(tmp_path)
        db_path.parent.mkdir(parents=True)
        table = store.get_or_create_table(store.connect(db_path))
        store.upsert(table, SEED_RECORDS)

        # Unpinned symbol without lockfile should explain all known changes rather than claiming 'OK at latest'
        unpinned = explain_change("transformers.TrainingArguments", tmp_path)
        assert unpinned["outcome"] == "symbol_deprecated"
        assert "no_cuda" in unpinned["detail"]

        # With lockfile present, resolved_version is picked up automatically
        (tmp_path / "uv.lock").write_text('[[package]]\nname = "transformers"\nversion = "5.0.1"\n')
        resolved = explain_change("transformers.TrainingArguments", tmp_path)
        assert resolved["resolved_version"] == "5.0.1"
        assert resolved["outcome"] == "symbol_deprecated"

        # Method-level lookup resolves class-level record
        method_res = explain_change(
            "transformers.AutoModelForVision2Seq.from_pretrained", tmp_path, pinned_version="5.0.1"
        )
        assert method_res["outcome"] == "symbol_deprecated"
        assert "AutoModelForImageTextToText" in method_res["detail"]
    finally:
        store.embed_document = orig_embed  # type: ignore[assignment]


def test_explain_change_treats_scoped_and_manifest_dotted_packages_as_packages(tmp_path: Path) -> None:
    clear_package_cache()
    (tmp_path / "pyproject.toml").write_text('[project]\ndependencies = ["ruamel.yaml>=0.18"]\n')
    orig_client = httpx.Client
    mock_transport = httpx.MockTransport(
        lambda req: (
            httpx.Response(200, json={"info": {"version": "0.18.6"}})
            if "pypi.org" in str(req.url)
            else (
                httpx.Response(200, json={"version": "22.0.0"})
                if "registry.npmjs.org" in str(req.url)
                else httpx.Response(200, json={"vulns": []})
            )
        )
    )
    httpx.Client = lambda *a, **kw: orig_client(transport=mock_transport)  # type: ignore[misc,assignment]
    try:
        yaml_report = explain_change("ruamel.yaml", tmp_path)
        assert yaml_report["kind"] == "package"
        assert yaml_report["outcome"] == "ok"

        npm_report = explain_change("@types/node", tmp_path)
        assert npm_report["kind"] == "package"
        assert npm_report["ecosystem"] == "npm"

        go_report = explain_change("github.com/gin-gonic/gin", tmp_path)
        assert go_report["kind"] == "package"
        assert go_report["ecosystem"] == "go"
    finally:
        httpx.Client = orig_client  # type: ignore[misc]
        clear_package_cache()


def test_verify_patch_equivalence_catches_partial_fixes_and_import_aliases(tmp_path: Path) -> None:
    from resync.knowledge import store
    from resync.knowledge.seed_data import SEED_RECORDS

    orig_embed = store.embed_document
    store.embed_document = lambda _text: [0.0] * store.EMBEDDING_DIM  # type: ignore[assignment]
    try:
        # Missing DB does not create .resync directory
        missing_res = verify_patch_equivalence("transformers.TrainingArguments", "x=1", "x=2", "5.0.1", tmp_path)
        assert missing_res.outcome == PatchVerificationOutcome.NO_KNOWN_CHANGE
        assert not (tmp_path / ".resync").exists()

        db_path = store.default_db_path(tmp_path)
        db_path.parent.mkdir(parents=True)
        table = store.get_or_create_table(store.connect(db_path))
        store.upsert(table, SEED_RECORDS)

        # Partial fix: fixed no_cuda but forgot push_to_hub_token
        partial = verify_patch_equivalence(
            "transformers.TrainingArguments",
            "TrainingArguments(no_cuda=True, push_to_hub_token='tok')",
            "TrainingArguments(use_cpu=True, push_to_hub_token='tok')",
            "5.0.1",
            tmp_path,
        )
        assert partial.outcome == PatchVerificationOutcome.DOES_NOT_MATCH_KNOWN_CHANGE
        assert "push_to_hub_token" in partial.detail

        # Retained old parameter alongside new parameter must also fail
        duplicate_old = verify_patch_equivalence(
            "transformers.TrainingArguments",
            "TrainingArguments(no_cuda=True)",
            "TrainingArguments(use_cpu=True, no_cuda=True)",
            "5.0.1",
            tmp_path,
        )
        assert duplicate_old.outcome == PatchVerificationOutcome.DOES_NOT_MATCH_KNOWN_CHANGE

        # Import-level AST alias rename is verified cleanly
        import_fix = verify_patch_equivalence(
            "transformers.AutoModelForVision2Seq",
            "from transformers import AutoModelForVision2Seq",
            "from transformers import AutoModelForImageTextToText",
            "5.0.1",
            tmp_path,
        )
        assert import_fix.outcome == PatchVerificationOutcome.LIKELY_CORRECT
        assert (
            "-from transformers import AutoModelForVision2Seq\n+from transformers import AutoModelForImageTextToText"
            in (import_fix.diff_preview or "")
        )
    finally:
        store.embed_document = orig_embed  # type: ignore[assignment]


def test_explain_change_routes_free_text_and_rust_symbols_and_respects_confidence(tmp_path: Path) -> None:
    from resync.knowledge import store
    from resync.knowledge.seed_data import SEED_RECORDS
    from resync.server.tools import check_symbol_exists

    orig_embed_doc = store.embed_document
    orig_embed_qry = store.embed_query
    store.embed_document = lambda _t: [0.0] * store.EMBEDDING_DIM  # type: ignore[assignment]
    store.embed_query = lambda _t: [0.0] * store.EMBEDDING_DIM  # type: ignore[assignment]
    try:
        # Unseeded free-text query returns CHECK_UNAVAILABLE instead of calling PyPI
        unseeded_q = explain_change("why did use_auth_token break?", tmp_path)
        assert unseeded_q["kind"] == "query"
        assert unseeded_q["outcome"] == "check_unavailable"

        db_path = store.default_db_path(tmp_path)
        db_path.parent.mkdir(parents=True)
        table = store.get_or_create_table(store.connect(db_path))
        rust_rec = KnowledgeRecord(
            package="serde",
            ecosystem="crates",
            old_symbol="serde::old_fn",
            new_symbol="serde::new_fn",
            from_version="<1.0.5",
            to_version=">=1.0.5",
            rule_type=RuleType.RENAME,
            source=RecordSource.CHANGELOG_EXTRACT,
            confidence=0.98,
        )
        store.upsert(table, [*SEED_RECORDS, rust_rec])

        # Free-text query succeeds locally via LanceDB hybrid search
        q_res = explain_change("use_auth_token deprecated in transformers", tmp_path)
        assert q_res["kind"] == "query"
        assert q_res["outcome"] in ("symbol_deprecated", "symbol_removed", "ok")

        # Rust `::` qualified symbol works both directly and via explain_change
        rust_check = check_symbol_exists("serde::old_fn", "1.0.5", tmp_path)
        assert rust_check.outcome == VerificationOutcome.SYMBOL_DEPRECATED
        assert rust_check.suggested_replacement_raw == "serde::new_fn"

        rust_explain = explain_change("serde::old_fn", tmp_path, pinned_version="1.0.5", ecosystem="crates")
        assert rust_explain["kind"] == "symbol"
        assert rust_explain["outcome"] == "symbol_deprecated"

        # Custom resync.toml [confidence] threshold changes mechanical vs semantic tier routing
        (tmp_path / "resync.toml").write_text("[confidence]\nauto_apply_above = 0.90\n")
        sym_check = check_symbol_exists("transformers.AutoModelForVision2Seq", "5.0.0", tmp_path)
        assert sym_check.verification_tier == "compile_check"
    finally:
        store.embed_document = orig_embed_doc  # type: ignore[assignment]
        store.embed_query = orig_embed_qry  # type: ignore[assignment]
