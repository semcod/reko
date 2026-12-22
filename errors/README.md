# Error Runbooks (`reko`)

Index of error diagnostics and remediation guides for `semcod/reko` in accordance with `wellmanifest/logs`.

| Code | Component | Summary | Remediation |
| --- | --- | --- | --- |
| `SEMCOD-RK-001` | `reko.ask` | Bounded natural-language or ApiFit command validation refusal (`ValueError`: empty prompt, compound/mutating request, unknown/ambiguous intent, or invalid/missing typed parameters) | Pass a single read-only query matching a declared `reko` intent with valid typed arguments or use native CLI subcommands |
| `SEMCOD-RK-002` | `reko.ask` | Path traversal, symlink, or scope boundary refusal (`..` segment, symlinked file/parent, non-`.py` target, or path escaping `scope_root`) | Supply a clean repository-relative path inside `scope_root` without `..` traversal or symlinks |
| `SEMCOD-RK-003` | `reko.ask` | Preview-only `--apply` guard refusal or missing project directory (`project` path is not a directory or `dry_run=True` required) | Run `reko ask` in `dry_run=True` preview mode and verify the target `project` directory exists |
