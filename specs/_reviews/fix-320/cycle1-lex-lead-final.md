# Issue #319 / #320 — lex-lead cycle 1 (final)

## Issue selection

No open **P0/P1** bugs lack an open fix PR on `main` (labeled bugs #318/#307 have open PRs; #305/#22 are human-scale). Selected **#319** / **#320** (needs-triage, child of P2 **#135**, **no open PR**): custom-field schema creates hard-code `destinationClass=0` / `7` instead of copying the source MDC destination class.

## Diagnosis

`api._ensure_custom_fields` always passed `destinationClass=0` for value-shaped overloads and `7` (CmPossibility) for list-backed fields. The source field’s real destination — e.g. `CmLocation` (12) for `LexSense.Location`, or `StText` for multiparagraph owning fields — lives on the LCM field record as `GetDstClsId(flid)` but was never harvested. Wrong destination classes break list semantics and leave owning fields without a valid owned-type declaration (#319 definition leg).

## Resolution

- Harvest `destination_class` via `categories._harvest_destination_class` → `IFwMetaDataCacheManaged.GetDstClsId`.
- Thread through `_CustomFieldRecord`, `CreateDefinitionAction`, and `custom_fields_plan_action`.
- `api._add_custom_field_destination_class`: value types → 0; list types → harvested dest with legacy fallback 7; other object types → harvested dest.

## Verification

```bash
PYTHONPATH=src python3 -m pytest \
  tests/unit/test_issue320_custom_field_destination_class.py \
  tests/unit/test_custom_field_shape_harvest.py -q
```

**Verdict: GO** — partial fix for #319/#320 definition leg (value copy / list creation remain follow-ups).