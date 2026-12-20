# Ticket 004: Adopt wellmanifest/new-project v0.20.180 native governance

- **ID**: ticket-004
- **Owner**: tom-sapletta-com
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-20
- **References**: Refs `PLF-011`, `PLF-037` (parent programme `PLF-012`)

## Goal and scope

Adopt the published immutable `wellmanifest/new-project` `v0.20.180` (`efcef82f2e32d8347ab738f8706d1364265af3c1`) native governance standard on `semcod/reko`, preserving existing custom overrides and binding `[tool.wellmanifest]` and `wellmanifest_governance` pytest plugin in `pyproject.toml`.

## Acceptance criteria

- [ ] AC-01: Native governance baseline is adopted cleanly and `./project/governance-check.sh --base main` passes with 0 errors.
- [ ] AC-02: Existing test suite (`pytest -q`) passes with `-p wellmanifest_governance` enabled.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
