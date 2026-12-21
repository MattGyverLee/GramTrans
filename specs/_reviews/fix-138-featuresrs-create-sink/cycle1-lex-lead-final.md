# Issue #138 — lex-lead cycle 1 (create-time FeaturesRS drop sink)

## Diagnosis

Open P0/P1 bugs without an open PR: none actionable (#22 epic; #318/#307 on open #343). Selected **#138** (P3 umbrella, no open PR) — **dropped-record sink** for create-time `FeaturesRS.Add` failures.

Issue #132 added `_record_features_rs_add_failure`, but it no-oped when `context._dropped` was missing. Normal Move wires `_dropped`, yet harnesses and older callers may only attach `_exec_skips`. A failed `Add` then logged a warning only, while Preview planning could still show wire-at-create — the same Preview-vs-Move report gap #138 called out for the repair pass (which already falls back to a per-type `Skip` when `dropped` is None).

## Resolution

- Extend `_record_features_rs_add_failure` to append a `Skip(DEPENDENCY_UNRESOLVED)` to `context._exec_skips` when `_dropped` is absent but `_exec_skips` is wired.
- Pass `GrammarCategory.FEATURE_STRUCT_TYPES` / `PHON_FEAT_TYPES` from both create paths.
- Keep the existing `DroppedItemRecord` path when `_dropped` is present.

## Verification

- `tests/unit/test_issue138_featuresrs_create_no_drop_sink.py` (new)
- `tests/unit/test_issue132_featuresrs_create_add.py` (unchanged drop-collector path)

**Verdict: GO** — refs #138 (create-time FeaturesRS sink).