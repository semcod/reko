# Ticket 008: Refresh compatible minor/patch uv.lock dependencies (PLF-014)

- **ID**: ticket-008
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-22
- **Planfile**: PLF-014

## Goal and scope

Upgrade `goal` (`2.2.1 -> 2.2.14`) and refresh 28 compatible non-major packages in `uv.lock`:
`aiohappyeyeballs` (`2.7.1`), `aiohttp` (`3.14.5`), `annotated-doc` (`0.0.6, 0.0.7`), `annotated-types` (`0.8.0`), `anyio` (`4.16.0`), `certifi` (`2026.11.20`), `charset-normalizer` (`3.5.3`), `click` (`8.5.1`), `coverage` (`7.16.2, 7.18.0`), `exceptiongroup` (`1.3.2`), `gitpython` (`3.2.1`), `httpx` (`0.29.0`), `idna` (`3.22`), `iniconfig` (`2.3.1`), `markupsafe` (`3.0.4`), `packaging` (`26.4`), `pluggy` (`1.7.0`), `propcache` (`0.5.4`), `pydantic` (`2.14.4`), `pydantic-core` (`2.50.5`), `pygments` (`2.21.1`), `pytest` (`9.2.0`), `python-dotenv` (`1.2.4`), `pytz` (`2026.6`), `pyyaml` (`6.0.5`), `typing-extensions` (`4.16.0`), `typing-inspection` (`0.4.5`), `yarl` (`1.25.1`).

## Acceptance criteria

- [x] AC-01: `goal dependencies --catalog .github/internal-dependencies.json --check` reports `"fresh": true`.
- [x] AC-02: Locked `pytest` suite and `./project/governance-check.sh` pass cleanly.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
