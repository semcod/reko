"""Tests for typed PL/EN reko inspection and inert extraction/plan previews."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reko import ask
from reko.cli.main import app

FIXTURES = Path(__file__).parent / "fixtures"
runner = CliRunner()


def _sample_source(tmp_path: Path) -> Path:
    source = tmp_path / "sample.py"
    source.write_text(
        'def process(value):\n'
        '    url = "https://api.example.com/v1/users"\n'
        '    if value > 42:\n'
        '        return url + "/active"\n'
        '    return 8080\n',
        encoding="utf-8",
    )
    return source


def test_native_inspection_or_preview_pl_en_parity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ask, "_apifit", lambda: (None, None))
    pl = ask.inspect("zeskanuj projekt", path=str(FIXTURES))
    en = ask.inspect("inspect project", path=str(FIXTURES))

    assert pl["schema"] == "reko.nl/v1"
    assert pl["operation"] == ask.INSPECT_OPERATION
    assert pl["source"] == "native"
    assert pl["executed"] is True
    assert pl["filesScanned"] == en["filesScanned"]
    assert pl["byKind"] == en["byKind"]
    assert [item["line"] for item in pl["findings"]] == [
        item["line"] for item in en["findings"]
    ]

    preview = ask.preview("preview extraction", file=str(FIXTURES / "sample.py"))
    assert preview["schema"] == "reko.nl/v1"
    assert preview["operation"] == ask.EXTRACT_PREVIEW_OPERATION
    assert preview["executed"] is False
    assert preview["readOnly"] is True
    assert preview["dryRun"] is True
    assert preview["effects"]["writes"] == []
    assert preview["plan"]["changes"]
    assert all(change["action"] in {"extract", "split"} for change in preview["plan"]["changes"])

    scan_preview = ask.preview("scan project", path=str(FIXTURES))
    assert scan_preview["operation"] == ask.INSPECT_OPERATION
    assert scan_preview["executed"] is False
    assert scan_preview["effects"] == {"reads": [str(FIXTURES.resolve())], "writes": []}


def test_inspection_or_preview_apifit_parity(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source = _sample_source(tmp_path)
    target = tmp_path / "constants.py"

    def fake_ask(prompt: str, reg: dict) -> dict:
        assert reg["schema"] == "wellmanifest.api-registry/v1"
        spec = ask.match_exact_intent(prompt)
        return {
            "schema": "apifit/ask/v1",
            "operation": spec.operation_id,
            "argv": list(spec.cli_argv),
            "shell": " ".join(spec.cli_argv),
            "executed": False,
        }

    def fake_ask_context(prompt: str, reg: dict, context: dict) -> dict:
        assert reg["schema"] == "wellmanifest.api-registry/v1"
        spec = ask.match_exact_intent(prompt)
        argv = ask.build_apifit_context_argv(spec, context)
        return {
            "schema": "apifit/ask/v1",
            "operation": spec.operation_id,
            "argv": argv,
            "shell": " ".join(argv),
            "executed": False,
        }

    monkeypatch.setattr(ask, "_apifit", lambda: (fake_ask, None))
    inspect_doc = ask.inspect("inspect project", path=str(FIXTURES))
    assert inspect_doc["source"] == "apifit"
    assert inspect_doc["executed"] is True

    extract_doc = ask.preview(
        "podgląd ekstrakcji",
        file=str(source),
        target=str(target),
        dry_run=True,
    )
    assert extract_doc["source"] == "apifit"
    assert extract_doc["argv"][-1] == "--dry-run"

    monkeypatch.setattr(ask, "_apifit", lambda: (fake_ask, fake_ask_context))
    extract_ctx_doc = ask.preview(
        "podgląd ekstrakcji",
        file=str(source),
        target=str(target),
        dry_run=True,
    )
    assert extract_ctx_doc["source"] == "apifit-context"
    assert extract_ctx_doc["executed"] is False
    plan_doc = ask.preview("podgląd planu", path=str(FIXTURES), output=str(tmp_path / "plan.yaml"))
    assert plan_doc["source"] == "native"
    assert plan_doc["executed"] is False


def test_inspection_or_preview_rejects_conflicting_apifit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def conflicting_ask(prompt: str, reg: dict) -> dict:
        return {
            "schema": "apifit/ask/v1",
            "operation": ask.PLAN_PREVIEW_OPERATION,
            "argv": ["reko", "plan"],
            "shell": "reko plan",
            "executed": False,
        }

    monkeypatch.setattr(ask, "_apifit", lambda: (conflicting_ask, None))
    with pytest.raises(ValueError, match="conflicting ApiFit command"):
        ask.inspect("inspect project", path=str(FIXTURES))


def test_binding_and_dry_run_parameters(tmp_path: Path) -> None:
    source = _sample_source(tmp_path)
    target = tmp_path / "constants.py"

    extract = ask.preview(
        "podgląd ekstrakcji",
        file=str(source),
        target=str(target),
        dry_run=True,
    )
    assert extract["file"] == str(source.resolve())
    assert extract["target"] == str(target.resolve())
    assert extract["dsl"] == (
        f"extract.preview dry_run=True file={source.resolve()} target={target.resolve()}"
    )
    assert extract["argv"] == [
        "reko",
        "extract",
        str(source.resolve()),
        "--target",
        str(target.resolve()),
        "--dry-run",
    ]
    assert extract["wouldModify"] == [str(source.resolve()), str(target.resolve())]
    assert extract["wouldCreate"] == [str(target.resolve())]
    assert extract["executed"] is False
    assert not target.exists()

    output = tmp_path / "plan.yaml"
    plan = ask.preview("podgląd planu", path=str(FIXTURES), output=str(output))
    assert plan["output"] == str(output.resolve())
    assert plan["wouldWrite"] == [str(output.resolve())]
    assert plan["effects"] == {
        "reads": [str(FIXTURES.resolve())],
        "writes": [str(output.resolve())],
    }
    assert plan["writesOutput"] is True
    assert plan["readOnly"] is False
    assert plan["executed"] is False
    assert not output.exists()


def test_binding_and_dry_run_rejects_apply_and_missing_file(tmp_path: Path) -> None:
    source = _sample_source(tmp_path)
    original = source.read_text(encoding="utf-8")

    with pytest.raises(ValueError, match="preview requires dry_run=True"):
        ask.preview("podgląd ekstrakcji", file=str(source), dry_run=False)
    with pytest.raises(ValueError, match="missing required parameter 'file'"):
        ask.preview("podgląd ekstrakcji")
    with pytest.raises(ValueError, match="negative or mutating"):
        ask.inspect("apply extraction")

    assert source.read_text(encoding="utf-8") == original


def test_malformed_paths_and_parameters_are_rejected(tmp_path: Path) -> None:
    source = _sample_source(tmp_path)
    outside = tmp_path / "outside.yaml"

    for bad_file in (
        "../escape.py",
        str(tmp_path / "missing.py"),
        str(tmp_path / "not_python.txt"),
    ):
        with pytest.raises(ValueError):
            ask.preview("podgląd ekstrakcji", file=bad_file)

    with pytest.raises(ValueError, match="parent traversal"):
        ask.preview("podgląd planu", path="../outside")
    with pytest.raises(ValueError, match="escapes scope root"):
        ask.preview("podgląd planu", path=str(FIXTURES), output=str(outside), scope_root=tmp_path)
    with pytest.raises(ValueError, match="invalid file parameter"):
        ask.preview("podgląd ekstrakcji", file="-rf.py")
    with pytest.raises(ValueError, match="unsupported parameter"):
        ask.preview("zeskanuj projekt", file=str(source))
    with pytest.raises(ValueError, match="unknown reko intent"):
        ask.preview("unknown project command")


def test_binding_and_dry_run_no_source_changes_and_cli_parity(tmp_path: Path) -> None:
    source = _sample_source(tmp_path)
    target = tmp_path / "constants.py"
    before = source.read_text(encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "ask",
            "podgląd ekstrakcji",
            "--file",
            str(source),
            "--target",
            str(target),
        ],
    )
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["operation"] == ask.EXTRACT_PREVIEW_OPERATION
    assert payload["executed"] is False
    assert source.read_text(encoding="utf-8") == before
    assert not target.exists()

    inspect_result = runner.invoke(app, ["ask", "zeskanuj projekt", "--path", str(FIXTURES)])
    assert inspect_result.exit_code == 0
    inspected = json.loads(inspect_result.stdout)
    assert inspected["operation"] == ask.INSPECT_OPERATION
    assert inspected["executed"] is True

    plan_output = tmp_path / "cli-plan.yaml"
    plan_result = runner.invoke(
        app,
        [
            "ask",
            "podgląd planu",
            "--path",
            str(FIXTURES),
            "--output",
            str(plan_output),
        ],
    )
    assert plan_result.exit_code == 0
    planned = json.loads(plan_result.stdout)
    assert planned["operation"] == ask.PLAN_PREVIEW_OPERATION
    assert planned["executed"] is False
    assert planned["wouldWrite"] == [str(plan_output.resolve())]
    assert not plan_output.exists()

    applied = runner.invoke(
        app,
        ["ask", "podgląd ekstrakcji", "--file", str(source), "--apply"],
    )
    assert applied.exit_code == 1
    assert "Błąd" in applied.stdout
    assert source.read_text(encoding="utf-8") == before

    applied_plan = runner.invoke(
        app,
        [
            "ask",
            "podgląd planu",
            "--path",
            str(FIXTURES),
            "--output",
            str(plan_output),
            "--apply",
        ],
    )
    assert applied_plan.exit_code == 1
    assert "Błąd" in applied_plan.stdout
    assert not plan_output.exists()


def test_registry_and_mcp_manifest_parity() -> None:
    reg = ask.registry()
    assert reg["schema"] == "wellmanifest.api-registry/v1"
    endpoints = {endpoint["id"]: endpoint for endpoint in reg["endpoints"]}
    assert set(endpoints) == {
        ask.INSPECT_OPERATION,
        ask.EXTRACT_PREVIEW_OPERATION,
        ask.PLAN_PREVIEW_OPERATION,
    }
    assert endpoints[ask.INSPECT_OPERATION]["readOnly"] is True
    assert endpoints[ask.EXTRACT_PREVIEW_OPERATION]["effects"] == ["read"]
    assert endpoints[ask.PLAN_PREVIEW_OPERATION]["effects"] == ["write"]
    assert endpoints[ask.PLAN_PREVIEW_OPERATION]["writesOutput"] is True

    tools = {tool["name"]: tool for tool in ask.build_mcp_tools_manifest()}
    assert {
        "nl_preview",
        "api_registry",
        "project_inspect",
        "extract_preview",
        "plan_preview",
    } <= set(tools)
    for endpoint in endpoints.values():
        assert endpoint["x-apifit-context"]
        for spec in endpoint["x-apifit-context"]:
            assert {"name", "flag", "type", "required"} <= spec.keys()
            assert spec.keys() <= {"name", "flag", "type", "required", "enum"}
        assert {item["lang"] for item in endpoint["nlIntents"]} == {"pl", "en"}


def test_real_apifit_context_parity_if_installed(tmp_path: Path) -> None:
    pytest.importorskip("apifit.context")
    source = _sample_source(tmp_path)
    target = tmp_path / "constants.py"

    inspected = ask.inspect("zeskanuj projekt", path=str(FIXTURES))
    assert inspected["source"] == "apifit-context"
    assert inspected["argv"] == ["reko", "scan", str(FIXTURES.resolve())]

    preview = ask.preview(
        "podgląd ekstrakcji",
        file=str(source),
        target=str(target),
        dry_run=True,
    )
    assert preview["source"] == "apifit-context"
    assert preview["executed"] is False
    assert preview["argv"] == [
        "reko",
        "extract",
        str(source.resolve()),
        "--target",
        str(target.resolve()),
        "--dry-run",
    ]
