# Issues #319 / #320 — lex-lead cycle 1 (final)

## Issue selection

Open P0/P1 bugs without an open PR: none actionable (#318, #307 already on `main`; #22/#305 are feature-scale). Selected **#320** (list destination class hard-coded to CmPossibility) with the coupled **#319** definition leg (OwningAtomic fields created with `destinationClass=0`).

## Diagnosis

`api._ensure_custom_fields` always passed `destinationClass=7` for ReferenceAtomic/Collection list fields and `0` for all other types. LCM’s `IFwMetaDataCacheManaged.GetDstClsId(flid)` already records the correct destination on the source field (e.g. `StText` for multiparagraph text, `CmLocation` for `LexSense.Location`). Creating with the wrong destination class yields an incorrect schema; value copy for owned `StText` remains out of scope for this change.

## Resolution

- Harvest `GetDstClsId` in `categories._harvest_field_shape` and store on `_CustomFieldRecord`.
- Thread `destination_class` through `CreateDefinitionAction` into `_ensure_custom_fields`.
- List fields: use the harvested id, falling back to CmPossibility (7) only when the source reports 0.
- Non-list fields: pass the harvested id (7-arg overload unchanged; wsSelector preserved).

## Verification

- `tests/unit/test_issue320_custom_field_destination_class.py` (new)
- `tests/unit/test_custom_field_shape_harvest.py` (4-tuple harvest return)
- `tests/unit/test_issue306_custom_values.py` (harvest mock arity)

**Verdict: GO** — fixes the definition/create path for #319 and #320; paragraph value transfer remains follow-up on #319.