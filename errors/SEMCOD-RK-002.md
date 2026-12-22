# `SEMCOD-RK-002`: Path Traversal, Symlink, or Scope Boundary Refusal

## Cause
`reko.ask` rejected a target path or file parameter because it traversed parent directories (`..`), pointed through a symlinked file or parent directory, was not a `.py` file, or escaped the declared `scope_root`.

## Fix
Provide a clean repository-relative path inside `scope_root` without `..` segments or symlinks, and ensure Python source file targets end with `.py`.
