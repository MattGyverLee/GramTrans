# fix-786 lex-lead cycle 1 — final

**Issue:** #786 — `categories._append_dropped_once_or_exec_skip` stacked defs / throwaway `dropped=[]` hides `exec_skips`.

## Verification (blocking)

- Collapsed five duplicate `_append_dropped_once_or_exec_skip` bodies to one canonical helper.
- Precedence matches `_report_entry_closure_create_failure`: `context._dropped` → `context._exec_skips` → local `dropped`.
- Unit tests cover throwaway `dropped=[]` + exec_skips-only wiring for the shared helper.

## QC (blocking sweep)

- No new call sites; behavior change is sink routing only for host-free harness posture.
- Category routing still honors optional `category=` kwarg and `context._closure_category`.

## Domain

- Aligns with #138 never-silent contract and #466 intent (decide/plan paths already pass `dropped=None` when exec_skips wired; Move closure paths that pass `dropped=[]` are the gap).

## Verdict

**GO** — merge when CI green.