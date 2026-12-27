# Issue #804 — phon rule unsupported subclass exec_skips — lex-lead cycle 1 (final)

## Issue selection (lex-lead)

- **Open P0/P1 bug without PR:** none (**#22**/**#305** human; **#138** train otherwise covered by open `cursor/issue-*` PRs).
- **Filed and fixed:** **#804** (P2, **#138**) — `phonological_rules_execute_action` used `.get(class_name, IPhRegularRuleFactory)` so unknown subclasses created a PhRegularRule shell with no `Skip` on `PHONOLOGICAL_RULES`.

## Diagnosis

Sibling **#663** (adhoc/compound unsupported subclass) already refuses with an exec_skips sink; phonological rules still silently fell through to the regular-rule factory.

## Resolution

- Add `_skip_phon_rule_unsupported_subclass` and `_PHON_RULE_FACTORY_BY_CLASS` whitelist.
- Resolve `ClassName` via `_class_name_of` before any `SIL.LCModel` factory import (host-free unit test).
- Refuse create when `class_name` is not whitelisted.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue804_phon_rule_unsupported_subclass_exec_skips.py -q
```

**Verdict: GO** — closes **#804**; refs **#138**, **#663**.