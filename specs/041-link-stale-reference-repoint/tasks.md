# Tasks: 041 LINK stale-reference re-point (issue #15) -- P1 slice

(Spec artifact; normally committed to `main`. Carried on the implementation
branch's diff for convenience -- move/cherry-pick to `main` as preferred.)

Slice decisions (conservative picks for spec section 4 open questions):

* Q1: opt-in boolean `Selection.repoint_stale_refs` (default OFF); NOT a new
  `ConflictMode`. Runs only when AFFIXES is on and its mode is LINK.
* Q2: no constitution amendment needed -- the write is a distinct opt-in
  Move pass (precedent: #108, #134), not a change to LINK's default semantics.
* Q3: allow-list for P1 = single-valued `IMoAffixAllomorph.MsEnvPartOfSpeechRA`
  only (allomorph -> category). Not touched by any #134 pass, so evidence is
  unambiguous. Collections, affix->slot, allomorph->environment (already
  add-only repaired by #111/#134) are deferred. NB the spec's "slot->template"
  direction is backwards (templates own slot sequences).
* Q4: residue baseline not consulted; staleness is the structural predicate
  only (null, or different class than the source referent).
* Q5: repaired rows show as Preview "Re-point"; non-repaired as
  `SKIP (reason)` and as `Skip(NEEDS_MANUAL)` in the run report.

- [x] T1 pure predicate `categories.classify_ref_repoint` (stale / not-stale /
      unresolved / noop)
- [x] T2 shared `categories.compute_ref_repoints` (Preview + Move)
- [x] T3 Move pass `_run_ref_repoint_pass`, hooked via
      `transfer._ensure_ref_repoint` (own latch, never raises)
- [x] T4 Preview rows `preview.render_ref_repoints` / `count_ref_repoints`
- [x] T5 unit tests `tests/unit/test_issue15_ref_repoint.py`
- [x] T6 live gate `tests/integration/test_issue15_link_repoint_live.py`
      (sandbox GT-Sandbox-15; source fixture GT-Sandbox-15-Src)
- [ ] Deferred: collection refs; other allow-list fields; wizard checkbox and
      saved-selection persistence of the flag; open Q2 constitution review.

## Generalization slice (issue #15 remainder, 2026-12-31)

Allow-list extended by ONE field on the same owner/cast/gating seam:
`IMoAffixAllomorph.MorphTypeRA` (allomorph -> morph type,
`LexDbOA.MorphTypesOA`, GUID-stable across projects; create-time-only
wiring; no #134 pass touches it; null on a MoAffixAllomorph is
inconsistent). Rows now carry the field name; Preview rows, deferred-link
`attr`, Skip details and write-failure reports label the actual field.
Default OFF and AFFIXES+LINK gating unchanged; valid-but-different
same-class refs still never re-pointed.

Evaluated and excluded, with reasons:

- MSA `PartOfSpeechRA` / `FromPartOfSpeechRA` / `ToPartOfSpeechRA`: null
  POS is a legal "<Not Sure>" state FLEx itself produces, so null is not
  provably stale; compound-rule MSA `PartOfSpeechRA` is already repaired
  add-only by #134. Needs a ruling distinguishing stale-null from
  deliberate-null before inclusion.
- `StemNameRA`, `PhoneEnvRC`, `PositionRS`, template/compound `StratumRA`,
  template slot sequences, adhoc `First*RA`/`RestOf*RS`, rule
  `InputPOSesRC`: already repaired add-only by #134 on every run.
- affix->slot (`SlotsRC`/template `*SlotsRS`), `LexEntryRef`
  `VariantEntryTypesRS`/`ComplexEntryTypesRS`/`ComponentLexemesRS`,
  `InflectionClassesRC`: collections/sequences (template slot sequences
  are owning); no clean add-missing semantics in this pass -- held named
  as the collection-refs remainder.
- `LexSense.SenseTypeRA` / `StatusRA`, `CmTranslation.TypeRA`,
  `LexExtendedNote.ExtendedNoteTypeRA`: single-valued and GUID-resolvable,
  but the owner closure spans AFFIXES+STEMS entries, so which category's
  LINK mode/picks govern is a scope ruling (Matthew), not this seam.
- `MsEnvFeaturesOA`: owning atomic, not a reference; excluded outright.
- Spec section 3 "slot->template" / "APR->category": direction backwards
  (templates own slot sequences; APR first/rest refs already #134).

Remainders (unchanged): collection refs; sense/example-owner fields
(scope ruling); wizard checkbox + saved-selection persistence; Q2
constitution review; live-LCM gate for the MorphTypeRA leg
(`FLEXLIBS_REQUIRE_LIVE=1`, restored Target) -- offline fakes only in
this slice, live behaviour not claimed.

## Remainder slice (issue #15, 2027-01-01, Matthew: "Resolve those 11")

Scope decisions previously held for a ruling are made here, visibly,
under that directive; opt-in/default-OFF guardrails preserved.

- [x] Collection refs: `IMoAffixForm.InflectionClassesRC`,
  `IMoInflAffMsa.SlotsRC` (affix -> slot), `ILexEntryRef`
  `VariantEntryTypesRS` / `ComplexEntryTypesRS` /
  `ComponentLexemesRS` / `PrimaryLexemesRS`, via the shared
  `compute_ref_repoints` (Preview = Move, idempotent). Decision
  record: a source member missing from the target is added when its
  GUID-matched same-class referent resolves, else SKIP with reason; a
  target member absent from the source is removed only when provably
  stale (readable class differs from every source member's class); a
  valid same-class extra member is a deliberate local addition, never
  removed, reported SKIP (not provably stale); an empty source
  collection produces no rows (removing every local member would be
  OVERWRITE semantics, not re-point).
- [x] Sense/example-owner fields: `LexSense.SenseTypeRA` / `StatusRA`,
  `CmTranslation.TypeRA`, `LexExtendedNote.ExtendedNoteTypeRA`, same
  opt-in default OFF. Governing category/mode decision: the ENTRY
  that owns the field governs -- AFFIXES for an entry carrying an
  affix allomorph/MSA, STEMS otherwise -- and that category must be
  selected, in LINK mode, with the entry picked when picks exist.
  Why: the write lands on an object the entry owns (sense, example
  translation, extended note), so the entry category's LINK intent
  and picks are the user's consent boundary; the referent list's
  schema category (sense types, statuses, translation tags, extended
  note types) governs creating referents, not repairing a pointer on
  a present-by-GUID owner, so it does not gate. Referent pools reuse
  `references.REFERENCE_FIELD_MAP` home-list accessors.
- [x] Wizard checkbox (Finish page, default OFF; toggling invalidates
  the cached dry-run plan) + saved-selection persistence
  (`Selection.to_saved_dict` / `from_saved_dict`, JSON round-trip
  test; a pre-#15 saved dict without the key loads OFF.
  `ws_mapping_choices` / `similar_resolutions` are deliberately not
  persisted: per-run decisions against a specific project pair).
- [x] Q2 constitution review (constitution v8.0.0, read in full):
  NO amendment needed. Principle IV's LINK ("reference the existing
  target object; write nothing") is unchanged as the default and as
  the mode's meaning; re-point is a distinct, explicitly opted-in
  REPOINT disposition/pass the user switches on per run (checkbox /
  flag, default OFF), not a redefinition of LINK -- the same shape
  as the #108/#134 repair passes Q2 already relied on. Principle I
  (cross-references MUST resolve to real objects or fail loudly) is
  served, not strained: unresolvable referents SKIP with a reason
  rather than dangling. Principle III (Preview-before-Mutate) holds
  by construction: Preview and Move consume the one
  `compute_ref_repoints`, and toggling the wizard checkbox
  invalidates the previewed plan. Principle V (referential
  completeness) is likewise served. Verdict: compliant as an opt-in
  sub-behaviour; if re-point ever became default-on or folded into
  LINK's semantics, that WOULD need a Principle IV amendment.
- `MsEnvFeaturesOA` owning field: EXCLUDED, decision named. It is an
  owning atomic (`IFsFeatStruc`), not a reference; "re-pointing" it
  would mean deleting/replacing an owned structure, which this pass
  must never do. Its consolidation is issue #139's seam, not #15's.
- [ ] Live-LCM gate for the new legs (`FLEXLIBS_REQUIRE_LIVE=1`,
  restored Target): offline fakes only in this slice, live behaviour
  not claimed. This is the sole remainder; the issue stays open
  (Refs, not Fixes) until Matthew runs it.
