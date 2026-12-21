# ticket-005: Expose typed PL/EN reko scan inspection and inert dry-run extraction/plan preview via ApiFit in ask.py and CLI.

- **ID**: ticket-005
- **Owner**: agent:coding-agent
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Accepted base**: `3907b34dbb84ae76ea8c4e11b2558d7b54f796d4`
- **References**: PLF-38789, semcod/reko#18

## Goal and scope

Bounded PL/EN inspection and inert dry-run extraction/plan preview exposed via src/reko/ask.py and src/reko/cli/main.py with parity and safety tests in tests/test_ask.py.

SESSION_EXECUTION_AUTHORIZATION: validated native ticket PLF-38789; Willman request 6ce1ffce-0e5f-4841-8de4-b6b7204d6cb4; protected publication only.

## Acceptance criteria

- [x] AC-01: AC-1: Provide typed PL/EN inspection/scan and inert extraction/plan preview reusing scan_project, load_config, and RefactorChange.
- [x] AC-02: AC-2: Bind exact project/file/target paths and dry-run parameters; represent plan file output explicitly, keep NL preview executed=false, and keep --apply/writes behind explicit authorized commands.
- [x] AC-03: AC-3: Verify native/ApiFit parity for read/preview, malformed paths/parameters, no source changes during preview, and fixture extraction behavior.

## Evidence

- `src/reko/ask.py` adds typed `project.inspect`, `extract.preview`, and `plan.preview` operations with strict PL/EN matching, path/parameter validation, the `wellmanifest.api-registry/v1` registry, inert previews (`executed=false`), and optional ApiFit `ask`/`ask_context` parity.
- Inspection executes `scan_project` only; extraction preview calls `extract_constants(..., dry_run=True)`; plan preview builds the same `RefactorPlan` without writing the output file. `plan.preview` declares `effects: ["write"]` and `writesOutput: true` for its native output file.
- `src/reko/cli/main.py` wires one bounded `ask` command that dispatches read-only inspection or an inert preview; `--apply` is rejected by the preview surface and actual writes remain on the existing native commands.
- Focused checks: `pytest tests/test_ask.py -k inspection_or_preview` (3 passed), `pytest tests/test_ask.py -k binding_and_dry_run` (3 passed), `pytest tests/test_ask.py tests/test_cli.py` (11 passed), `ruff check src/reko/ask.py tests/test_ask.py` passed.
- Workspace governance preflight: `GOV-PASS` (0 errors, 1 existing workstream warning).

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
