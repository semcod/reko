# `SEMCOD-RK-003`: Preview-Only Apply Guard or Missing Project Directory Refusal

## Cause
`reko` rejected execution because a preview-only operation was invoked without `dry_run=True` (`--apply` is not exposed through `reko ask`) or the specified `project` path did not resolve to an existing directory.

## Fix
Run `reko ask` in `dry_run=True` preview mode or use the authorized native command with an existing project directory path.
