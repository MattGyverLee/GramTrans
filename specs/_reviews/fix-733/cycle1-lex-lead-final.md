# fix-733 lex-lead cycle 1 — final

**Issue:** #733 — `categories._append_dropped_once_or_exec_skip` stacked defs / throwaway `dropped=[]` hides `exec_skips`.

## Verification (blocking)

- Collapsed five duplicate `_append_dropped_once_or_exec_skip` bodies to one canonical helper.
- Precedence matches `_report_entry_closure_create_failure`: `context._dropped` → `context._exec_skips` → local `dropped`.
- Duplicate `_report_entry_ref_drop` collapsed with the same precedence (adjacent FR-010 seam).
- Unit tests cover throwaway `dropped=[]` + exec_skips-only wiring; `dropped=None` regressions unchanged via existing #466 / #462 suites.

## QC (blocking sweep)

- No new call sites; behavior change is sink routing only for host-free harness posture.
- Category routing still honors optional `category=` kwarg and `context._closure_category`.

## Domain

- Aligns with #138 never-silent contract and #466 intent (decide/plan paths already pass `dropped=None` when exec_skips wired; Move closure paths that pass `dropped=[]` are the gap).

## Verdict

**GO** — merge when CI green.