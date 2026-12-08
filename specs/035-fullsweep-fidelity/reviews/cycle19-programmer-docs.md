# Cycle 19 programmer report: docs (035)

Docs commit: 61a64a88 (main). Spec-doc only; nothing else touched.

contracts/verdict-exit-model.md
- :33 CLEAN_PASS needs no allowlist AND no engine-gap-ledger entry consumed.
- :34 PASS_WITH_ALLOWLIST covers a valid allowlist OR ledger entry (FR-194).
- :38 VACUOUS: stale evaluation skipped; "stale: not evaluated (field plane did not run)"; instrument failure, not ledger fault.
- :42 ALLOWLIST_INVALID: ledger triggers (malformed/expired/unowned/capless/over-broad, stale only if field plane ran, issue CLOSED vs UNVERIFIABLE with R6 fail-closed and no network call on empty ledger, signature refusal per R5); outranks UNEXPLAINED_LOSS; artifact still records every guard result.

quickstart.md
- :104 CLEAN_PASS ledger clause.
- :106 PASS_WITH_ALLOWLIST ledger clause.
- :134 out_of_scope "listed, not compared".
- :161 ALLOWLIST_INVALID triggers and outranking note.

Not done: no FR renumbering; no code touched.
