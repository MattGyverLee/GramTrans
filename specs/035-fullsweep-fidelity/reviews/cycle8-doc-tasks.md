# Cycle 8 doc-tasks report (2026-12-07)

All edits in specs/035-fullsweep-fidelity/tasks.md.

| file:line | old (short) | new (short) |
|---|---|---|
| tasks.md:512-515 | chain note ended at 2026-09-24 | added SUPERSEDED 2026-12-07: T045h -> T045i -> T045g -> T035 |
| tasks.md:1040-1045 | RE-SCOPED block began directly | head note: tracked as T045i; NOT LANDED verified; box stays [x] (00627d6) |
| tasks.md:~1100-1130 (T045g) | ledger spec only | R5/R6/R7 + 5 Explore facts; "Runs after T045i" |
| tasks.md:~1135-1167 (T045h) | "Contract-only ... no code change" | RULED block (exclusion field, absorbs T069, IN/OUT sets, category rule, R7 acceptance); file list updated |
| tasks.md:1169 | (none) | new T045i [ ], refs T045d items (a)-(f), runs after T045h |
| tasks.md:~T069 | plain | ABSORBED into T045h note; box kept [ ] |

## Grep confirmation
- "T045i": in T045d note (1040), chain note (513-514), new task (1169), plus T045g (1104, 1120).
- "contract-only": only line 1143 ("NOT contract-only") and line 1142, which quotes the old claim as superseded. No text claims T045h is contract-only.

Notes: T045i sits after T045h's ruled block, before the pre-existing "DONE 2026-09-19" T045d tail block that already followed T045h (a misplaced fragment, left untouched).
