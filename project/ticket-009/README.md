# Ticket 009: Add errors catalog and enable Planfile enqueue_on_done (PLF-015)

- **ID**: ticket-009
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-22
- **Planfile**: PLF-015

## Goal and scope

Resolve `wellman check` errors on `semcod/reko` `main`:
1. `GOV-LOGS-MISSING` (committed in this PR): add `errors/README.md` with runbooks `SEMCOD-RK-001.md`..`SEMCOD-RK-003.md`.
2. `GOV-PLANFILE-SYNC-002` (operational local primary change, because `.planfile/` is gitignored): set `integrations.github.sync.enqueue_on_done: true` in `.planfile/integrations.oql.planfile.yaml`.

## Acceptance criteria

- [x] AC-01: `wellman check` reports `0 error(s)` when `.planfile/integrations.oql.planfile.yaml` has `enqueue_on_done: true`.
- [x] AC-02: `./project/governance-check.sh` and locked `pytest` pass cleanly.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
