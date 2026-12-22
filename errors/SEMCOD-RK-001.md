# `SEMCOD-RK-001`: Natural-Language or ApiFit Command Validation Refusal

## Cause
`reko.ask` raised `ValueError` because a bounded natural-language or ApiFit request was empty, compound, mutating/negative, unknown/ambiguous, or contained invalid or missing typed parameters (`extra` keys, non-boolean/non-string arguments).

## Fix
Pass a single read-only query matching a declared `reko` intent, verify required typed parameters against the command catalog, and execute mutating refactoring commands through explicit CLI subcommands rather than `reko ask`.
