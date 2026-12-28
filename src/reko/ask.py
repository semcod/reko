"""Typed PL/EN reko inspection and inert extraction/plan previews."""

from __future__ import annotations

import re
import shlex
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from reko.config import RekoConfig, load_config
from reko.models import (
    FindingKind,
    RefactorAction,
    RefactorChange,
    RefactorPlan,
    ScanReport,
)
from reko.refactor.extract import extract_constants
from reko.scanner.detector import scan_project

INSPECT_OPERATION = "reko.project.inspect"
EXTRACT_PREVIEW_OPERATION = "reko.extract.preview"
PLAN_PREVIEW_OPERATION = "reko.plan.preview"

_FORBIDDEN_PARAM_CHARS = ';&|$`<>\\"'
_SAFE_TEXT_RE = re.compile(r"^[\w ./\\:@+=,-]+$", re.UNICODE)
_NEGATIVE_OR_MUTATING_RE = re.compile(
    r"(?<![/\\._-])\b(?:"
    r"nie|bez|anuluj|zatrzymaj|pomin|wylacz|usun|skasuj|zmien|nadpisz|zapisz|edytuj|napraw|"
    r"don't|dont|do\s+not|not|never|without|skip|cancel|stop|disable|delete|remove|drop|rm|"
    r"write|modify|mutate|fix|patch|edit|apply|commit|push|merge"
    r")\b(?![/\\._-])",
    re.IGNORECASE,
)
_COMPOUND_CONNECTOR_RE = re.compile(
    r"(?<![/\\._-])\b(?:and|or|then|also|plus|i|oraz|albo|lub|potem|nastepnie)\b(?![/\\._-])",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ParamSpec:
    """Typed parameter metadata mapped to CLI flags and ApiFit context."""

    name: str
    flag: str
    param_type: str
    description: str
    required: bool = False
    default: Any = None
    kind: str = "string"
    positional: bool = False

    def to_apifit_context(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "flag": self.flag,
            "type": self.param_type,
            "required": self.required,
        }

    def to_json_schema(self) -> dict[str, Any]:
        schema: dict[str, Any] = {
            "type": self.param_type,
            "description": self.description,
        }
        if self.default is not None:
            schema["default"] = self.default
        return schema


@dataclass(frozen=True)
class OperationSpec:
    """Single source of truth for a bounded reko inspection or preview operation."""

    operation_id: str
    entity: str
    operation: str
    mcp_name: str
    title: str
    description: str
    cli_argv: tuple[str, ...]
    pl_phrases: tuple[str, ...]
    en_phrases: tuple[str, ...]
    params: tuple[ParamSpec, ...]
    read_only: bool = True
    effects: tuple[str, ...] = ("read",)
    requires_confirmation: bool = False
    writes_output: bool = False

    @property
    def dsl_key(self) -> str:
        return f"{self.entity}.{self.operation}"


_OPERATIONS: tuple[OperationSpec, ...] = (
    OperationSpec(
        operation_id=INSPECT_OPERATION,
        entity="project",
        operation="inspect",
        mcp_name="project_inspect",
        title="project inspect",
        description="Read-only scan of a project for hardcoded values and inline structures.",
        cli_argv=("reko", "scan"),
        pl_phrases=(
            "zeskanuj projekt",
            "skanuj projekt",
            "zbadaj projekt",
            "przeanalizuj projekt",
            "inspekcja projektu",
        ),
        en_phrases=(
            "scan project",
            "inspect project",
            "analyze project",
        ),
        params=(
            ParamSpec(
                name="path",
                flag="--path",
                param_type="string",
                description="Project directory to scan",
                default=".",
                kind="path",
                positional=True,
            ),
        ),
    ),
    OperationSpec(
        operation_id=EXTRACT_PREVIEW_OPERATION,
        entity="extract",
        operation="preview",
        mcp_name="extract_preview",
        title="extract preview",
        description="Inert dry-run preview of constant extraction for one Python source file.",
        cli_argv=("reko", "extract"),
        pl_phrases=(
            "podgląd ekstrakcji",
            "podglad ekstrakcji",
            "podejrzyj ekstrakcję",
            "podejrzyj ekstrakcje",
            "zaplanuj ekstrakcję",
            "zaplanuj ekstrakcje",
            "wyświetl ekstrakcję",
            "wyswietl ekstrakcje",
        ),
        en_phrases=(
            "preview extraction",
            "preview extract",
            "plan extraction",
            "show extraction",
        ),
        params=(
            ParamSpec(
                name="file",
                flag="--file",
                param_type="string",
                description="Python source file to preview",
                required=True,
                kind="file",
                positional=True,
            ),
            ParamSpec(
                name="target",
                flag="--target",
                param_type="string",
                description="Target module for extracted constants",
                default=None,
                kind="target",
            ),
            ParamSpec(
                name="dry_run",
                flag="--dry-run",
                param_type="boolean",
                description="Preview only; apply is never exposed by this preview",
                default=True,
                kind="boolean",
            ),
        ),
    ),
    OperationSpec(
        operation_id=PLAN_PREVIEW_OPERATION,
        entity="plan",
        operation="preview",
        mcp_name="plan_preview",
        title="plan preview",
        description="Inert preview of a refactor plan whose native command writes an output file.",
        cli_argv=("reko", "plan"),
        pl_phrases=(
            "podgląd planu",
            "podglad planu",
            "podejrzyj plan",
            "zaplanuj refaktoryzację",
            "zaplanuj refaktoryzacje",
        ),
        en_phrases=(
            "preview plan",
            "plan refactoring",
            "preview refactor plan",
        ),
        params=(
            ParamSpec(
                name="path",
                flag="--path",
                param_type="string",
                description="Project directory to plan",
                default=".",
                kind="path",
                positional=True,
            ),
            ParamSpec(
                name="output",
                flag="--output",
                param_type="string",
                description="Plan output file written by the native plan command",
                default="reko-plan.yaml",
                kind="output",
            ),
        ),
        read_only=False,
        effects=("write",),
        requires_confirmation=True,
        writes_output=True,
    ),
)

_OPERATIONS_BY_ID = {spec.operation_id: spec for spec in _OPERATIONS}
_OPERATIONS_BY_DSL = {spec.dsl_key: spec for spec in _OPERATIONS}
_OPERATIONS_BY_MCP = {spec.mcp_name: spec for spec in _OPERATIONS}


def fold(text: str) -> str:
    """Fold Polish and Unicode text consistently with ApiFit phrase matching."""
    plain = unicodedata.normalize("NFD", text.casefold().replace("ł", "l"))
    return "".join(ch for ch in plain if not unicodedata.combining(ch))


def get_operations() -> tuple[OperationSpec, ...]:
    return _OPERATIONS


def get_operation_by_id(operation_id: str) -> OperationSpec | None:
    return _OPERATIONS_BY_ID.get(operation_id)


def get_operation_by_dsl(entity: str, operation: str) -> OperationSpec | None:
    return _OPERATIONS_BY_DSL.get(f"{entity.lower()}.{operation.lower()}")


def get_operation_by_mcp_name(mcp_name: str) -> OperationSpec | None:
    return _OPERATIONS_BY_MCP.get(mcp_name)


def registry() -> dict[str, Any]:
    """Return the typed `wellmanifest.api-registry/v1` document for reko."""
    endpoints = []
    for spec in _OPERATIONS:
        endpoints.append(
            {
                "id": spec.operation_id,
                "service": "reko",
                "title": spec.title,
                "protocol": "cli",
                "readOnly": spec.read_only,
                "effects": list(spec.effects),
                "requiresConfirmation": spec.requires_confirmation,
                "previewOnly": True,
                "writesOutput": spec.writes_output,
                "parameters": [],
                "cli": {
                    "binary": "reko",
                    "commandTemplate": " ".join(spec.cli_argv),
                },
                "nlIntents": [
                    {"lang": "pl", "phrases": list(spec.pl_phrases)},
                    {"lang": "en", "phrases": list(spec.en_phrases)},
                ],
                "x-apifit-context": [param.to_apifit_context() for param in spec.params],
            }
        )
    return {
        "schema": "wellmanifest.api-registry/v1",
        "version": "1.0.0",
        "services": [{"id": "reko", "name": "Reko", "protocol": "cli"}],
        "endpoints": endpoints,
    }


def build_mcp_tools_manifest() -> list[dict[str, Any]]:
    read_annotations = {
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
    }
    tools: list[dict[str, Any]] = [
        {
            "name": "nl_preview",
            "description": (
                "Return an inert PL/EN reko inspection or preview without executing writes."
            ),
            "annotations": dict(read_annotations),
            "inputSchema": {
                "type": "object",
                "required": ["prompt"],
                "additionalProperties": False,
                "properties": {
                    "prompt": {"type": "string", "description": "Exact PL/EN utterance"},
                    "path": {"type": "string", "description": "Project directory"},
                    "file": {"type": "string", "description": "Python source file"},
                    "target": {"type": "string", "description": "Target constants module"},
                    "dry_run": {"type": "boolean", "default": True},
                    "output": {"type": "string", "description": "Plan output file"},
                },
            },
        },
        {
            "name": "api_registry",
            "description": "Return the typed wellmanifest.api-registry/v1 contract for reko.",
            "annotations": dict(read_annotations),
            "inputSchema": {
                "type": "object",
                "additionalProperties": False,
                "properties": {},
            },
        },
    ]
    for spec in _OPERATIONS:
        properties = {param.name: param.to_json_schema() for param in spec.params}
        required = [param.name for param in spec.params if param.required]
        schema: dict[str, Any] = {
            "type": "object",
            "additionalProperties": False,
            "properties": properties,
        }
        if required:
            schema["required"] = required
        tools.append(
            {
                "name": spec.mcp_name,
                "description": spec.description,
                "annotations": dict(read_annotations),
                "inputSchema": schema,
            }
        )
    return tools


def validate_prompt_safety(prompt: str) -> str:
    """Validate that a prompt is one safe, bounded, non-compound request."""
    if (
        not isinstance(prompt, str)
        or not 0 < len(prompt) <= 512
        or not prompt.isprintable()
        or any(ch in prompt for ch in _FORBIDDEN_PARAM_CHARS)
    ):
        raise ValueError("expected one bounded natural-language command")

    stripped = prompt.strip()
    if not stripped:
        raise ValueError("empty natural-language command")
    if "," in stripped:
        raise ValueError("compound requests are not supported")

    folded = fold(stripped.removesuffix("?"))
    if _NEGATIVE_OR_MUTATING_RE.search(folded):
        raise ValueError("negative or mutating requests are not supported")
    if _COMPOUND_CONNECTOR_RE.search(folded):
        raise ValueError("compound requests are not supported")
    return stripped


def _strip_polite_prefix(prompt: str) -> tuple[str, ...]:
    words = prompt.strip().removesuffix("?").strip().split()
    if words and fold(words[0]) in ("prosze", "please"):
        words = words[1:]
    return tuple(words)


def match_exact_intent(prompt: str) -> OperationSpec:
    """Match a whole PL/EN utterance against registered reko operations."""
    validate_prompt_safety(prompt)
    words = _strip_polite_prefix(prompt)
    if not words:
        raise ValueError("unknown reko intent")

    phrase = fold(" ".join(words))
    matches = [
        spec
        for spec in _OPERATIONS
        if any(phrase == fold(alias) for alias in (*spec.pl_phrases, *spec.en_phrases))
    ]
    if not matches:
        raise ValueError("unknown reko intent")
    if len(matches) != 1:
        raise ValueError("ambiguous reko intent")
    return matches[0]


def _validate_path_scope(raw_text: str, scope_root: str | Path) -> None:
    root = Path(scope_root).resolve()
    raw_path = Path(raw_text)
    candidate = raw_path if raw_path.is_absolute() else (root / raw_path)

    if not raw_path.is_absolute():
        current = root
        for part in raw_path.parts:
            if part in ("", "."):
                continue
            current = current / part
            if current.is_symlink():
                raise ValueError("target path must not traverse or point to a symlink")
    else:
        if candidate.is_symlink():
            raise ValueError("target path must not be a symlink")
        if raw_path.parent != raw_path and raw_path.parent.is_symlink():
            raise ValueError("target path parent must not be a symlink")

    resolved = candidate.resolve()
    if not resolved.is_relative_to(root):
        raise ValueError(f"path '{raw_text}' escapes scope root")


def validate_param_value(
    param: ParamSpec,
    raw_value: Any,
    *,
    scope_root: str | Path | None = None,
    allow_path_obj: bool = True,
) -> Any:
    """Validate one typed argument according to its ParamSpec."""
    if param.kind == "boolean":
        if type(raw_value) is not bool:
            raise ValueError(f"invalid {param.name}: expected boolean")
        return raw_value

    if isinstance(raw_value, Path):
        if not allow_path_obj:
            raise ValueError(f"invalid {param.name}: expected string")
        text = str(raw_value)
    elif isinstance(raw_value, str):
        text = raw_value
    else:
        raise ValueError(f"invalid {param.name}: expected string")

    if (
        not text
        or len(text) > 512
        or "\x00" in text
        or not text.isprintable()
        or text.startswith(("-", "@"))
        or any(ch in text for ch in _FORBIDDEN_PARAM_CHARS)
        or not _SAFE_TEXT_RE.fullmatch(text)
    ):
        raise ValueError(f"invalid {param.name} parameter")

    if param.kind in ("path", "file", "target", "output"):
        posix_parts = PurePosixPath(text.replace("\\", "/")).parts
        if ".." in Path(text).parts or ".." in posix_parts:
            raise ValueError(f"invalid {param.name}: parent traversal '..' is not allowed")
        if param.kind == "file" and PurePosixPath(text.replace("\\", "/")).suffix != ".py":
            raise ValueError(f"invalid {param.name}: expected a .py file")
        if scope_root is not None:
            _validate_path_scope(text, scope_root)
        return text

    return text


def validate_arguments(
    spec: OperationSpec,
    raw_args: dict[str, Any],
    *,
    scope_root: str | Path | None = None,
    allow_path_obj: bool = True,
) -> dict[str, Any]:
    """Validate an argument dict against a typed OperationSpec."""
    if not isinstance(raw_args, dict):
        raise ValueError("arguments must be a dictionary")

    by_name = {param.name: param for param in spec.params}
    provided = {key: value for key, value in raw_args.items() if value is not None}
    extra = sorted(set(provided) - set(by_name))
    if extra:
        raise ValueError(f"unsupported parameter(s) for {spec.dsl_key}: {', '.join(extra)}")

    validated: dict[str, Any] = {}
    for param in spec.params:
        if param.name not in provided:
            if param.required:
                raise ValueError(f"missing required parameter '{param.name}' for {spec.dsl_key}")
            continue
        validated[param.name] = validate_param_value(
            param,
            provided[param.name],
            scope_root=scope_root,
            allow_path_obj=allow_path_obj,
        )
    return validated


def build_cli_argv(spec: OperationSpec, validated_args: dict[str, Any]) -> list[str]:
    """Build deterministic CLI argv matching `apifit.context.ask_context` ordering."""
    argv = list(spec.cli_argv)
    for param in spec.params:
        if param.name not in validated_args:
            continue
        value = validated_args[param.name]
        if param.kind == "boolean":
            if value:
                argv.append(param.flag)
            continue
        if param.positional:
            argv.append(str(value))
        else:
            argv.extend([param.flag, str(value)])
    return argv


def _to_dsl(spec: OperationSpec, validated_args: dict[str, Any]) -> str:
    parts = [spec.dsl_key]
    for key in sorted(validated_args):
        parts.append(f"{key}={validated_args[key]}")
    return " ".join(parts)


def _apifit() -> tuple[Callable[..., dict[str, Any]] | None, Callable[..., dict[str, Any]] | None]:
    try:
        from apifit.ask import ask
    except ModuleNotFoundError as exc:
        if exc.name not in ("apifit", "apifit.ask"):
            raise
        return None, None
    try:
        from apifit.context import ask_context
    except ModuleNotFoundError as exc:
        if exc.name != "apifit.context":
            raise
        ask_context = None
    return ask, ask_context


def build_apifit_context_argv(
    spec: OperationSpec, validated_args: dict[str, Any]
) -> list[str]:
    """Build the canonical ``[flag, value]`` argv emitted by ``apifit.context.ask_context``."""
    argv = list(spec.cli_argv)
    for param in spec.params:
        if param.name not in validated_args:
            continue
        value = validated_args[param.name]
        rendered = ("true" if value else "false") if param.param_type == "boolean" else str(value)
        argv.extend([param.flag, rendered])
    return argv


def _apifit_source(
    spec: OperationSpec,
    prompt: str,
    context: dict[str, Any],
    expected_argv: list[str],
) -> str:
    # apifit.ask / apifit.context strictly admit readOnly operations only.
    if not spec.read_only:
        return "native"
    ask, ask_context = _apifit()
    if ask is None:
        return "native"

    if ask_context is not None:
        result = ask_context(prompt, registry(), context)
    else:
        result = ask(prompt, registry())
    expected = (
        build_apifit_context_argv(spec, context)
        if ask_context is not None
        else list(spec.cli_argv)
    )
    if (
        not isinstance(result, dict)
        or result.get("schema") != "apifit/ask/v1"
        or result.get("executed") is not False
        or result.get("operation") != spec.operation_id
        or result.get("argv") != expected
    ):
        raise ValueError("conflicting ApiFit command")
    return "apifit-context" if ask_context is not None else "apifit"


def _resolve_scoped_path(
    text: str,
    scope_root: str | Path | None,
) -> Path:
    raw = Path(text).expanduser()
    if raw.is_absolute():
        candidate = raw
    elif scope_root is not None:
        candidate = Path(scope_root).resolve() / raw
    else:
        candidate = raw
    resolved = candidate.resolve()
    if scope_root is not None and not resolved.is_relative_to(Path(scope_root).resolve()):
        raise ValueError(f"path '{text}' escapes scope root")
    return resolved


def _plan_changes(report: ScanReport) -> list[RefactorChange]:
    changes: list[RefactorChange] = []
    seen_files: set[Path] = set()
    for finding in report.findings:
        if finding.kind in {FindingKind.MAGIC_NUMBER, FindingKind.STRING_LITERAL}:
            if finding.file not in seen_files:
                seen_files.add(finding.file)
                changes.append(
                    RefactorChange(
                        action=RefactorAction.EXTRACT,
                        file=finding.file,
                        description=f"Extract hardcoded values from {finding.file.name}",
                    )
                )
        elif finding.kind in {FindingKind.DICT_LITERAL, FindingKind.LIST_LITERAL}:
            changes.append(
                RefactorChange(
                    action=RefactorAction.SPLIT,
                    file=finding.file,
                    line=finding.line,
                    description=f"Split inline structure at line {finding.line}",
                )
            )
    return changes


def build_plan(root: Path, config: RekoConfig | None = None) -> RefactorPlan:
    """Build the same dry-run plan as the native `reko plan` command without writing it."""
    resolved = root.resolve()
    config = config or load_config(resolved)
    report = scan_project(resolved, config)
    return RefactorPlan(root=resolved, changes=_plan_changes(report), dry_run=True)


def _base_document(
    spec: OperationSpec,
    source: str,
    context: dict[str, Any],
    argv: list[str],
) -> dict[str, Any]:
    return {
        "schema": "reko.nl/v1",
        "source": source,
        "operation": spec.operation_id,
        "dsl": _to_dsl(spec, context),
        "argv": argv,
        "shell": shlex.join(argv),
        "readOnly": spec.read_only,
        "executed": False,
        "dryRun": spec.operation_id != INSPECT_OPERATION,
        "writesOutput": spec.writes_output,
        "effects": {"reads": [], "writes": []},
    }


def inspect(
    prompt: str,
    *,
    path: str | Path | None = None,
    scope_root: str | Path | None = None,
) -> dict[str, Any]:
    """Execute one bounded read-only PL/EN project inspection."""
    spec = match_exact_intent(prompt)
    if spec.operation_id != INSPECT_OPERATION:
        raise ValueError(f"operation {spec.dsl_key} is preview-only; use preview")
    context = validate_arguments(
        spec,
        {"path": path},
        scope_root=scope_root,
        allow_path_obj=True,
    )
    raw_path = str(context.get("path", spec.params[0].default))
    root = _resolve_scoped_path(raw_path, scope_root)
    if not root.exists() or not root.is_dir():
        raise ValueError(f"project path is not a directory: {raw_path}")
    argv = build_cli_argv(spec, context)
    source = _apifit_source(spec, prompt, context, argv)
    report = scan_project(root, load_config(root))
    document = _base_document(spec, source, context, argv)
    document.update(
        {
            "root": str(report.root),
            "filesScanned": report.files_scanned,
            "findings": [finding.model_dump(mode="json") for finding in report.findings],
            "byKind": report.by_kind,
            "executed": True,
            "effects": {"reads": [str(root)], "writes": []},
        }
    )
    return document


def _preview_inspect(
    spec: OperationSpec,
    prompt: str,
    context: dict[str, Any],
    scope_root: str | Path | None,
) -> dict[str, Any]:
    root = _resolve_scoped_path(str(context.get("path", ".")), scope_root)
    if not root.exists() or not root.is_dir():
        raise ValueError(f"project path is not a directory: {context.get('path')}")
    argv = build_cli_argv(spec, context)
    source = _apifit_source(spec, prompt, context, argv)
    document = _base_document(spec, source, context, argv)
    document["dryRun"] = False
    document["effects"] = {"reads": [str(root)], "writes": []}
    return document


def _preview_extract(
    spec: OperationSpec,
    prompt: str,
    context: dict[str, Any],
    scope_root: str | Path | None,
) -> dict[str, Any]:
    if context.get("dry_run", True) is not True:
        raise ValueError("preview requires dry_run=True; --apply is not exposed")
    argv = build_cli_argv(spec, context)
    source = _apifit_source(spec, prompt, context, argv)

    source_path = _resolve_scoped_path(str(context["file"]), scope_root)
    target_text = context.get("target")
    target_path = (
        _resolve_scoped_path(str(target_text), scope_root)
        if target_text is not None
        else source_path.parent / load_config(source_path.parent).extract.target
    )
    target_existed = target_path.exists()
    try:
        result = extract_constants(
            source_path,
            target=target_path,
            config=load_config(source_path.parent),
            dry_run=True,
        )
    except (FileNotFoundError, IsADirectoryError) as exc:
        raise ValueError(str(exc)) from exc

    document = _base_document(spec, source, context, argv)
    document.update(
        {
            "file": str(source_path),
            "target": str(target_path),
            "dryRun": True,
            "plan": result.plan.model_dump(mode="json"),
            "wouldModify": [str(path) for path in result.modified_files],
            "wouldCreate": (
                [str(target_path)]
                if not target_existed and target_path in result.modified_files
                else []
            ),
            "effects": {
                "reads": [str(source_path), str(target_path)],
                "writes": [],
            },
        }
    )
    return document


def _preview_plan(
    spec: OperationSpec,
    prompt: str,
    context: dict[str, Any],
    scope_root: str | Path | None,
) -> dict[str, Any]:
    root = _resolve_scoped_path(str(context.get("path", ".")), scope_root)
    if not root.exists() or not root.is_dir():
        raise ValueError(f"project path is not a directory: {context.get('path')}")
    output_text = str(context.get("output", "reko-plan.yaml"))
    output_path = _resolve_scoped_path(output_text, scope_root)
    argv = build_cli_argv(spec, context)
    source = _apifit_source(spec, prompt, context, argv)

    plan = build_plan(root)
    document = _base_document(spec, source, context, argv)
    document.update(
        {
            "root": str(root),
            "output": str(output_path),
            "plan": plan.model_dump(mode="json"),
            "wouldWrite": [str(output_path)],
            "effects": {"reads": [str(root)], "writes": [str(output_path)]},
        }
    )
    return document


def preview(
    prompt: str,
    *,
    path: str | Path | None = None,
    file: str | Path | None = None,
    target: str | Path | None = None,
    dry_run: bool | None = None,
    output: str | Path | None = None,
    scope_root: str | Path | None = None,
) -> dict[str, Any]:
    """Match a bounded PL/EN prompt and return an inert preview without writing."""
    spec = match_exact_intent(prompt)
    raw_kwargs: dict[str, Any] = {
        "path": path,
        "file": file,
        "target": target,
        "dry_run": dry_run,
        "output": output,
    }
    context = validate_arguments(
        spec,
        raw_kwargs,
        scope_root=scope_root,
        allow_path_obj=True,
    )
    if spec.operation_id == INSPECT_OPERATION:
        return _preview_inspect(spec, prompt, context, scope_root)
    if spec.operation_id == EXTRACT_PREVIEW_OPERATION:
        return _preview_extract(spec, prompt, context, scope_root)
    return _preview_plan(spec, prompt, context, scope_root)


def handle(
    prompt: str,
    *,
    path: str | Path | None = None,
    file: str | Path | None = None,
    target: str | Path | None = None,
    dry_run: bool | None = None,
    output: str | Path | None = None,
    scope_root: str | Path | None = None,
) -> dict[str, Any]:
    """Run a read-only inspection or return an inert preview for a PL/EN prompt."""
    spec = match_exact_intent(prompt)
    if dry_run is False:
        raise ValueError("ask does not expose --apply; use the native authorized command")
    if spec.operation_id == INSPECT_OPERATION:
        return inspect(prompt, path=path, scope_root=scope_root)
    provided = {
        "path": path,
        "file": file,
        "target": target,
        "dry_run": dry_run,
        "output": output,
    }
    allowed = {param.name for param in spec.params}
    return preview(
        prompt,
        **{key: value for key, value in provided.items() if key in allowed},
        scope_root=scope_root,
    )
