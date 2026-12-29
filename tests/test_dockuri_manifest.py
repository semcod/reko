from __future__ import annotations

import importlib
import json
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src"
PKG_DIR = SRC_DIR / "reko"
MANIFEST_PATH = SRC_DIR / "dockuri.json"

EXPECTED_OPERATION_IDS = {
    "scan_reko_file",
    "scan_reko_project",
    "load_reko_config",
    "serialize_reko_report",
    "validate_reko_prompt_safety",
    "preview_reko_ask",
}
ALLOWED_EFFECTS = {"pure", "read"}


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            msg = f"Duplicate JSON key: {key}"
            raise ValueError(msg)
        result[key] = value
    return result


def _load_manifest() -> dict[str, Any]:
    raw = MANIFEST_PATH.read_text(encoding="utf-8")
    data = json.loads(raw, object_pairs_hook=_reject_duplicate_keys)
    if not isinstance(data, dict):
        msg = "Manifest root must be a JSON object"
        raise TypeError(msg)
    return data


def _resolve_runtime_ref(runtime_ref: str) -> Callable[..., Any]:
    rel_path, attr_name = runtime_ref.split(":", 1)
    target = (ROOT / rel_path).resolve()
    pkg_root = PKG_DIR.resolve()
    src_root = SRC_DIR.resolve()
    if not target.is_relative_to(pkg_root) or not target.is_file():
        msg = f"runtimeRef outside src/reko/ or missing: {runtime_ref}"
        raise AssertionError(msg)
    module_name = ".".join(target.relative_to(src_root).with_suffix("").parts)
    module = importlib.import_module(module_name)
    fn = getattr(module, attr_name)
    if not callable(fn):
        msg = f"runtimeRef target is not callable: {runtime_ref}"
        raise TypeError(msg)
    return cast(Callable[..., Any], fn)


class TestDockuriManifest(unittest.TestCase):
    def test_manifest_is_closed_pure_and_non_authoritative(self) -> None:
        manifest = _load_manifest()
        self.assertEqual(manifest.get("schema"), "wellmanifest.dockuri/manifest/v1")
        self.assertEqual(manifest.get("app"), "semcod-reko")
        self.assertEqual(manifest.get("repository"), "https://github.com/semcod/reko")
        self.assertEqual(manifest.get("authority"), "catalog_only_no_execution_grant")
        self.assertIs(manifest.get("grants_execution_authority"), False)

        operations = manifest.get("operations")
        self.assertIsInstance(operations, list)
        assert isinstance(operations, list)
        self.assertEqual(len(operations), 6)

        seen_ids: set[str] = set()
        seen_uris: set[str] = set()
        for op in operations:
            self.assertIsInstance(op, dict)
            assert isinstance(op, dict)
            op_id = op.get("id")
            uri = op.get("uri")
            effects = op.get("effects")
            schema = op.get("inputSchema")

            self.assertIsInstance(op_id, str)
            assert isinstance(op_id, str)
            self.assertNotIn(op_id, seen_ids)
            seen_ids.add(op_id)

            self.assertIsInstance(uri, str)
            assert isinstance(uri, str)
            self.assertTrue(uri.startswith("proc://semcod-reko/"))
            self.assertTrue(uri.endswith("/v1"))
            self.assertNotIn(uri, seen_uris)
            seen_uris.add(uri)

            self.assertIsInstance(effects, list)
            assert isinstance(effects, list)
            self.assertTrue(effects)
            self.assertTrue(set(effects).issubset(ALLOWED_EFFECTS))

            self.assertIsInstance(schema, dict)
            assert isinstance(schema, dict)
            self.assertEqual(schema.get("type"), "object")
            self.assertIs(schema.get("additionalProperties"), False)

        self.assertEqual(seen_ids, EXPECTED_OPERATION_IDS)

    def test_runtime_refs_resolve_and_invoke_all_six_operations(self) -> None:
        if str(SRC_DIR) not in sys.path:
            sys.path.insert(0, str(SRC_DIR))

        from reko.config import RekoConfig
        from reko.models import ScanReport

        manifest = _load_manifest()
        operations = manifest["operations"]
        callables: dict[str, Callable[..., Any]] = {
            str(op["id"]): _resolve_runtime_ref(str(op["runtimeRef"])) for op in operations
        }
        self.assertEqual(set(callables.keys()), EXPECTED_OPERATION_IDS)

        scan_file = callables["scan_reko_file"]
        scan_project = callables["scan_reko_project"]
        load_config = callables["load_reko_config"]
        serialize_report = callables["serialize_reko_report"]
        validate_prompt = callables["validate_reko_prompt_safety"]
        preview_ask = callables["preview_reko_ask"]

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            sample_py = tmp_path / "sample.py"
            sample_py.write_text(
                "def compute() -> int:\n"
                '    url = "https://example.invalid/api/v1/items"\n'
                "    return 42 + len(url)\n",
                encoding="utf-8",
            )

            file_findings = scan_file(sample_py)
            self.assertIsInstance(file_findings, list)
            self.assertTrue(file_findings)

            report = scan_project(tmp_path)
            self.assertIsInstance(report, ScanReport)
            self.assertEqual(report.files_scanned, 1)
            self.assertTrue(report.findings)

            cfg = load_config(tmp_path)
            self.assertIsInstance(cfg, RekoConfig)
            self.assertEqual(cfg.scan.min_string_length, 8)

            payload = serialize_report(report)
            self.assertIsInstance(payload, dict)
            self.assertEqual(payload.get("files_scanned"), 1)
            self.assertGreaterEqual(payload.get("total_findings", 0), 1)

            self.assertEqual(validate_prompt("scan project"), "scan project")
            with self.assertRaises(ValueError):
                validate_prompt("scan; rm -rf /")

            doc = preview_ask("scan project", path=tmp_path, scope_root=tmp_path)
            self.assertIsInstance(doc, dict)
            effects = doc.get("effects")
            self.assertIsInstance(effects, dict)
            assert isinstance(effects, dict)
            self.assertEqual(effects.get("writes"), [])
