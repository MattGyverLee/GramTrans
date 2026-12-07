# Cycle 7 doc correction: duplicate FR-190 renumbered (ledger -> FR-194)

Mechanical; no semantic change. Corpus-ordering FR-190 (spec.md ~1805) untouched.

## Lines changed (old -> new)

| File:line | Old | New |
|---|---|---|
| spec.md:731 | `(FR-190), which never removes` | `(FR-194), which never removes` |
| spec.md:737 | `**FR-190 (engine-gap ledger)**` | `**FR-194 (engine-gap ledger)**` |
| spec.md:753 (inserted, new line) | (none) | `*(Renumbered from a duplicate FR-190 on 2026-12-07, cycle 7; wording unchanged.)*` |
| spec.md:826 (was 825, shifted +1 by insert) | `engine-gap ledger (FR-190)` | `engine-gap ledger (FR-194)` |
| research.md:110 | `(FR-190), which labels a loss` | `(FR-194), which labels a loss` |
| research.md:129 | `ledger (FR-190), not borrowing` | `ledger (FR-194), not borrowing` |
| tasks.md:1043 | `FR-190 new` | `FR-194 new` |
| tasks.md:1081 | `engine-gap ledger (FR-190):` | `engine-gap ledger (FR-194):` |

## Left as-is (corpus-ordering meaning, decided by context)

spec.md FR-190 definition (now ~1805) and FR-192 ref (~1824); research.md:250, 258; class-presence-survey.md:82; contracts/artifact-schema.md:237; tasks.md:1678, 1688, 1700, 1719. Not edited: reviews/, .spec-context.json.

Grep of the whole 035 folder (excluding reviews/) found no other ledger-meaning FR-190.

## Uniqueness check

Listed every `- **FR-NNN` definition line in spec.md: 194 definitions, FR-001..FR-193 in order plus FR-194 (placed after FR-052). Each id from FR-001 to FR-194 is defined exactly once; no gaps, no duplicates. (Done by grep enumeration and visual sequence check; no shell was available.)
