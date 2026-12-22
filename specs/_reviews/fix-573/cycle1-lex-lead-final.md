# Issue #573 — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bugs without an open PR:** none actionable (#22 epic, #305 human-only).
- **Open P2 bugs without PR:** #569/#571 already have open PRs #570/#572.
- **Chosen:** **#573** (P2, `#138` never-silent slice): `_phon_rule_apply_body` swallowed `PhonRules.GetSyncableProperties` / `ApplySyncableProperties` failures when only `context._exec_skips` was wired (parallel to adhoc MorphRules sync **#569**).

## Diagnosis

After GUID-preserving create, flat phon-rule sync used `except Exception: pass`, leaving hollow shells (no Name/Description/Direction) with no `Skip` on exec-skips-only harnesses.

## Resolution

- Add `_report_phon_rule_flat_drop` dual sink (`PHONOLOGICAL_RULES` / `DEPENDENCY_UNRESOLVED`).
- Route sync failures through it with `field_name="SyncableProperties"`.

## Verification

```bash
PYTHONPATH=src python3 -m pytest tests/unit/test_issue573_phonrules_sync_exec_skips.py -q
```

**Verdict: GO** — refs **#573**, **#138**.