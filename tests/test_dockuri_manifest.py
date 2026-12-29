from __future__ import annotations

import importlib
import json
import re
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


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "string":
        return isinstance(value, str)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    msg = f"Unsupported schema type: {expected!r}"
    raise AssertionError(msg)


def _validate_subset(instance: Any, schema: dict[str, Any], path: str = "$") -> None:
    if "const" in schema:
        expected = schema["const"]
        if type(instance) is not type(expected) or instance != expected:
            raise ValueError(f"{path}: expected const {expected!r}, got {instance!r}")
    if "enum" in schema and not any(
        type(instance) is type(opt) and instance == opt for opt in schema["enum"]
    ):
        raise ValueError(f"{path}: {instance!r} not in enum {schema['enum']!r}")
    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_matches_type(instance, t) for t in types):
            raise ValueError(f"{path}: expected type {types!r}, got {type(instance).__name__}")
    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            raise ValueError(f"{path}: length {len(instance)} < minLength {schema['minLength']}")
        if "pattern" in schema and re.search(schema["pattern"], instance) is None:
            raise ValueError(f"{path}: {instance!r} does not match pattern {schema['pattern']!r}")
    if (
        isinstance(instance, (int, float))
        and not isinstance(instance, bool)
        and "minimum" in schema
        and instance < schema["minimum"]
    ):
        raise ValueError(f"{path}: {instance} < minimum {schema['minimum']}")
    if isinstance(instance, list) and "items" in schema:
        item_schema = schema["items"]
        for idx, item in enumerate(instance):
            _validate_subset(item, item_schema, f"{path}[{idx}]")
    if isinstance(instance, dict):
        for req in schema.get("required", []):
            if req not in instance:
                raise ValueError(f"{path}: missing required key {req!r}")
        props = schema.get("properties", {})
        additional = schema.get("additionalProperties", True)
        for key, value in instance.items():
            if key in props:
                _validate_subset(value, props[key], f"{path}.{key}")
            elif additional is False:
                raise ValueError(f"{path}: unexpected additional property {key!r}")
            elif isinstance(additional, dict):
                _validate_subset(value, additional, f"{path}.{key}")


def _validate_schema(instance: Any, schema: dict[str, Any]) -> None:
    try:
        from jsonschema import Draft202012Validator
    except ModuleNotFoundError:
        _validate_subset(instance, schema)
        return
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(instance)


def _validation_error_types() -> tuple[type[Exception], ...]:
    try:
        from jsonschema import ValidationError
    except ModuleNotFoundError:
        return (ValueError,)
    return (ValueError, ValidationError)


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

    def test_all_six_output_schemas_are_closed_and_validate_live_outputs(self) -> None:
        if str(SRC_DIR) not in sys.path:
            sys.path.insert(0, str(SRC_DIR))

        manifest = _load_manifest()
        by_id = {str(op["id"]): op for op in manifest["operations"]}
        self.assertEqual(set(by_id), EXPECTED_OPERATION_IDS)
        for op_id, op in by_id.items():
            out_schema = op.get("outputSchema")
            self.assertIsInstance(out_schema, dict, op_id)
            assert isinstance(out_schema, dict)
            if out_schema.get("type") == "object":
                self.assertIs(out_schema.get("additionalProperties"), False, op_id)
            elif out_schema.get("type") == "array":
                items = out_schema.get("items")
                self.assertIsInstance(items, dict, op_id)
                assert isinstance(items, dict)
                self.assertIs(items.get("additionalProperties"), False, op_id)

        err_types = _validation_error_types()

        from reko.ask import preview, validate_prompt_safety
        from reko.config import load_config
        from reko.reporters.json_reporter import report_to_dict
        from reko.scanner.detector import scan_file, scan_project

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            sample_py = tmp_path / "sample.py"
            sample_py.write_text(
                "def compute() -> int:\n"
                '    url = "https://example.invalid/api/v1/items"\n'
                "    return 42 + len(url)\n",
                encoding="utf-8",
            )

            # 1. scan_reko_file
            file_schema = by_id["scan_reko_file"]["outputSchema"]
            file_out = [f.model_dump(mode="json") for f in scan_file(sample_py)]
            _validate_schema(file_out, file_schema)
            with self.assertRaises(err_types):
                _validate_schema([{**file_out[0], "kind": "unknown_kind"}], file_schema)

            # 2. scan_reko_project
            proj_schema = by_id["scan_reko_project"]["outputSchema"]
            report = scan_project(tmp_path)
            proj_out = report.model_dump(mode="json")
            _validate_schema(proj_out, proj_schema)
            with self.assertRaises(err_types):
                _validate_schema({**proj_out, "extra": True}, proj_schema)

            # 3. load_reko_config
            cfg_schema = by_id["load_reko_config"]["outputSchema"]
            cfg_out = load_config(tmp_path).model_dump(mode="json")
            _validate_schema(cfg_out, cfg_schema)
            with self.assertRaises(err_types):
                _validate_schema({**cfg_out, "extra": True}, cfg_schema)

            # 4. serialize_reko_report
            rep_schema = by_id["serialize_reko_report"]["outputSchema"]
            rep_out = report_to_dict(report)
            _validate_schema(rep_out, rep_schema)
            with self.assertRaises(err_types):
                _validate_schema({**rep_out, "extra": True}, rep_schema)

            # 5. validate_reko_prompt_safety
            vp_schema = by_id["validate_reko_prompt_safety"]["outputSchema"]
            _validate_schema(validate_prompt_safety("scan project"), vp_schema)
            with self.assertRaises(err_types):
                _validate_schema("", vp_schema)

            # 6. preview_reko_ask
            pv_schema = by_id["preview_reko_ask"]["outputSchema"]
            pv_out = preview("scan project", path=tmp_path, scope_root=tmp_path)
            _validate_schema(pv_out, pv_schema)
            with self.assertRaises(err_types):
                _validate_schema({**pv_out, "executed": True}, pv_schema)
            with self.assertRaises(err_types):
                _validate_schema({**pv_out, "extra": True}, pv_schema)
