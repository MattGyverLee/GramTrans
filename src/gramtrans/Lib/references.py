"""Generic referenced-possibility resolver (feature 024, FR-001..005, FR-012).

Contract: `specs/024-lexicon-reference-fidelity/contracts/reference-resolver.md`.

This module owns the *hand-curated dispatch table* (`REFERENCE_FIELD_MAP`) that
tells the closure walk in `Lib/categories.py` which reference fields on which
owner classes must be resolved against a target ``ICmPossibilityList`` --  and
(once implemented) the pure decision function `decide_reference` plus the
Move-mode `apply_reference` executor described by the contract.

Per data-model.md, resolving one referenced possibility item yields a
``ReferenceAction`` (LINK / CREATE / UPDATE / REPORT_DROPPED). The independent
completeness check for this table is the model-driven fidelity census
(`tests/verification/fidelity_census.py`, FR-011) -- this file is the closed
map the census verifies against, not the census itself.

Foundational layer only (T002/T008): this module currently defines the data
(`REFERENCE_FIELD_MAP`) that drives the resolver. `decide_reference` /
`apply_reference` (US1, T012-T015) are not implemented yet.
"""
from __future__ import annotations

import logging

_log = logging.getLogger("gramtrans.Lib.references")

if __package__:
    from .models import (
        DroppedItemRecord,
        ReferenceAction,
        ReferenceCardinality,
        ReferenceDecision,
        ReferenceDecisionRecord,
        ReferenceFieldSpec,
        dropped_dedup_key,
    )
    from . import protection
    from .residue import strip_residue_text
    from .sync_props import ws_defs as _ws_defs_incl_stored
    from .sync_props import active_ws_ids as _active_ws_ids
    from .sync_props import inactive_not_carried as _inactive_not_carried
    from .verified_write import verified_add, verified_setattr_or_raise
else:
    from models import (  # type: ignore
        DroppedItemRecord,
        ReferenceAction,
        ReferenceCardinality,
        ReferenceDecision,
        ReferenceDecisionRecord,
        ReferenceFieldSpec,
        dropped_dedup_key,
    )
    import protection  # type: ignore
    from residue import strip_residue_text  # type: ignore
    from sync_props import ws_defs as _ws_defs_incl_stored  # type: ignore
    from sync_props import active_ws_ids as _active_ws_ids  # type: ignore
    from sync_props import inactive_not_carried as _inactive_not_carried  # type: ignore
    from verified_write import (  # type: ignore
        verified_add, verified_setattr_or_raise)


# ============================================================================
# Issue #285 -- owned, exactly-once drop emission at the writer
# ============================================================================
#
# Callers used to restamp owner_guid/owner_label onto every hollow drop from
# decide_reference/apply_reference, then re-implement exactly-once dedup (and
# separately learn which records were relocations). The writer now stamps
# owner identity itself and appends through one seam; callers only collect.


def append_dropped_once(dropped, record, context=None) -> None:
    """Append ``record`` to ``dropped`` unless an IDENTICAL record is already
    present. Writer-side helper for reference-module drops (#285).

    Distinct loss reasons on the same published drop identity are all kept
    here; the collector-level first-loss collapse still happens at callers'
    `_append_dropped_once` / `_append_dropped` seam.

    When ``dropped`` is None and ``context._exec_skips`` is wired, routes to
    that sink (#466). Issue #749 / #761: throwaway ``dropped=[]`` must not
    hide ``context._exec_skips`` — precedence is ``context._dropped`` →
    ``context._exec_skips`` → local ``dropped``. No-ops when no sink is
    available. Never raises."""
    if record is None:
        return

    def _append_to(collector) -> None:
        for existing in collector:
            if existing == record:
                return
        collector.append(record)

    wired_dropped = getattr(context, "_dropped", None) if context is not None else None
    if wired_dropped is not None:
        _append_to(wired_dropped)
        return
    exec_skips = getattr(context, "_exec_skips", None) if context is not None else None
    if exec_skips is not None:
        cats = _categories_mod()
        cats._append_dropped_once_or_exec_skip(None, record, context)
        return
    if dropped is not None:
        _append_to(dropped)
        return
    if context is not None:
        cats = _categories_mod()
        cats._append_dropped_once_or_exec_skip(None, record, context)


def _categories_mod():
    if __package__:
        from . import categories as c
    else:  # pragma: no cover
        import categories as c  # type: ignore
    return c


def _drop_record(*, owner_kind, owner_guid, owner_label, field_name,
                 item_name, item_guid, reason, relocated=False) -> DroppedItemRecord:
    """Build a DroppedItemRecord already stamped with owner identity."""
    return DroppedItemRecord(
        owner_kind=owner_kind,
        owner_guid=owner_guid or "",
        owner_label=owner_label or "",
        field_name=field_name,
        item_name=item_name,
        item_guid=item_guid,
        reason=reason,
        relocated=relocated,
    )


def _resolve_owner_ids(owner_obj, owner_guid="", owner_label="",
                       errors=None) -> tuple:
    """Prefer explicit owner identity; fall back to reading ``owner_obj``.
    Read failures are appended to ``errors`` (see `_owner_ids`)."""
    if owner_guid or owner_label:
        return owner_guid or "", owner_label or ""
    return _owner_ids(owner_obj, errors=errors)


# ============================================================================
# REFERENCE_FIELD_MAP -- the closed dispatch table (T008)
# ============================================================================
#
# One ReferenceFieldSpec per referenced-possibility field the resolver walks.
# `target_list_path` is a callable `target -> ICmPossibilityList` so the map
# stays pure data (no LCM objects resolved at import time). `target` is the
# flexicon FLExProject target handle; `target.Cache.LangProject` is `lp`
# below, matching the accessor paths verified live via FLExToolsMCP against
# Ejagham Mini (2026-07-11) -- see data-model.md "Initial field map" for the
# full audit trail and the ATOMIC/COLLECTION/SEQUENCE + hierarchical flags.
#
# NOTE: some lists hang off `lp.LexDbOA.*`, others off `lp.*` directly --
# data-model.md's single worked example (`lp.LexDbOA.SenseTypesOA`) is NOT a
# blanket rule. Each row below uses the exact accessor confirmed live.

# Issue #287: the ONE definition of the OVERWRITE-path reference-field sets.
# `preview.py` (populating `PlannedOverwrite.reference_decisions`) and
# `transfer.py` (stripping these fields from the raw ApplySyncableProperties
# copy and routing them through the resolver) each carried a duplicated copy;
# both now alias these. The ENTRY/SENSE overwrite branches that consume them
# are currently unreached in production (`_VERB_VERTICAL_ENABLED = False`),
# but the sets are live data for that hardening path and its unit tests, so
# they are single-sourced here rather than deleted.
OVERWRITE_SENSE_REF_FIELDS = frozenset(
    {"SenseTypeRA", "DoNotPublishInRC", "DoNotShowMainEntryInRC"}
)
OVERWRITE_ENTRY_REF_FIELDS = frozenset(
    {"DoNotPublishInRC", "DoNotShowMainEntryInRC"}
)

#: `ItemClsid` of the morph-types list (`LexDb.MorphTypesOA`) -- see the issue
#: #119 note in `decide_reference`.
_MORPH_TYPE_CLSID = 5042


def _lp(target):
    """Return the target's ILangProject (`target.Cache.LangProject`)."""
    return target.Cache.LangProject


REFERENCE_FIELD_MAP: tuple = (
    # ---- Sense reference fields ----------------------------------------
    ReferenceFieldSpec(
        owner_class="LexSense",
        field_name="SenseTypeRA",
        cardinality=ReferenceCardinality.ATOMIC,
        target_list_path=lambda target: _lp(target).LexDbOA.SenseTypesOA,
        hierarchical=True,
    ),
    ReferenceFieldSpec(
        owner_class="LexSense",
        field_name="UsageTypesRC",
        cardinality=ReferenceCardinality.COLLECTION,
        target_list_path=lambda target: _lp(target).LexDbOA.UsageTypesOA,
        hierarchical=False,
    ),
    ReferenceFieldSpec(
        owner_class="LexSense",
        field_name="DomainTypesRC",
        cardinality=ReferenceCardinality.COLLECTION,
        target_list_path=lambda target: _lp(target).LexDbOA.DomainTypesOA,
        hierarchical=True,
    ),
    ReferenceFieldSpec(
        owner_class="LexSense",
        field_name="AnthroCodesRC",
        cardinality=ReferenceCardinality.COLLECTION,
        # NOT under LexDbOA -- confirmed live: lp.AnthroListOA.
        target_list_path=lambda target: _lp(target).AnthroListOA,
        hierarchical=True,
    ),
    ReferenceFieldSpec(
        owner_class="LexSense",
        field_name="DialectLabelsRS",
        cardinality=ReferenceCardinality.SEQUENCE,
        target_list_path=lambda target: _lp(target).LexDbOA.DialectLabelsOA,
        hierarchical=False,
    ),
    ReferenceFieldSpec(
        owner_class="LexSense",
        field_name="StatusRA",
        cardinality=ReferenceCardinality.ATOMIC,
        # NOT under LexDbOA -- confirmed live: lp.StatusOA. Already re-wired
        # today (see categories.py._resolve_target_status); folded into the
        # generic resolver for uniformity (data-model.md "*" marker).
        target_list_path=lambda target: _lp(target).StatusOA,
        hierarchical=False,
    ),
    ReferenceFieldSpec(
        owner_class="LexSense",
        field_name="SemanticDomainsRC",
        cardinality=ReferenceCardinality.COLLECTION,
        # NOT under LexDbOA -- confirmed live: lp.SemanticDomainListOA.
        target_list_path=lambda target: _lp(target).SemanticDomainListOA,
        hierarchical=True,
    ),
    ReferenceFieldSpec(
        owner_class="LexSense",
        field_name="PublishIn",
        cardinality=ReferenceCardinality.COLLECTION,
        target_list_path=lambda target: _lp(target).LexDbOA.PublicationTypesOA,
        hierarchical=False,
    ),
    ReferenceFieldSpec(
        owner_class="LexSense",
        field_name="DoNotPublishInRC",
        cardinality=ReferenceCardinality.COLLECTION,
        target_list_path=lambda target: _lp(target).LexDbOA.PublicationTypesOA,
        hierarchical=False,
    ),
    ReferenceFieldSpec(
        owner_class="LexSense",
        field_name="DoNotShowMainEntryInRC",
        cardinality=ReferenceCardinality.COLLECTION,
        target_list_path=lambda target: _lp(target).LexDbOA.PublicationTypesOA,
        hierarchical=False,
    ),

    # ---- Entry reference fields ------------------------------------------
    ReferenceFieldSpec(
        owner_class="LexEntry",
        field_name="DialectLabelsRS",
        cardinality=ReferenceCardinality.SEQUENCE,
        target_list_path=lambda target: _lp(target).LexDbOA.DialectLabelsOA,
        hierarchical=False,
    ),
    ReferenceFieldSpec(
        owner_class="LexEntry",
        field_name="PublishIn",
        cardinality=ReferenceCardinality.COLLECTION,
        target_list_path=lambda target: _lp(target).LexDbOA.PublicationTypesOA,
        hierarchical=False,
    ),
    ReferenceFieldSpec(
        owner_class="LexEntry",
        field_name="DoNotPublishInRC",
        cardinality=ReferenceCardinality.COLLECTION,
        target_list_path=lambda target: _lp(target).LexDbOA.PublicationTypesOA,
        hierarchical=False,
    ),
    ReferenceFieldSpec(
        owner_class="LexEntry",
        field_name="DoNotShowMainEntryInRC",
        cardinality=ReferenceCardinality.COLLECTION,
        target_list_path=lambda target: _lp(target).LexDbOA.PublicationTypesOA,
        hierarchical=False,
    ),

    # ---- LexEntryRef reference fields (027 US2/US3, contract C3) ----------
    # Confirmed live via a read-only probe against Ejagham Mini (027 cycle-3,
    # `scratchpad/probe_c3_lists.py` -- FLExToolsMCP itself is not exposed to
    # this session; see the programmer's cycle-3 report for the deviation
    # note): `LexDbOA.VariantEntryTypesOA` / `.ComplexEntryTypesOA` are both
    # `ICmPossibilityList`, `ItemClsid=5118` (`LexEntryType`), `Depth=127`
    # (hierarchical, same "flagged hierarchical even when flat in a given
    # project" pattern as SenseTypes above). Re-confirmed via FLExToolsMCP
    # on Korean-GIAL (issue #32): both 5118/127; `.PublicationTypesOA` is
    # 7/1.
    #
    # `ShowComplexFormsInRS` is deliberately NOT registered here (issue #32).
    # Cycle 3 mapped it to `PublicationTypesOA`, but its LCM target type is
    # `ICmObject` and live it holds LEXEMES -- the LexEntry/LexSense
    # components the complex form is shown under (Korean-GIAL: every
    # multi-component complex form). Routed through this possibility
    # resolver, each member decided CREATE, the publication factory refused
    # the lexeme's GUID, and the fail-soft apply swallowed it: the field was
    # silently lost. It is a GUID-resolved lexeme reference like
    # ComponentLexemesRS, wired by `categories._run_post_pass_a` (C2).
    ReferenceFieldSpec(
        owner_class="LexEntryRef",
        field_name="VariantEntryTypesRS",
        cardinality=ReferenceCardinality.SEQUENCE,
        target_list_path=lambda target: _lp(target).LexDbOA.VariantEntryTypesOA,
        hierarchical=True,
    ),
    ReferenceFieldSpec(
        owner_class="LexEntryRef",
        field_name="ComplexEntryTypesRS",
        cardinality=ReferenceCardinality.SEQUENCE,
        target_list_path=lambda target: _lp(target).LexDbOA.ComplexEntryTypesOA,
        hierarchical=True,
    ),

    # ---- Allomorph reference fields ---------------------------------------
    ReferenceFieldSpec(
        owner_class="MoForm",  # MoStemAllomorph / MoAffixAllomorph
        field_name="MorphTypeRA",
        cardinality=ReferenceCardinality.ATOMIC,
        target_list_path=lambda target: _lp(target).LexDbOA.MorphTypesOA,
        hierarchical=False,
    ),
    ReferenceFieldSpec(
        owner_class="MoForm",
        field_name="PhoneEnvRC",
        cardinality=ReferenceCardinality.COLLECTION,
        # Phonological environments are NOT a simple `lp.*` possibility list --
        # `lp.PhonologicalDataOA.EnvironmentsOS` (confirmed live, MCP,
        # 2026-07-11/12 -- NOT under `LexDbOA`) is a flat OWNED SEQUENCE, no
        # `PossibilitiesOS` nesting. This row's `target_list_path` is kept for
        # documentation/census purposes only -- `decide_reference` never
        # actually resolves it: `categories._MOFORM_DEFERRED_FIELDS` excludes
        # PhoneEnvRC from the generic dispatch, and the real US3 (T029)
        # implementation is `owned.reproduce_allomorph_hung_data`
        # (`Lib/owned.py`), which reads this exact accessor directly and
        # NEVER routes it through `_find_in_possibility_list`.
        target_list_path=lambda target: _lp(target).PhonologicalDataOA.EnvironmentsOS,
        hierarchical=False,
    ),
    ReferenceFieldSpec(
        owner_class="MoForm",
        field_name="StemNameRA",
        cardinality=ReferenceCardinality.ATOMIC,
        # POS stem-names are scoped PER-POS (`IPartOfSpeech.StemNamesOC`), not
        # a single global possibility list, so this row's `target_list_path`
        # is intentionally `None` (documentation/census placeholder only --
        # `categories._MOFORM_DEFERRED_FIELDS` excludes StemNameRA from the
        # generic dispatch). The real US3 (T029) implementation is
        # `owned.reproduce_allomorph_hung_data` (`Lib/owned.py`), which
        # resolves the owning POS first (`categories._resolve_target_pos`),
        # then searches that POS's own `StemNamesOC` by GUID.
        target_list_path=lambda target: None,
        hierarchical=False,
    ),

    # ---- Example / translation reference fields ---------------------------
    ReferenceFieldSpec(
        owner_class="CmTranslation",
        field_name="TypeRA",
        cardinality=ReferenceCardinality.ATOMIC,
        # NOT under LexDbOA -- confirmed live: lp.TranslationTagsOA.
        target_list_path=lambda target: _lp(target).TranslationTagsOA,
        hierarchical=False,
    ),

    # ---- Etymology reference fields ---------------------------------------
    ReferenceFieldSpec(
        owner_class="LexEtymology",
        field_name="LanguageRS",
        cardinality=ReferenceCardinality.SEQUENCE,
        target_list_path=lambda target: _lp(target).LexDbOA.LanguagesOA,
        hierarchical=False,
    ),

    # ---- Extended-note reference fields (cycle-17 correction) --------------
    # `LexSense.ExtendedNoteOS` owns `LexExtendedNote` (clid 5134); its own
    # `ExtendedNoteTypeRA` (ReferenceAtom -> CmPossibility) home list is
    # `lp.LexDbOA.ExtendedNoteTypesOA` (generic `ICmPossibilityFactory`,
    # ItemClsid 7 -- confirmed live via reflection against
    # SIL.LCModel.dll: `ILexDb.ExtendedNoteTypesOA : ICmPossibilityList`,
    # `ILexExtendedNote.ExtendedNoteTypeRA : ICmPossibility`).
    ReferenceFieldSpec(
        owner_class="LexExtendedNote",
        field_name="ExtendedNoteTypeRA",
        cardinality=ReferenceCardinality.ATOMIC,
        target_list_path=lambda target: _lp(target).LexDbOA.ExtendedNoteTypesOA,
        hierarchical=False,
    ),
)


def field_specs_for(owner_class: str) -> tuple:
    """Return the `ReferenceFieldSpec` rows registered for `owner_class`.

    Convenience lookup for callers (e.g. `Lib/categories.py`) that want every
    reference field for one owner class without re-scanning the whole tuple.
    """
    return tuple(spec for spec in REFERENCE_FIELD_MAP if spec.owner_class == owner_class)


# ============================================================================
# T012 -- divergence fingerprint (research R7)
# ============================================================================
#
# R7 says to reuse the multistring-compare helpers already in this codebase.
# The closest existing production comparator is
# `categories._compare_multistring_per_ws`, but it requires an externally
# supplied `ws_list` (normally `source.WritingSystems.GetAll()`) -- and
# `decide_reference`'s contract signature (`source_item, target, spec, cache`)
# gives us no project handle to enumerate writing systems from. So the
# fingerprint here self-enumerates the writing systems present on EACH
# multistring, mirroring the two duck-typed reads `merge_preview._ms_to_dict`
# already uses for the identical problem (a real ICmMultiString has no
# project-level ws enumerator either -- only `StringCount`/
# `GetStringFromIndex`, or here `get_String` over the fake's own `_data`):
#   1. `StringCount` / `GetStringFromIndex(i)` -- the real ICmMultiString /
#      ITsMultiString self-enumeration surface (`merge_preview._ms_to_dict`
#      path 3).
#   2. duck-typed private `_data` dict -- the `_FakeMultiString` shape used
#      by `tests/unit/test_017_gold_reserved_edit_copy.py` and this feature's
#      `tests/unit/test_reference_resolver.py`.
# The per-field comparison itself (equal dicts -> identical) is the same
# "does every WS slot match" shape as `categories._compare_multistring_per_ws`.

_FINGERPRINT_FIELDS = ("Name", "Abbreviation", "Description")


def _multistring_dict(ms, handle_to_id: dict | None = None,
                      errors=None) -> dict:
    """Best-effort snapshot of a multistring-shaped prop.

    Returns ``{}`` when `ms` is None. Never raises. A per-alternative read
    failure skips only that alternative (later alts are still collected)
    and is appended to ``errors`` when given (and always logged) -- a
    silently missing alt would otherwise read as "source has no text in
    that WS" and the write/compare would proceed on a partial snapshot
    with nothing in any report.

    Args:
        ms: the multistring-shaped prop (real `ICmMultiString`, or a
            duck-typed test fake exposing `StringCount`/`GetStringFromIndex`
            and/or a `_data` dict).
        handle_to_id: optional ``{ws_handle: ws_id}`` resolver. When given,
            each WS handle key is translated to its portable Id string via
            this map, falling back to the STRINGIFIED raw handle (`str(wh)`,
            never the bare `int`) for any handle absent from the map --
            T037 Finding 1(a) fix: the resolver branch's output MUST be
            consistently str-keyed (never a mix of resolved str Ids and
            unresolved int handles), because `divergence_fingerprint`'s
            resolver-branch path (`tuple(sorted(snapshot.items()))`,
            references.py ~505) raises `TypeError: '<' not supported between
            instances of 'int' and 'str'` on a mixed-type-keyed dict -- the
            live symptom that hit ~164 stem entries when a source item
            populated a WS handle absent from its own project's
            `WritingSystems.GetAll()` enumeration. When `None` (the
            default), keys are the raw handle/whatever `ms` itself exposes
            -- unchanged legacy shape, used by callers that don't need
            Id-keyed output at all (`_item_label`; `divergence_fingerprint`'s
            NO-resolver fallback compares text VALUES only and never looks
            at these keys, see its own docstring).

    WS-keying hardening (this cycle): a real `ICmMultiString` has no Id
    concept of its own (only the project-level `WritingSystems` repo knows
    handle<->Id) -- the resolver has to come from the CALLER, who has (or
    can obtain) that repo. See `_resolve_target_ws_by_id` for how
    `apply_reference`'s UPDATE/CREATE arms build one for the props dict
    `ApplySyncableProperties` expects (Id-keyed per the confirmed-live
    `BaseOperations.ApplySyncableProperties` contract).
    """
    if ms is None:
        return {}
    out: dict = {}
    try:
        count = getattr(ms, "StringCount", None)
    except Exception as exc:  # noqa: BLE001 -- recorded, not swallowed
        _note_lookup_error(errors, "multistring StringCount read", exc)
        count = None
    if count is not None:
        for i in range(count):
            try:
                res = ms.GetStringFromIndex(i)
                tss, wh = res if isinstance(res, tuple) else (res, None)
                text = getattr(tss, "Text", None)
            except Exception as exc:  # noqa: BLE001 -- per-alt, recorded
                # One unreadable alternative must neither discard the alts
                # already collected nor abort the ones after it; the loss
                # is recorded so the caller can report it.
                _note_lookup_error(
                    errors, f"multistring alternative {i} read", exc)
                continue
            if text:
                # T037 Finding 1(a): when a resolver IS supplied, an
                # absent handle must fall back to a STRINGIFIED handle
                # (never the bare int) -- see this function's own
                # docstring for the mixed-int/str-key TypeError this
                # fixes in divergence_fingerprint's resolver branch.
                key = (handle_to_id.get(wh) or str(wh)) if handle_to_id else wh
                out[key] = text
        if out:
            return out
    data = getattr(ms, "_data", None)
    if isinstance(data, dict):
        for wh, text in data.items():
            if text:
                # T037 Finding 1(a): same stringified-fallback fix as the
                # StringCount branch above.
                key = (handle_to_id.get(wh) or str(wh)) if handle_to_id else wh
                out[key] = text
    return out


# ============================================================================
# WS-keying hardening (this cycle) -- Id-keyed props for ApplySyncableProperties
# ============================================================================
#
# Confirmed live + from flexicon source (`BaseOperations.py`
# `ApplySyncableProperties` :1209-1287, `_apply_props_loop` :306-362):
# a multistring PROP VALUE must be a `dict[str, str]` keyed by the SOURCE
# writing-system's portable **Id** (e.g. "en"/"es"), never its per-project
# HANDLE (non-portable). `ApplySyncableProperties` builds
# `target_ws_by_id = {ws.Id: ws.Handle}` from the TARGET project's OWN
# `WritingSystems.GetAll()`, translates `src_ws_id` via `ws_map` (identity
# when absent/falsy), then looks up the target handle by Id -- silently
# skipping any entry whose (mapped) Id has no target handle.

def _resolve_target_ws_by_id(ops) -> dict:
    """Best-effort ``{ws_id: ws_handle}`` for the project `ops` (e.g.
    `target.PossibilityLists`) is bound to.

    Real flexicon `BaseOperations.__init__` stores the owning FLExProject as
    the PUBLIC `self.project` attribute (confirmed:
    `flexicon/code/BaseOperations.py:498`), and `ApplySyncableProperties`
    itself reads `self.project.WritingSystems.GetAll()` to build this exact
    table internally (`BaseOperations.py:1279-1281`) -- so `ops.project.
    WritingSystems.GetAll()` is the production-correct read. A private
    `_target_project`/`_project`-shaped attribute is also tried, for
    duck-typed test doubles that model the same project-holding shape under
    a different name (see `tests/unit/test_reference_ws_keying.py`'s
    `_FakePossibilityListsOps`). Returns ``{}`` on any failure -- callers
    fall back to the legacy raw-handle-keyed snapshot in that case (never
    raises, never blocks a write outright).
    """
    for attr in ("project", "_target_project", "_project"):
        proj = getattr(ops, attr, None)
        if proj is None:
            continue
        ws_ops = getattr(proj, "WritingSystems", None)
        if ws_ops is None:
            continue
        try:
            table = {ws.Id: ws.Handle for ws in (ws_ops.GetAll() or [])}
        except Exception:
            continue
        if table:
            return table
    return {}


def _project_handle_to_id(project, *, include_stored_inactive=False) -> dict:
    """Best-effort ``{ws_handle: ws_id}`` for `project` -- a FLExProject-like
    handle exposing `.WritingSystems.GetAll()` directly (the SAME top-level
    accessor every other WS-map builder in this codebase already uses, e.g.
    `categories.py`'s repeated ``{ws.Id: ws.Handle for ws in
    source.WritingSystems.GetAll()}`` call sites). Used for BOTH the source
    project (real per-project handle->Id resolution, replacing the deleted
    content-match heuristic below) and, when needed, the target project.

    Returns ``{}`` on any failure or when `project` is `None` -- never
    raises; callers fall back to their own resolver-unavailable legacy
    behaviour in that case.
    """
    if project is None:
        return {}
    # Issue #305: source-side callers pass include_stored_inactive=True so a
    # stored-but-inactive alternative resolves to its real Id (and can be
    # ws_map-routed) instead of a stringified raw handle that no target
    # lookup can match. Target-side callers keep active-only.
    return {ws.Handle: ws.Id
            for ws in _ws_defs_incl_stored(
                getattr(project, "WritingSystems", None),
                include_stored_inactive=include_stored_inactive)
            if getattr(ws, "Id", None) is not None
            and getattr(ws, "Handle", None) is not None}


def _best_effort_id_keyed(src_snapshot: dict, tgt_snapshot: dict, target_ws_by_id: dict) -> dict:
    """DETERMINISTIC exact-Id-match fallback for `apply_reference`'s
    UPDATE/CREATE arms when NO real source-project WS resolver is available
    (`source=None`). When a real `source` project IS given, this is never
    called -- `apply_reference` reads the source's own handle->Id map
    directly via `_multistring_dict(ms, source_handle_to_id)` instead, with
    no guessing at all.

    Cycle-5 cleanup: the prior two-pass version's second pass (greedy
    `difflib.SequenceMatcher` best-similarity pairing of any remaining,
    genuinely-changed source alt against a remaining target id) was pure
    guessing -- no genuine Id evidence exists without a source resolver, and
    a similarity score is not evidence of WS identity. It is DELETED. This
    function now performs ONLY the single safe, deterministic pass: a
    source alt whose TEXT equals a target id's CURRENT text is assigned
    that same id (unchanged content is presumed to belong to the same
    writing system). Any source alt that does not exactly match an
    existing target text is left unresolved -- FR-007's non-destructive
    posture is preserved by leaving it unassigned rather than guessed at.

    Production callers always thread a real `source` (`source_handle` is a
    required, non-Optional `TransferContext` field -- see
    `models.TransferContext.source_handle`), so this bare fallback should
    never actually run outside a test double that hasn't been updated;
    `apply_reference`/`decide_reference` log a tripwire warning when
    `source` comes in as `None` for exactly that reason.

    Returns ``{}`` when `target_ws_by_id` or `src_snapshot` is empty.
    """
    if not target_ws_by_id or not src_snapshot:
        return {}
    handle_to_target_id = {h: i for i, h in target_ws_by_id.items()}
    text_to_target_id = {
        text: handle_to_target_id[handle]
        for handle, text in tgt_snapshot.items()
        if text and handle in handle_to_target_id
    }

    id_props: dict = {}
    matched_ids: set = set()
    for handle, text in src_snapshot.items():
        if not text:
            continue
        tid = text_to_target_id.get(text)
        if tid is not None and tid not in matched_ids:
            id_props[tid] = text
            matched_ids.add(tid)
    return id_props


def _fingerprint_snapshot(field_name: str, ms, handle_to_id: dict | None = None) -> dict:
    """`_multistring_dict` with GramTrans import residue removed from
    `Description` (issue #129).

    `apply_residue` (Carrier B) appends a `[GT-Tag]:` line to the Description
    of every item a run creates. That line is run metadata, not content: left
    in, an item Move 1 created from a source with an empty Description
    fingerprints differently from that source, so the next run decides UPDATE
    instead of LINK. An alternative that held only residue is dropped, as in
    `residue.strip_residue_props`."""
    snapshot = _multistring_dict(ms, handle_to_id)
    if field_name != "Description":
        return snapshot
    out = {}
    for key, text in snapshot.items():
        cleaned = strip_residue_text(text) if isinstance(text, str) else text
        if cleaned or not isinstance(text, str):
            out[key] = cleaned
    return out


def divergence_fingerprint(item, handle_to_id: dict | None = None) -> tuple:
    """T012 -- the per-item divergence fingerprint (research R7).

    A tuple of ``(field_name, per-ws texts)`` pairs over Name/Abbreviation/
    Description (whichever are present on `item`). Two items with equal
    fingerprints are "identical" for LINK-vs-UPDATE purposes; any difference
    is a divergence.

    `handle_to_id` (this cycle's structural fix): when the CALLER can supply
    `item`'s own project's real ``{handle: id}`` resolver (`decide_reference`
    threads `source`/`target`'s own resolvers through when given), the
    fingerprint is built from a genuinely Id-keyed snapshot -- `(field_name,
    sorted (id, text) pairs)` -- a TRUE cross-project comparison: content
    coincidentally SWAPPED between two writing systems (same bag of texts,
    wrong WS) is correctly detected as diverged, which a text-only-values
    comparison could never see.

    When `handle_to_id` is `None` (no resolver available -- most existing
    unit fakes, and any caller not yet updated to thread `source`/`target`
    through), falls back to a POSITIONAL heuristic: the sequence of alt
    texts ordered by ascending raw WS HANDLE (not sorted by text value).
    Real, related source/target projects overwhelmingly register their
    writing systems in the SAME relative order (default analysis WS first,
    then others in creation order), so this handle-order sequence is stable
    across the pair in the common case -- fixing the OLD "compare raw
    handle-keyed dicts directly" false-divergence bug (different handles per
    project made Id-identical content always look diverged) while ALSO
    correctly detecting a genuine cross-WS content swap (which the older,
    now-replaced "sorted bag of text values" fallback could not distinguish
    from identical content -- same bag, different order).
    """
    parts = []
    for field_name in _FINGERPRINT_FIELDS:
        ms = getattr(item, field_name, None)
        if ms is None:
            continue
        if handle_to_id:
            snapshot = _fingerprint_snapshot(field_name, ms, handle_to_id)  # {id: text}
            parts.append((field_name, tuple(sorted(snapshot.items()))))
        else:
            snapshot = _fingerprint_snapshot(field_name, ms)  # {handle: text}, raw
            ordered_texts = tuple(text for _, text in sorted(snapshot.items()))
            parts.append((field_name, ordered_texts))
    return tuple(parts)


def _fields_identical(source_item, target_item, source=None, target=None) -> bool:
    """True iff `source_item` and `target_item` have equal fingerprints.

    `source`/`target` (this cycle's structural fix): the owning FLExProject
    handles, when available, so each item's fingerprint is built from ITS
    OWN project's real handle->Id resolver (see `divergence_fingerprint`).
    Falls back to the positional (no-resolver) fingerprint for either/both
    sides whose resolver comes back empty (`object()` test doubles, a caller
    that hasn't threaded `source` through yet, etc).
    """
    src_handle_to_id = _project_handle_to_id(source, include_stored_inactive=True)
    tgt_handle_to_id = _project_handle_to_id(target)
    return (
        divergence_fingerprint(source_item, handle_to_id=src_handle_to_id or None)
        == divergence_fingerprint(target_item, handle_to_id=tgt_handle_to_id or None)
    )


def _item_label(item) -> str:
    """Best-effort display label for a `DroppedItemRecord.item_name` -- the
    first non-empty Name text found across whichever writing systems are
    present."""
    snapshot = _multistring_dict(getattr(item, "Name", None))
    for text in snapshot.values():
        if text:
            return text
    return ""


def _guid_str(obj) -> str:
    """Lowercased GUID string for `obj`, or "" if unavailable.

    Mirrors `categories._guid_str_from`'s attribute-fallback order (PascalCase
    `.Guid` first, then lowercase `.guid`), minus the `._obj`/ICmObject cast
    step that module needs for live flexicon wrappers -- `decide_reference`'s
    fakes and real `ICmPossibility` objects both expose `.Guid` directly.
    """
    for attr in ("Guid", "guid"):
        val = getattr(obj, attr, None)
        if val:
            return str(val).lower()
    return ""


def _find_in_possibility_list(target_list, guid: str):
    """Recursive GUID search over an ICmPossibilityList-shaped container
    (`PossibilitiesOS` + nested `SubPossibilitiesOS`), or None.

    Mirrors `categories._resolve_possibility_by_guid`.
    """
    if target_list is None or not guid:
        return None

    def _walk(items):
        for item in items:
            if _guid_str(item) == guid:
                return item
            subs = getattr(item, "SubPossibilitiesOS", None)
            if subs:
                found = _walk(subs)
                if found is not None:
                    return found
        return None

    return _walk(getattr(target_list, "PossibilitiesOS", None) or [])


# ============================================================================
# T014 -- ancestor-chain resolution (research R4)
# ============================================================================

def _ancestor_chain(source_item) -> tuple:
    """Root->leaf ordered ancestor chain for a possibility item.

    Walks `.OwningPossibility` up from `source_item` and stops when it is
    `None` -- the only reliable top-level marker on live LCM. A top-level
    `ICmPossibility`'s `.Owner` is the owning `ICmPossibilityList` itself
    (ClassID 8), which ALSO exposes a `.Guid` -- so a `.Owner`-based walk
    cannot distinguish "top-level" from "nested" and would wrongly walk INTO
    the list (MCP-confirmed live on Ejagham Mini). `.OwningPossibility` is
    `None` at top level and the parent possibility for a sub-item, so it is
    the only safe stop condition. Never returns the owning list. For a
    genuinely top-level `source_item` this naturally no-ops to
    `(source_item,)`.
    """
    chain = [source_item]
    current = source_item
    while True:
        owner = getattr(current, "OwningPossibility", None)
        if owner is None:
            break
        chain.append(owner)
        current = owner
    chain.reverse()
    return tuple(chain)


# ============================================================================
# Issue #146 -- Preview-only "planned CREATE" cache priming
# ============================================================================
#
# Move's `apply_reference` CREATE arm caches every item it creates
# (`cache[anc_guid] = new_obj`), so a SECOND reference to the same source item
# in the same run hits the cache and becomes LINK. Preview never runs
# `apply_reference`, so its cache stayed unprimed and the second reference was
# shown as CREATE again (Principle III: Preview over-reported vs Move).
#
# A Preview run marks its resolver cache as a planning cache
# (`mark_planning_cache`); `decide_reference` then records a `PlannedCreate`
# placeholder for every item a CREATE decision WOULD create -- exactly the set
# Move's CREATE arm caches. The placeholder is never a real LCM object and is
# never handed back as a `target_item`. Move's cache is never marked, so Move's
# decisions (including the decide-only reversal pass Move runs before applying)
# are byte-for-byte unchanged.

PLANNING_CACHE_KEY = "__references_planning_cache__"


class PlannedCreate:
    """Preview-only resolver-cache placeholder for an item a CREATE decision
    will create in Move. `planned_by` is the GUID of the leaf whose CREATE
    planned it (an ancestor is planned by the leaf that pulls it in), so the
    thesaurus `new_ancestors` display can tell "created by THIS decision" from
    "created by an earlier one"."""

    __slots__ = ("planned_by",)

    def __init__(self, planned_by: str) -> None:
        self.planned_by = planned_by

    def __repr__(self) -> str:
        return f"PlannedCreate(planned_by={self.planned_by!r})"


def mark_planning_cache(cache: dict) -> dict:
    """Mark `cache` as a Preview planning cache (issue #146). Returns it."""
    cache[PLANNING_CACHE_KEY] = True
    return cache


def is_planning_cache(cache) -> bool:
    try:
        return bool(cache.get(PLANNING_CACHE_KEY))
    except AttributeError:
        return False


def is_planned_create(value) -> bool:
    return isinstance(value, PlannedCreate)


def _record_planned_create(ancestors, target_list, cache: dict) -> None:
    """Prime a planning cache with what Move's CREATE arm would cache: every
    chain member that is neither cached nor already in the target list (Move
    reuses those without caching them). An existing entry is never
    overwritten, so the first planner keeps `planned_by`."""
    leaf_guid = _guid_str(ancestors[-1]) if ancestors else ""
    for anc in ancestors:
        anc_guid = _guid_str(anc)
        if not anc_guid or cache.get(anc_guid) is not None:
            continue
        if _find_in_possibility_list(target_list, anc_guid) is not None:
            continue
        cache[anc_guid] = PlannedCreate(leaf_guid)


def rebind_planned_link(decision, target, spec, cache, source=None,
                         owner_guid="", owner_label="", dropped=None):
    """Move-side companion for decisions CARRIED OVER from a Preview plan
    (issue #146; e.g. `texts.py` genre/tag decisions, which Move applies from
    `plan.text_plans` instead of re-deciding). A planned LINK has no
    `target_item` -- the item it links to only exists once Move's earlier
    CREATE has run -- so it is re-decided against Move's own (unmarked) cache
    right before it is applied. Every other decision is returned unchanged."""
    if (decision is not None
            and decision.action == ReferenceAction.LINK
            and decision.target_item is None
            and decision.source_item is not None):
        return decide_reference(
            decision.source_item, target, spec, cache, source=source,
            owner_guid=owner_guid, owner_label=owner_label, dropped=dropped,
        )
    return decision


# ============================================================================
# Issue #287 -- Move applies Preview's planned reference decisions
# ============================================================================
#
# Preview records every reference decision it makes as a flat
# `ReferenceDecisionRecord` on `PlannedAction.reference_decisions` /
# `PlannedOverwrite.reference_decisions`. Move used to ignore those records
# and re-run `decide_reference` for the same fields, so Preview and Move
# could disagree (a create Preview refused could reopen on Move if the
# target changed in between, and vice versa).
#
# `transfer.execute` indexes the plan's records onto the run context
# (`context._planned_reference_decisions`, holders via
# `planned_record_holders`: actions/overwrites + text/wordform plan tree +
# reversal decisions); every Move-side resolver call site goes through
# `decide_or_planned` / `planned_record_for` -- categories (reference
# fields, thesaurus, appendixes), owned child refs, texts genres/tags,
# wordform CategoryRA, reversal PartOfSpeechRA -- reconstructing the
# planned decision instead of re-deciding when a record exists for
# (owner, field, item). Sites that also carry a stored live decision fall
# back to that stored decision (not a fresh decide) when no record exists.
#
# Reconstruction is sound without live objects because `decide_reference`
# is GUID-keyed: LINK/UPDATE target items are rebound by GUID from the
# spec's target list (or Move's resolver cache, for an item an earlier
# CREATE in this same run made -- the planned-LINK case, issue #146), a
# CREATE rebuilds its ancestor chain from the source item (content copy
# still reads the source; only the DECISION is planned), and a
# REPORT_DROPPED re-emits Preview's refusal verbatim and links the
# diverged existing item when Preview recorded one.
#
# Stale-plan posture (named, not silent): a planned LINK/UPDATE whose
# target item is absent at Move time is REPORT_DROPPED, never re-decided
# into a CREATE -- that would reopen exactly what Preview decided. An
# item with NO planned record (owner never planned, planning fail-soft,
# item added after Preview) is decided fresh: Preview made no decision
# for it, so nothing is being reopened.

PLANNED_REFERENCE_DECISIONS_KEY = "_planned_reference_decisions"


def index_planned_reference_decisions(plan_items) -> dict:
    """Index every `reference_decisions` record on `plan_items` (the plan's
    actions + overwrites) by ``(owner_guid, field_name, item_guid)``, GUIDs
    lowercased. First record for a key wins: a second planning pass over
    the same owner/field/item sees the first pass's PlannedCreate and
    records a planned LINK, but the decision Move must apply is the first
    one. Records with no item GUID cannot be matched to a source item and
    are skipped (they stay display-only)."""
    index: dict = {}
    for item in plan_items or ():
        for record in getattr(item, "reference_decisions", ()) or ():
            item_guid = (getattr(record, "item_guid", "") or "").lower()
            if not item_guid:
                continue
            key = (
                (getattr(record, "owner_guid", "") or "").lower(),
                getattr(record, "field_name", "") or "",
                item_guid,
            )
            index.setdefault(key, record)
            # The SENSE overwrite branch stamps drops with the PARENT entry
            # GUID (`transfer._execute_overwrite` passes
            # `owner_guid=owner_entry_guid`) while Preview records the
            # sense's own GUID as owner. Alias the record under the plan
            # item's `owner_guid` too so that branch finds its planned
            # decision without changing its drop stamping.
            alias_owner = (getattr(item, "owner_guid", "") or "").lower()
            if alias_owner and alias_owner != key[0]:
                index.setdefault((alias_owner, key[1], item_guid), record)
    return index


def planned_record_for(context, owner_guid, field_name, source_item):
    """The planned record for this (owner, field, item), or None.

    Public (issue #287 remainder): Move sites that ALSO carry a stored
    live decision (texts genres/tags, wordform CategoryRA, reversal
    PartOfSpeechRA) check this first -- a record means Preview decided
    and Move must apply it; no record means fall back to the stored
    decision's existing path, never a fresh decide that would discard
    what the planner already settled."""
    if context is None or source_item is None:
        return None
    index = getattr(context, PLANNED_REFERENCE_DECISIONS_KEY, None)
    if not index:
        return None
    key = (
        (owner_guid or "").lower(),
        field_name,
        _guid_str(source_item),
    )
    return index.get(key)


def _planned_record_for(context, owner_guid, spec, source_item):
    return planned_record_for(context, owner_guid, spec.field_name, source_item)


def reference_decision_record(owner_kind, owner_guid, spec, decision):
    """Flatten one `ReferenceDecision` into a `ReferenceDecisionRecord`
    (issue #287: the ONE record builder every planner uses -- categories,
    texts, wordforms, reversals, thesaurus -- so `target_guid`/`reason`/
    `planned` are captured identically and Move can apply, not re-decide).
    No live LCM refs retained."""
    src_item = getattr(decision, "source_item", None)
    target_item = getattr(decision, "target_item", None)
    dropped_rec = getattr(decision, "dropped", None)
    return ReferenceDecisionRecord(
        owner_kind=owner_kind,
        owner_guid=owner_guid,
        field_name=spec.field_name,
        action=decision.action,
        item_name=_item_label(src_item) if src_item is not None else "",
        item_guid=_guid_str(src_item) if src_item is not None else "",
        planned=bool(getattr(decision, "planned", False)),
        target_guid=_guid_str(target_item) if target_item is not None else "",
        reason=getattr(dropped_rec, "reason", "") or "",
    )


def planned_record_holders(plan) -> list:
    """Every object on `plan` carrying `reference_decisions` records, for
    `index_planned_reference_decisions` (issue #287 remainder): actions +
    overwrites, plus the text/wordform plan tree (genres on the text plan,
    tags on segment plans, CategoryRA on analysis plans) and the reversal
    decision tree (PartOfSpeechRA, recursive sub-entries). Duck-typed so
    hand-built plans without the new fields index exactly as before."""
    holders = list(getattr(plan, "actions", ()) or ())
    holders += list(getattr(plan, "overwrites", ()) or ())
    for text_plan in getattr(plan, "text_plans", ()) or ():
        holders.append(text_plan)
        for para in getattr(text_plan, "paragraphs", ()) or ():
            for seg in getattr(para, "segments", ()) or ():
                holders.append(seg)
                holders.extend(getattr(seg, "analyses", ()) or ())

    def _walk_reversal(decision):
        holders.append(decision)
        for sub in getattr(decision, "sub_entry_decisions", ()) or ():
            _walk_reversal(sub)

    for reversal in getattr(plan, "reversal_decisions", ()) or ():
        _walk_reversal(reversal)
    return holders


def decision_from_planned_record(record, source_item, target, spec, cache,
                                 owner_guid="", owner_label="",
                                 dropped=None, context=None):
    """Reconstruct the `ReferenceDecision` Preview recorded, rebound
    against Move's target/cache. Never re-decides: see the banner above
    for the stale-plan posture. Drops are appended exactly once, owned,
    like `decide_reference`'s own (issue #285)."""
    item_guid = _guid_str(source_item) or (record.item_guid or "").lower()
    target_guid = (getattr(record, "target_guid", "") or "").lower()

    def _rebind(guid):
        if not guid:
            return None
        cached = cache.get(guid) if cache else None
        if cached is not None and not is_planned_create(cached):
            return cached
        return _find_in_possibility_list(spec.target_list_path(target), guid)

    def _report(reason, target_item=None):
        drop = _drop_record(
            owner_kind=spec.owner_class,
            owner_guid=owner_guid or record.owner_guid or "",
            owner_label=owner_label or "",
            field_name=spec.field_name,
            item_name=record.item_name or _item_label(source_item),
            item_guid=item_guid,
            reason=reason,
        )
        append_dropped_once(dropped, drop, context=context)
        return ReferenceDecision(
            action=ReferenceAction.REPORT_DROPPED,
            target_item=target_item,
            source_item=source_item,
            dropped=drop,
        )

    action = record.action
    if action == ReferenceAction.REPORT_DROPPED:
        # Preview's refusal stands. A diverged-but-protected item was
        # recorded with its target GUID and is still linked (the
        # `apply_reference` REPORT_DROPPED arm); a refusal with no target
        # writes nothing. Either way Move does not retry the create.
        target_item = _rebind(target_guid) if target_guid else None
        return _report(
            getattr(record, "reason", "")
            or "planned REPORT_DROPPED: Preview refusal preserved on Move",
            target_item=target_item,
        )
    if action == ReferenceAction.CREATE:
        existing = _rebind(item_guid)
        if existing is not None:
            # Created earlier in this run (or appeared since Preview):
            # linking it is the idempotent outcome `decide_reference`'s
            # cache-hit arm would have produced.
            return ReferenceDecision(
                action=ReferenceAction.LINK,
                target_item=existing,
                source_item=source_item,
            )
        return ReferenceDecision(
            action=ReferenceAction.CREATE,
            ancestors_to_create=_ancestor_chain(source_item),
            source_item=source_item,
        )
    # LINK / UPDATE: rebind the item Preview named. Absent at Move time
    # means the plan is stale; report it, do not re-decide into a CREATE.
    target_item = _rebind(target_guid or item_guid)
    if target_item is None:
        return _report(
            f"planned {action.value} target absent at Move time; "
            "not re-decided (stale plan -- re-run Preview)"
        )
    return ReferenceDecision(
        action=action,
        target_item=target_item,
        source_item=source_item,
        planned=bool(getattr(record, "planned", False)),
    )


def decide_or_planned(source_item, target, spec, cache, source=None,
                      owner_guid="", owner_label="", dropped=None,
                      context=None):
    """Move-side resolver entry point (issue #287): apply Preview's
    planned record for this (owner, field, item) when the run context
    carries one; otherwise decide fresh (no planned decision exists to
    preserve). Signature mirrors `decide_reference` plus `context`."""
    if source_item is None:
        return None
    record = _planned_record_for(context, owner_guid, spec, source_item)
    if record is not None:
        return decision_from_planned_record(
            record, source_item, target, spec, cache,
            owner_guid=owner_guid, owner_label=owner_label,
            dropped=dropped, context=context,
        )
    return decide_reference(
        source_item, target, spec, cache, source=source,
        owner_guid=owner_guid, owner_label=owner_label, dropped=dropped,
        context=context,
    )


# ============================================================================
# T013 -- decide_reference (contracts/reference-resolver.md)
# ============================================================================

def decide_reference(source_item, target, spec: "ReferenceFieldSpec", cache: dict,
                      source=None, owner_guid="", owner_label="", dropped=None,
                      context=None):
    """Pure decision function -- classifies one referenced possibility item.

    See `contracts/reference-resolver.md` for the full decision table. Never
    writes; never throws on a missing target list (returns REPORT_DROPPED).
    Idempotent via `cache` (FR-012): a GUID already resolved short-circuits to
    LINK against the cached item without re-deciding.

    `source` (this cycle's structural fix): optional SOURCE FLExProject
    handle, forwarded to `_fields_identical`/`divergence_fingerprint` so the
    identical-vs-diverged check compares each item's OWN project's real
    Id-keyed alts instead of the positional (no-resolver) fallback. Defaults
    to `None` so every existing 4-positional-arg caller (every test built
    before this parameter existed) is unaffected.

    `owner_guid` / `owner_label` (issue #285): identity of the owning object
    (LexSense, LexEntry, Text, …). Every REPORT_DROPPED record this function
    builds is already stamped with that identity -- callers must not restamp.
    When ``dropped`` is given, the owned record is also appended exactly once
    via ``append_dropped_once``; callers then only collect (thread the list).

    Returns `None` when `source_item` is None (contract: "no-op, not
    emitted") -- callers should simply not invoke `apply_reference` in that
    case, leaving the owner field untouched (FR-007).
    """
    if source_item is None:
        return None

    guid = _guid_str(source_item)
    og = owner_guid or ""
    ol = owner_label or ""

    def _report(reason, *, target_item=None):
        record = _drop_record(
            owner_kind=spec.owner_class,
            owner_guid=og,
            owner_label=ol,
            field_name=spec.field_name,
            item_name=_item_label(source_item),
            item_guid=guid,
            reason=reason,
        )
        append_dropped_once(dropped, record, context=context)
        return ReferenceDecision(
            action=ReferenceAction.REPORT_DROPPED,
            target_item=target_item,
            source_item=source_item,
            dropped=record,
        )

    cached = cache.get(guid) if guid else None
    if cached is not None:
        # Issue #146: a Preview-planned CREATE is a LINK for every later
        # reference (as in Move), but the placeholder is never a target item.
        return ReferenceDecision(
            action=ReferenceAction.LINK,
            target_item=None if is_planned_create(cached) else cached,
            source_item=source_item,
            planned=is_planned_create(cached),
        )

    target_list = spec.target_list_path(target)
    if target_list is None:
        return _report("target list absent")

    target_item = _find_in_possibility_list(target_list, guid)

    if target_item is None and getattr(target_list, "ItemClsid", None) == _MORPH_TYPE_CLSID:
        # Issue #119 decision: a morph type absent from the target is REPORTED,
        # never created. The morph-types list is FLEx's fixed canonical set (all
        # 19 GUIDs are byte-identical across every project measured; the FLEx
        # UI offers no way to add one), and CREATE here copies only
        # Name/Abbreviation/Description -- it would lose the Prefix/Postfix
        # markers and SecondaryOrder that DEFINE a morph type, minting a
        # degraded type the parser and the affix/stem split cannot interpret.
        # Same stance as `matcher.NATURAL_KEY_BINDINGS["MoMorphType"]`
        # (create_on_miss=False).
        return _report(
            "morph type not in target's morph-types list; not created "
            "(the list is FLEx's fixed set and a created copy would lose "
            "its Prefix/Postfix markers)"
        )

    if target_item is None:
        # CREATE. `ancestors_to_create` is always populated so `apply_reference`
        # has a uniform "create each of these, top-down" loop: the full
        # root->leaf chain, or just the leaf itself (`source_item`) as a
        # single-element tuple when it is genuinely top-level.
        #
        # Deliberately NOT gated on `spec.hierarchical`: that static flag is
        # a per-*field* description of the typical shape and can disagree
        # with the live per-*project* `Depth` (MCP-confirmed: SenseTypes is
        # flat in this project but flagged hierarchical; UsageTypes is a
        # real tree here -- Depth=127 -- but flagged flat), and `Depth` is
        # per-project so the static flag can be wrong in the target project
        # regardless. `_ancestor_chain` is driven purely by the live
        # `OwningPossibility` chain, so it naturally no-ops to `(source_item,)`
        # for a genuinely top-level item -- calling it unconditionally is
        # always correct, never just when `spec.hierarchical` happens to
        # agree with the live shape.
        ancestors = _ancestor_chain(source_item)
        if is_planning_cache(cache):
            _record_planned_create(ancestors, target_list, cache)
            # Issue #286: Preview predicts the CREATE arm's relocations
            # with the writer's own classification, appended to the same
            # dropped collector REPORT_DROPPED records use. Report build
            # partitions them into `relocated_items` (#169 classification,
            # unchanged), so Preview shows kept-but-relocated text before
            # Move writes it. Move's cache is never marked planning, so
            # Move never double-emits: its writer emits the actual record
            # (and plan records are not folded into the Move report).
            for record in predict_create_relocations(
                    ancestors, target, spec, source=source,
                    ws_map=getattr(context, "_ws_map", None),
                    owner_guid=og, owner_label=ol,
                    target_list=target_list):
                append_dropped_once(dropped, record, context=context)
        return ReferenceDecision(
            action=ReferenceAction.CREATE,
            ancestors_to_create=ancestors,
            source_item=source_item,
        )

    if _fields_identical(source_item, target_item, source=source, target=target):
        return ReferenceDecision(
            action=ReferenceAction.LINK, target_item=target_item, source_item=source_item,
        )

    if not protection._is_protected(target_item):
        return ReferenceDecision(
            action=ReferenceAction.UPDATE, target_item=target_item, source_item=source_item,
        )

    # Diverged + protected (shared/default) -> LINK the existing item, but
    # report the divergence (FR-003/005, research R3). Per 024 FR-003
    # (user-clarified Q2) a shared/default item is NOT auto-mutated as a
    # copy side-effect (side-effect avoidance) -- compatible with
    # constitution v7.0.0 "GOLD is updatable" (protection just means this
    # particular copy does not silently overwrite it).
    return _report("shared-default diverged", target_item=target_item)


# ============================================================================
# T015 -- apply_reference (Move-mode executor)
# ============================================================================

class UnmappedItemClassError(RuntimeError):
    """Raised by `apply_reference`'s CREATE arm when a target possibility
    list's `ItemClsid` has no entry in the typed-factory lookup below.

    Principle I (never silent): rather than fall back to the generic
    `ICmPossibilityFactory` -- which risks creating the item wrong-classed
    in a typed list -- this fails loud. Carries a ready-made
    `DroppedItemRecord` (`.dropped`) so the caller (`categories.py
    ._apply_reference_fields`) can append it to the per-run dropped
    collector before skipping this item.
    """

    def __init__(self, dropped: "DroppedItemRecord") -> None:
        self.dropped = dropped
        super().__init__(dropped.reason)


def _add_to_owner(new_obj, owner_collection, factory_label: str, src_guid: str) -> None:
    """Add `new_obj` to `owner_collection`; raise RuntimeError on failure so
    an orphaned Create() is never silently swallowed.

    Mirrors `categories._safe_add_to_owner`. R6: a silent Add no-op
    (member absent on read-back) raises the same orphan-risk
    RuntimeError as a raising Add, with the read-back detail.
    """
    ok, detail = verified_add(
        owner_collection, new_obj, item_guid=src_guid or "",
        label=f"{factory_label} owner collection",
        catch=Exception, log=_log)
    if not ok:
        raise RuntimeError(
            f"Orphan risk: Create({src_guid}) succeeded for {factory_label} but "
            f"Add-to-owner failed: {detail}. Investigate target LCM state before retrying."
        )


def _best_text(ms) -> str:
    """Best-effort single text value out of a multistring-shaped prop -- the
    first non-empty writing-system slot. Used for the flat `src_props` dict
    `apply_update_semantic` expects (mirrors
    `PossibilityListOperations.GetSyncableProperties`'s flat Name/Abbreviation/
    Description shape, but WS-handle-agnostic since `apply_reference` has no
    project handle for the source side to resolve a WS id against)."""
    return _best_alt(ms)[1]


def _best_alt(ms, handle_to_id: dict | None = None) -> tuple:
    """``(src_ws_id, text)`` of the alternative `_best_text` picks -- the
    first non-empty slot of the handle-keyed snapshot. ``src_ws_id`` is the
    resolved Id, or ``None`` when no resolver is given or the handle is not
    in it (an UNKNOWN writing system, never a guessed one -- issue #176).
    ``(None, "")`` when every slot is empty."""
    for handle, text in _multistring_dict(ms).items():
        if text:
            return (handle_to_id or {}).get(handle), text
    return None, ""


def _default_analysis_ws_id(ops, target_ws_by_id: dict):
    """Target's DEFAULT ANALYSIS WS Id, resolved explicitly, or ``None``.

    Reads ``ops.project.GetDefaultAnalysisWSHandle()`` and maps the handle
    back through `target_ws_by_id`. Never guesses: an unresolvable default
    (no accessor, raises, handle not in the table) yields ``None`` -- callers
    must then skip the fallback rather than pick an arbitrary (dict-order)
    writing system (issue #129 follow-up, ruling 3)."""
    if not target_ws_by_id:
        return None
    try:
        handle = ops.project.GetDefaultAnalysisWSHandle()
    except Exception:
        return None
    for ws_id, ws_handle in target_ws_by_id.items():
        if ws_handle == handle:
            return ws_id
    return None


# Issue #175: script of a writing-system tag. Only the script is compared
# (never language family). An explicit ISO 15924 subtag wins; otherwise the
# language subtag's customary default script. Anything unlisted is UNKNOWN.
_LANG_DEFAULT_SCRIPT = {
    **dict.fromkeys((
        "en", "fr", "es", "pt", "de", "it", "nl", "sv", "da", "no", "nb", "nn",
        "fi", "pl", "cs", "sk", "ro", "hu", "tr", "id", "ms", "sw", "tl", "vi",
        "ca", "eo", "la", "af", "zu", "xh", "ha", "yo", "ig", "lg", "rw", "mg",
        "hr", "sl", "lt", "lv", "et", "sq", "is", "cy", "ga", "eu", "gl"), "Latn"),
    **dict.fromkeys(("ru", "uk", "bg", "sr", "mk", "be", "kk", "ky", "mn"), "Cyrl"),
    **dict.fromkeys(("ar", "fa", "ur", "ps", "ku"), "Arab"),
    "he": "Hebr", "el": "Grek", "hi": "Deva", "ne": "Deva", "mr": "Deva",
    "bn": "Beng", "ta": "Taml", "te": "Telu", "th": "Thai", "ko": "Hang",
    "ja": "Jpan", "zh": "Hans", "am": "Ethi", "ka": "Geor", "hy": "Armn",
    "km": "Khmr", "lo": "Laoo", "my": "Mymr", "si": "Sinh",
}


def _ws_script(ws_id):
    """ISO 15924 script of writing-system tag `ws_id`, or ``None`` (unknown)."""
    if not isinstance(ws_id, str) or not ws_id:
        return None
    parts = ws_id.replace("_", "-").split("-")
    for sub in parts[1:]:
        if sub.lower() == "x":
            break
        if len(sub) == 4 and sub.isalpha():
            return sub.title()
    return _LANG_DEFAULT_SCRIPT.get(parts[0].lower())


def _source_vernacular_ids(source):
    """``set`` of the SOURCE project's vernacular WS Ids, or ``None`` when
    it cannot be determined (never raises)."""
    ws_ops = getattr(source, "WritingSystems", None)
    getter = getattr(ws_ops, "GetVernacular", None)
    if getter is None:
        return None
    try:
        return {ws.Id for ws in (getter() or [])}
    except Exception:
        return None


def _owner_ids(owner_obj, errors=None) -> tuple:
    """Best-effort ``(owner_guid, owner_label)`` for a DroppedItemRecord.

    Read failures are appended to ``errors`` when given (and always
    logged): a degraded owner identity stamps every drop for this owner,
    so the caller needs to know it happened rather than the log alone."""
    if owner_obj is None:
        return "", ""
    label = ""
    for attr in ("Name", "Gloss", "HeadWord", "ShortName"):
        # Issue #176: `getattr(..., default)` only swallows AttributeError; a
        # property raising anything else must not abort the whole reference.
        try:
            val = getattr(owner_obj, attr, None)
            if val is None:
                continue
            if isinstance(val, str):
                label = val
            else:
                label = next(
                    (t for t in _multistring_dict(val, errors=errors).values()
                     if t), "")
        except Exception as exc:
            _log.warning("_owner_ids: reading %s failed: %r", attr, exc)
            if errors is not None:
                errors.append(
                    f"owner {attr} read: {type(exc).__name__}: {exc}")
            continue
        if label:
            break
    try:
        guid = _guid_str(owner_obj)
    except Exception as exc:
        _log.warning("_owner_ids: guid read failed: %r", exc)
        if errors is not None:
            errors.append(f"owner guid read: {type(exc).__name__}: {exc}")
        guid = ""
    return guid, label


def _wrap_plain_text(text, ops, target_ws_by_id: dict) -> dict:
    """Wrap a plain-string multistring value as a `{target_ws_id: text}` dict.

    `ApplySyncableProperties` treats a `str` value as a plain attribute and
    `setattr`s it, which raises `TypeError: property is read-only` for a
    multistring (Name/Abbreviation/Description). Only the dict shape is
    accepted. Empty text yields `{}` (nothing to write). The WS is the target's
    default analysis WS, resolved explicitly; when it cannot be resolved the
    result is `{}` (no dict-order guess)."""
    if not text or not target_ws_by_id:
        return {}
    chosen = _default_analysis_ws_id(ops, target_ws_by_id)
    if chosen is None:
        return {}
    return {chosen: text}


def _anc_class_name(obj):
    """ClassName via the ICmObject ladder, None when unreadable.

    ``apply_residue`` dispatches Carrier A vs B on this; a raw static read
    on a live wrapper that hides ``ClassName`` silently chose Carrier B.
    None keeps apply_residue's own loud ICmObject path as the last resort."""
    try:
        from SIL.LCModel import ICmObject  # lazy; absent headless

        name = ICmObject(obj).ClassName
        if isinstance(name, str) and name:
            return name
    except Exception:  # noqa: BLE001 -- fall through to the fake ladder
        pass
    for attr in ("ClassName", "class_name"):
        try:
            name = getattr(obj, attr, None)
        except Exception:  # noqa: BLE001 -- unreadable, not absent
            return None
        if isinstance(name, str) and name:
            return name
    return None


def _classify_create_field(field_name, field_ms, anc, spec, owner_guid,
                           owner_label, *, ops, source_handle_to_id,
                           target_ws_by_id, ws_map, source_vern_ids,
                           source_active_ids):
    """Classify one fingerprint field of a possibility CREATE (issue #286).

    The ONE classification both the Move writer (`apply_reference` CREATE
    arm) and Preview prediction (`predict_create_relocations`) consume, so
    a relocation Preview promises is the relocation Move performs -- same
    WS mapping, same inactive-WS gate (#305), same vernacular/script
    guards (#129/#175). Returns ``(field_props, losses, relocations,
    relocation_fallback, ms_errors)``: target-id-keyed props to write, the
    per-WS loss records that stand, the ``relocated=True`` records (at most
    one), the loss records a relocation replaced (losses again if the
    write fails), and multistring read errors."""
    ms_errors = []
    src_id_keyed = _multistring_dict(
        field_ms, source_handle_to_id, errors=ms_errors)
    field_props = {}
    pending_drops = []
    for src_id, text in src_id_keyed.items():
        if not text:
            continue
        if _inactive_not_carried(src_id, source_active_ids, ws_map):
            continue  # per-WS loss record (#305)
        tgt_id = ws_map.get(src_id, src_id) if ws_map else src_id
        if tgt_id not in target_ws_by_id:
            pending_drops.append(_drop_record(
                owner_kind=spec.owner_class,
                owner_guid=owner_guid,
                owner_label=owner_label,
                field_name=spec.field_name,
                item_name=_item_label(anc),
                item_guid=_guid_str(anc),
                reason=(
                    f"source writing system {src_id!r} "
                    "absent in target"
                ),
            ))
            continue
        field_props[tgt_id] = text
    relocations = []
    relocation_fallback = []
    if not field_props and pending_drops:
        # Every source WS dropped. Relocate the best-alt text into the
        # target's DEFAULT ANALYSIS WS only when (a) that WS resolves
        # explicitly and (b) the best alt's source WS is known NOT to be
        # vernacular (vernacular text under an analysis WS is misleading).
        # Otherwise keep the plain drops and leave the field empty
        # (issue #129 follow-up). Issue #176: same alternative `_best_text`
        # picks; `best_src_id` is None for an unresolved handle (unknown
        # WS) -> never relocated.
        best_src_id, best_text = _best_alt(field_ms, source_handle_to_id)
        dest_id = _default_analysis_ws_id(ops, target_ws_by_id)
        if (best_text and dest_id is not None
                and best_src_id is not None
                and source_vern_ids is not None
                and best_src_id not in source_vern_ids
                # Issue #175: only relocate within one script; unknown
                # script -> skip.
                and _ws_script(best_src_id) is not None
                and _ws_script(best_src_id) == _ws_script(dest_id)):
            field_props = {dest_id: best_text}
            relocations.append(_drop_record(
                owner_kind=spec.owner_class,
                owner_guid=owner_guid,
                owner_label=owner_label,
                field_name=spec.field_name,
                item_name=_item_label(anc),
                item_guid=_guid_str(anc),
                reason=(
                    f"relocated: {field_name} text from source "
                    f"writing system {best_src_id!r} written into "
                    f"target default analysis writing system "
                    f"{dest_id!r} (no source writing system "
                    "present in target)"
                ),
                relocated=True,
            ))
            relocation_fallback = pending_drops
            pending_drops = []
    return field_props, pending_drops, relocations, relocation_fallback, ms_errors


def predict_create_relocations(ancestors, target, spec, *, source=None,
                               ws_map=None, owner_guid="", owner_label="",
                               target_list=None) -> tuple:
    """Preview prediction of CREATE-arm relocations (issue #286).

    Read-only twin of the writer's relocation classification: for every
    ancestor Move would actually create (absent from `target_list`, the
    same reuse check the CREATE loop makes), classify its fingerprint
    fields with `_classify_create_field` and return the ``relocated=True``
    records Move will emit if its write succeeds. Supersedes the #169-era
    "Preview never shows relocations" posture: classification of records
    into `relocated_items` still happens once, at report build
    (`is_relocated_record`), but the records themselves are now decided at
    plan time, so a Preview report shows them before Move writes.

    Returns ``()`` when the source WS inventory cannot be resolved
    (`source is None` or no handle table) -- the writer's legacy branch
    emits no relocation record either, so prediction stays honest."""
    if source is None:
        return ()
    ops = getattr(target, "PossibilityLists", None)
    if ops is None:
        return ()
    source_handle_to_id = _project_handle_to_id(
        source, include_stored_inactive=True)
    if not source_handle_to_id:
        return ()
    target_ws_by_id = _resolve_target_ws_by_id(ops)
    source_vern_ids = _source_vernacular_ids(source)
    source_active_ids = _active_ws_ids(source)
    predicted = []
    for anc in ancestors or ():
        if _find_in_possibility_list(target_list, _guid_str(anc)) is not None:
            continue  # Move reuses it; no CREATE content copy, no relocation
        for field_name in _FINGERPRINT_FIELDS:
            field_ms = getattr(anc, field_name, None)
            if field_ms is None:
                continue
            _props, _losses, relocations, _fallback, _errors = (
                _classify_create_field(
                    field_name, field_ms, anc, spec, owner_guid,
                    owner_label, ops=ops,
                    source_handle_to_id=source_handle_to_id,
                    target_ws_by_id=target_ws_by_id, ws_map=ws_map,
                    source_vern_ids=source_vern_ids,
                    source_active_ids=source_active_ids))
            predicted.extend(relocations)
    return tuple(predicted)


def apply_reference(decision, target, owner_obj, spec: "ReferenceFieldSpec", cache: dict, tag,
                     ws_map=None, source=None, dropped=None,
                     owner_guid="", owner_label=""):
    """Move-mode executor for one `ReferenceDecision` (contracts/
    reference-resolver.md). Returns the target item the owner should
    reference, or None.

    `decision is None` (source_item was unset) is the FR-007 non-destructive
    no-op: `owner_obj`'s field is left completely untouched.

    `ws_map` (WS-keying hardening, this cycle): optional
    ``{source_ws_id: target_ws_id}`` dict, forwarded through to
    `conflict.apply_update_semantic`/`ApplySyncableProperties` on the
    UPDATE/CREATE write paths, exactly like `categories.py`'s existing
    closure UPDATE sites (`target.Senses.ApplySyncableProperties(...,
    ws_map=ws_map)` etc.). Defaults to `None` (identity: a source Id maps
    to the same target Id when no rename is configured) so every existing
    caller (and every unit test built before this parameter existed)
    continues to work unchanged.

    `owner_guid` / `owner_label` (issue #285): identity of the owning object.
    Prefer these over reading ``owner_obj`` (which is often ``None`` for
    COLLECTION fields). Every drop this function emits is already owned and
    appended exactly once via ``append_dropped_once``; callers must not
    restamp or re-dedup.

    `source` (this cycle's structural fix): optional SOURCE FLExProject
    handle (e.g. `context.source_handle`). When given, the UPDATE/CREATE
    write paths key their multistring props by the SOURCE's OWN real
    handle->Id resolver (`_project_handle_to_id(source)`) -- no content- or
    order-based guessing at all. When `None` (default -- callers not yet
    threading it through, and most of this file's own unit fakes),
    `_best_effort_id_keyed` is used instead (documented legacy heuristic).

    `dropped` (this cycle's structural fix): optional
    ``list[DroppedItemRecord]`` out-collector. When `source` resolves a
    source WS Id that has NO counterpart in the target's registered
    inventory -- a write `ApplySyncableProperties` would otherwise silently
    skip (`ws_map`-translated Id absent from `target_ws_by_id`) -- exactly
    one already-owned `DroppedItemRecord` is appended here (via
    ``append_dropped_once``, issue #285) instead of the loss going
    unrecorded (Principle I / contracts/dropped-item-report.md never-silent
    gate). Defaults to `None` (no collector -- the drop still isn't written,
    it just isn't reported either, matching every caller built before this
    parameter existed).
    """
    if decision is None:
        return None

    if __package__:
        from . import conflict
        from .residue import apply_residue
    else:
        import conflict  # type: ignore
        from residue import apply_residue  # type: ignore

    # Issue #285: resolve owner identity once; every drop below is stamped.
    _owner_errors: list = []
    owner_guid, owner_label = _resolve_owner_ids(
        owner_obj, owner_guid=owner_guid, owner_label=owner_label,
        errors=_owner_errors)
    if _owner_errors and not (owner_guid and owner_label):
        # Identity actually degraded (a recovered label/guid is no loss):
        # report it on the same sink every other drop here uses, instead
        # of the log line alone.
        append_dropped_once(dropped, _drop_record(
            owner_kind=spec.owner_class,
            owner_guid=owner_guid,
            owner_label=owner_label or "(unknown owner)",
            field_name=spec.field_name,
            item_name=_item_label(decision.source_item),
            item_guid=_guid_str(decision.source_item),
            reason="owner identity read failed: " + "; ".join(_owner_errors),
        ))

    if source is None and decision.action in (
        ReferenceAction.UPDATE, ReferenceAction.CREATE,
    ):
        # Tripwire (cycle-5 cleanup): `source_handle` is a required,
        # non-Optional `TransferContext` field (models.py) -- production
        # ALWAYS threads a real source project handle through
        # `categories.py`'s `_apply_reference_fields`/`_decide_reference_fields`
        # call sites. Reaching UPDATE/CREATE here with `source=None` means
        # the bare deterministic `_best_effort_id_keyed` exact-Id-match
        # fallback is about to run instead of the real per-project WS
        # resolver -- expected only from a test double built before the
        # `source` parameter existed, never from a live transfer.
        _log.warning(
            "apply_reference: source handle resolver is None for %s.%s "
            "(action=%s) -- falling back to the deterministic "
            "exact-Id-match heuristic instead of the real source project "
            "WS resolver. Production always threads source_handle "
            "(a required TransferContext field); this indicates a caller "
            "has not been updated to pass it.",
            spec.owner_class, spec.field_name, decision.action,
        )

    if decision.action == ReferenceAction.LINK:
        target_item = decision.target_item
        if target_item is None:
            # Issue #146: a planned LINK (Preview placeholder) reached the
            # apply path without being rebound -- nothing was written.
            _log.warning(
                "apply_reference: LINK with no target_item for %s.%s "
                "(planned=%s, source=%s) -- nothing written; a Preview-planned "
                "LINK was not rebound against Move's cache.",
                spec.owner_class, spec.field_name,
                getattr(decision, "planned", False), _item_label(decision.source_item),
            )
            append_dropped_once(dropped, _drop_record(
                owner_kind=spec.owner_class,
                owner_guid=owner_guid,
                owner_label=owner_label,
                field_name=spec.field_name,
                item_name=_item_label(decision.source_item),
                item_guid=_guid_str(decision.source_item),
                reason=(
                    "LINK not written: no target_item (Preview-planned LINK "
                    "was not rebound against Move's cache)"
                ),
            ))
        if owner_obj is not None and target_item is not None:
            # R6 scalar (all four arms): no read-back existed here; a
            # raising set bubbles as before (catch=() -- callers'
            # fail-soft sinks record it), a silent no-op now raises
            # WRITE_FAILED into that same sink instead of returning the
            # item as if wired.
            verified_setattr_or_raise(
                owner_obj, spec.field_name, target_item,
                label=spec.field_name, catch=(), log=_log)
        return target_item

    if decision.action == ReferenceAction.REPORT_DROPPED:
        # Divergence case (target_item set): LINK the existing item -- the
        # DroppedItemRecord was already produced by decide_reference.
        # Target-list-absent case (target_item is None): write nothing,
        # leave owner_obj's field unchanged.
        target_item = decision.target_item
        if owner_obj is not None and target_item is not None:
            verified_setattr_or_raise(
                owner_obj, spec.field_name, target_item,
                label=spec.field_name, catch=(), log=_log)
        return target_item

    if decision.action == ReferenceAction.UPDATE:
        target_item = decision.target_item
        source_item = decision.source_item
        ops = target.PossibilityLists
        # Propagate the SAME per-WS multistring set `divergence_fingerprint`
        # compared (Name/Abbreviation/Description alts across ALL writing
        # systems) -- not just `ops.GetSyncableProperties`'s single
        # best/default-WS text, which under-propagated WS-specific
        # divergences the fingerprint already detected. `_multistring_dict`
        # returns `{}` for an absent field, and `conflict.apply_update_semantic`
        # (via `conflict._is_empty`'s dict-aware check) already treats an
        # empty/unset dict as "skip" -- so this can never blank a target WS
        # alt from an empty/unset source alt (FR-007 non-destructive
        # invariant), it can only add/update alts the source actually has.
        #
        # WS-keying hardening (this cycle's structural fix): `ApplySyncable
        # Properties` matches a multistring prop value by writing-system
        # **Id**, not handle (the authoritative, confirmed-live
        # `BaseOperations` contract) -- so `src_props[field]` must be
        # Id-keyed. When `source` is given, `_multistring_dict` translates
        # the source's raw handle-keyed snapshot straight to Id via the
        # SOURCE's own real `_project_handle_to_id(source)` resolver -- no
        # content-matching against the target at all (the deleted
        # `_id_keyed_multi_ws` heuristic). `target_ws_by_id` (`{id: handle}`,
        # from the TARGET side) still comes from `_resolve_target_ws_by_id`.
        # Any (ws_map-translated) source Id absent from `target_ws_by_id` is
        # exactly the case `ApplySyncableProperties` would silently
        # `continue`-skip -- reported here as a `DroppedItemRecord` instead
        # (Principle I) rather than reproducing that silence. `tgt_props` is
        # ALSO built Id-keyed (not handle-keyed) so `apply_update_semantic`'s
        # identical-skip actually matches an unchanged alt run-over-run.
        target_ws_by_id = _resolve_target_ws_by_id(ops)  # {id: handle}
        target_id_by_handle = {h: i for i, h in target_ws_by_id.items()}
        source_handle_to_id = (_project_handle_to_id(source, include_stored_inactive=True)
                               if source is not None else {})
        source_active_ids = _active_ws_ids(source) if source is not None else None
        src_props = {}
        tgt_props = {}
        for field_name in _FINGERPRINT_FIELDS:
            src_ms = getattr(source_item, field_name, None)
            tgt_ms = getattr(target_item, field_name, None)
            _ms_errors: list = []
            tgt_snapshot_handle = _multistring_dict(
                tgt_ms, errors=_ms_errors)  # {handle: text}
            tgt_props[field_name] = {
                target_id_by_handle[h]: t
                for h, t in tgt_snapshot_handle.items()
                if h in target_id_by_handle
            } if target_id_by_handle else tgt_snapshot_handle

            if source_handle_to_id:
                # Translate the source's raw handle-keyed snapshot to its
                # OWN source Ids first (`_multistring_dict` + the real
                # per-project resolver -- no content-matching at all), THEN
                # apply `ws_map` (source id -> target id) exactly ONCE here
                # so the resulting dict is already TARGET-id-keyed. This
                # (rather than also forwarding `ws_map` to
                # `ApplySyncableProperties` below) avoids double-applying
                # the rename, and lets `tgt_props` -- also target-id-keyed
                # (QC P2) -- do a genuine apples-to-apples identical-skip
                # comparison in `apply_update_semantic`.
                src_id_keyed = _multistring_dict(
                    src_ms, source_handle_to_id, errors=_ms_errors)  # {src_id: text}
                field_props = {}
                for src_id, text in src_id_keyed.items():
                    if not text:
                        continue
                    if _inactive_not_carried(src_id, source_active_ids, ws_map):
                        continue  # per-WS loss record covers it (#305)
                    tgt_id = ws_map.get(src_id, src_id) if ws_map else src_id
                    if tgt_id not in target_ws_by_id:
                        # `ApplySyncableProperties` would silently `continue`
                        # -skip this exact case (no valid target handle for
                        # the mapped Id) -- report it instead of reproducing
                        # that silence (Principle I).
                        append_dropped_once(dropped, _drop_record(
                            owner_kind=spec.owner_class,
                            owner_guid=owner_guid,
                            owner_label=owner_label,
                            field_name=spec.field_name,
                            item_name=_item_label(source_item),
                            item_guid=_guid_str(source_item),
                            reason=(
                                f"source writing system {src_id!r} absent "
                                "in target"
                            ),
                        ))
                        continue
                    field_props[tgt_id] = text
                src_props[field_name] = field_props
            else:
                src_snapshot_handle = _multistring_dict(
                    src_ms, errors=_ms_errors)
                src_props[field_name] = _best_effort_id_keyed(
                    src_snapshot_handle, tgt_snapshot_handle, target_ws_by_id)
            if _ms_errors:
                # An unreadable alternative is absent from the snapshot
                # above, so the compare/write proceeded without it --
                # report the partial snapshot, never let it read as
                # "source/target simply has no such alt".
                append_dropped_once(dropped, _drop_record(
                    owner_kind=spec.owner_class,
                    owner_guid=owner_guid,
                    owner_label=owner_label,
                    field_name=spec.field_name,
                    item_name=_item_label(source_item),
                    item_guid=_guid_str(source_item),
                    reason=(
                        f"{field_name} multistring read incomplete: "
                        + "; ".join(_ms_errors)
                    ),
                ))
        # `ws_map` was already applied above (when `source_handle_to_id` was
        # available) to build target-id-keyed `src_props` directly, so it is
        # NOT forwarded again here -- that would double-translate. The
        # `source is None` (legacy best-effort) branch never produced a
        # source-id-keyed dict in the first place (`_best_effort_id_keyed`
        # already resolves straight to target ids), so `ws_map` was never
        # needed on this call in either branch; kept as an explicit `None`
        # rather than silently reusing the caller's `ws_map` to make that
        # invariant obvious at the call site.
        conflict.apply_update_semantic(
            src_props, tgt_props, ops, target_item, ws_map=None,
            dropped=dropped, owner_kind=spec.owner_class,
            owner_guid=owner_guid, owner_label=owner_label,
            label=f"[{spec.owner_class}.{spec.field_name}]")
        if owner_obj is not None:
            verified_setattr_or_raise(
                owner_obj, spec.field_name, target_item,
                label=spec.field_name, catch=(), log=_log)
        return target_item

    if decision.action == ReferenceAction.CREATE:
        ancestors = decision.ancestors_to_create
        if not ancestors:
            return None
        target_list = spec.target_list_path(target)
        if target_list is None:
            return None  # target list vanished between decide/apply -- fail soft

        from SIL.LCModel import (
            ICmPossibilityFactory,
            ICmPossibility,
            ICmPossibilityList,
            ICmSemanticDomainFactory,
            ICmAnthroItemFactory,
            IMoMorphTypeFactory,
            ILexEntryTypeFactory,
            IPartOfSpeechFactory,
        )
        from System import Guid as DotNetGuid

        cm_cache = target.Cache
        ws = cm_cache.DefaultAnalWs

        # Typed factory by the TARGET list's ItemClsid (bug 2b) -- creating
        # via the generic ICmPossibilityFactory unconditionally wrong-classed
        # items in a typed list (e.g. ItemClsid 66 = CmSemanticDomain would be
        # created as a bare clsid-7 CmPossibility). Mapping confirmed live on
        # Ejagham Mini across every list REFERENCE_FIELD_MAP currently drives:
        # 66=CmSemanticDomain, 26=CmAnthroItem, 5042=MoMorphType, 5118=
        # LexEntryType (027 US2/US3, VariantEntryTypesOA/ComplexEntryTypesOA --
        # same `ILexEntryTypeFactory.Create(Guid)` 1-arg idiom
        # `categories.complex_form_types_execute_action` already uses), 7=
        # generic CmPossibility (SenseTypes/UsageTypes/DomainTypes/
        # DialectLabels/PublicationTypes/Languages/Status/TranslationTags).
        # 5049 = PartOfSpeech -- a reversal category (ReversalIndex.
        # PartsOfSpeechOA, R5-scoped to the TARGET index's own list, never
        # LangProject.PartsOfSpeechOA). `IPartOfSpeechFactory` has NO 1-arg
        # `Create(Guid)` overload at all -- only owner-taking overloads
        # (`Create(Guid, ICmPossibilityList)` for a root, `Create(Guid,
        # IPartOfSpeech)` for a child, which auto-owns under the parent's
        # `SubPossibilitiesOS`). Confirmed live: scratchpad/build025_fixture.py's
        # `fac.Create(guid, en_poslist)` / `fac.Create(guid, parent)`. This is
        # therefore handled as a SEPARATE owner-taking branch below (see
        # `item_clsid == 5049` special-case in the ancestor loop) -- it is
        # NEVER routed through the generic create-then-`_add_to_owner` idiom
        # the other rows in this map share.
        factory_by_item_clsid = {
            66: ICmSemanticDomainFactory,
            26: ICmAnthroItemFactory,
            5042: IMoMorphTypeFactory,
            5118: ILexEntryTypeFactory,
            7: ICmPossibilityFactory,
            5049: IPartOfSpeechFactory,
        }
        item_clsid = getattr(target_list, "ItemClsid", None)
        factory_iface = factory_by_item_clsid.get(item_clsid)
        if factory_iface is None:
            # Defensive fail-loud path (Principle I): no current field-map
            # list hits this (all confirmed mapped above), but a FUTURE
            # unmapped clsid must never silently fall back to the generic
            # factory -- that risks wrong-classing the new item.
            leaf = decision.source_item
            unmapped_dropped = _drop_record(
                owner_kind=spec.owner_class,
                owner_guid=owner_guid,
                owner_label=owner_label,
                field_name=spec.field_name,
                item_name=_item_label(leaf),
                item_guid=_guid_str(leaf),
                reason=f"unmapped item class {item_clsid} for CREATE",
            )
            raise UnmappedItemClassError(unmapped_dropped)
        # Issue #42 (live-proven on a constructed fixture): the 1-arg
        # `Create(Guid)` is NOT declared on ICmPossibilityFactory /
        # ICmSemanticDomainFactory / ICmAnthroItemFactory / IMoMorphTypeFactory
        # -- it is inherited from `ILcmFactory<T>`, and because those four
        # interfaces declare their OWN (owner-taking) `Create` overloads,
        # pythonnet's binder on the interface-cast wrapper sees only those and
        # raises `TypeError: No method matches given arguments ...
        # .Create: (<class 'System.Guid'>)`. Every CREATE on clsid 7/66/26/5042
        # therefore failed (and the caller's fail-soft swallow hid it). The
        # UNCAST factory object `GetFactory` returns is the concrete
        # `CmPossibilityFactory` etc., whose public `Create(Guid)` binds
        # (probed live: raw and ServiceLocator factories bind it for the four
        # interfaces above; the cast wrapper fails for all four and binds
        # for ILexEntryTypeFactory / IMoInflAffixSlotFactory). Interfaces that
        # declare no `Create` of their own (ILexEntryTypeFactory) bind either
        # way. The interface-cast wrapper is kept for the 5049 branch, whose
        # owner-taking overloads are explicit interface members that the
        # concrete type does NOT expose publicly.
        raw_factory = target.GetFactory(factory_iface)
        factory = factory_iface(raw_factory)

        parent_target_item = None  # None => Add to the list root
        created_item = None
        for anc in ancestors:
            anc_guid = _guid_str(anc)
            existing = cache.get(anc_guid) or _find_in_possibility_list(target_list, anc_guid)
            if existing is not None:
                created_item = existing
            else:
                parsed_guid = DotNetGuid.Parse(anc_guid)
                if item_clsid == 5049:
                    # `IPartOfSpeechFactory` has no 1-arg `Create(Guid)` --
                    # the owner-taking overload performs ownership itself
                    # (root -> the index's OWN `PartsOfSpeechOA` list, child
                    # -> the just-created parent `IPartOfSpeech`, auto-owned
                    # under its `SubPossibilitiesOS`). There is NO separate
                    # `_add_to_owner` call here -- doing so would be either
                    # redundant (factory already added it) or, worse, a
                    # second/wrong-collection add.
                    owner = (
                        ICmPossibilityList(target_list)
                        if parent_target_item is None
                        else parent_target_item
                    )
                    new_obj = factory.Create(parsed_guid, owner)
                else:
                    # UNCAST factory -- see the issue #42 note above.
                    new_obj = raw_factory.Create(parsed_guid)
                    if parent_target_item is None:
                        _add_to_owner(
                            new_obj, ICmPossibilityList(target_list).PossibilitiesOS,
                            "ICmPossibilityFactory", anc_guid,
                        )
                    else:
                        _add_to_owner(
                            new_obj, ICmPossibility(parent_target_item).SubPossibilitiesOS,
                            "ICmPossibilityFactory", anc_guid,
                        )
                # CREATE-path content audit (this cycle, LEAD decision):
                # possibility Name/Abbreviation/Description are copied as
                # FULL multi-WS (Id-keyed dicts), NOT best-alt -- a freshly
                # created item deserves the same WS fidelity `apply_reference`
                # UPDATE now gives an existing one.
                #
                # WS-keying structural fix (this cycle): when `source` is
                # given, translate straight from the ancestor's raw
                # handle-keyed alts to its OWN source Ids
                # (`_project_handle_to_id(source)`), then through `ws_map`
                # -- no content-matching or elimination against the target
                # at all (the deleted `_id_keyed_multi_ws` heuristic). A
                # mapped Id absent from the target's own registered
                # inventory is reported as a `DroppedItemRecord` (Principle
                # I) rather than silently dropped. When `source` is `None`
                # (legacy fallback -- a caller not yet threading it
                # through), `_best_effort_id_keyed` resolves as best it can
                # against an empty target snapshot (a brand-new `new_obj`
                # has nothing to content-match against, so this reduces to
                # its best-similarity/elimination pass over the target's
                # registered ids); either way, an ancestor whose alts still
                # can't be Id-resolved falls back to `_best_text`'s single
                # best-alt string (pre-cycle behaviour) so CREATE never
                # regresses to writing nothing at all.
                ops = target.PossibilityLists
                target_ws_by_id = _resolve_target_ws_by_id(ops)
                source_handle_to_id = (
                    _project_handle_to_id(source, include_stored_inactive=True)
                    if source is not None else {}
                )
                create_props = {}
                # Issue #169: records for THIS item are buffered and emitted
                # only once the outcome of `ApplySyncableProperties` is known
                # -- a `relocated:` record claims text WAS written, so it may
                # only be reported if the write succeeded.
                item_losses = []          # real losses (plain drops)
                item_relocations = []     # relocated=True records
                relocation_fallback = []  # the per-WS drops each relocation replaced
                # owner_guid/owner_label already resolved at apply entry (#285)
                source_vern_ids = (
                    _source_vernacular_ids(source) if source_handle_to_id else None
                )
                source_active_ids = (
                    _active_ws_ids(source) if source is not None else None)
                for field_name in _FINGERPRINT_FIELDS:
                    field_ms = getattr(anc, field_name, None)
                    if field_ms is None:
                        continue
                    _ms_errors = []
                    if source_handle_to_id:
                        # Issue #286: the shared classification Preview
                        # prediction consumes (`_classify_create_field`), so
                        # the relocation Preview shows is the one Move makes.
                        (field_props, pending_drops, field_relocations,
                         field_fallback, _ms_errors) = _classify_create_field(
                            field_name, field_ms, anc, spec, owner_guid,
                            owner_label, ops=ops,
                            source_handle_to_id=source_handle_to_id,
                            target_ws_by_id=target_ws_by_id, ws_map=ws_map,
                            source_vern_ids=source_vern_ids,
                            source_active_ids=source_active_ids)
                        item_relocations.extend(field_relocations)
                        relocation_fallback.extend(field_fallback)
                        item_losses.extend(pending_drops)
                        if field_props:
                            create_props[field_name] = field_props
                    else:
                        # Legacy `source is None` branch: the source WS Ids are
                        # unknown, so no per-WS "absent in target" drops are
                        # recorded here (nothing to replace with a relocation
                        # record) and the best alt's source WS cannot be
                        # classified vernacular/analysis (ruling 2 cannot
                        # apply). Ruling 3 still does: `_wrap_plain_text` now
                        # uses only the explicitly resolved default analysis
                        # WS and yields nothing otherwise.
                        src_snapshot = _multistring_dict(
                            field_ms, errors=_ms_errors)
                        if not src_snapshot:
                            if _ms_errors:
                                item_losses.append(_drop_record(
                                    owner_kind=spec.owner_class,
                                    owner_guid=owner_guid,
                                    owner_label=owner_label,
                                    field_name=spec.field_name,
                                    item_name=_item_label(anc),
                                    item_guid=_guid_str(anc),
                                    reason=(
                                        f"{field_name} multistring read "
                                        "incomplete: "
                                        + "; ".join(_ms_errors)
                                    ),
                                ))
                            continue
                        id_keyed = _best_effort_id_keyed(src_snapshot, {}, target_ws_by_id)
                        id_keyed = id_keyed or _wrap_plain_text(
                            _best_text(field_ms), ops, target_ws_by_id)
                        if id_keyed:
                            create_props[field_name] = id_keyed
                    if _ms_errors:
                        # Unreadable alternative(s) never reached
                        # create_props; the created item is missing them.
                        item_losses.append(_drop_record(
                            owner_kind=spec.owner_class,
                            owner_guid=owner_guid,
                            owner_label=owner_label,
                            field_name=spec.field_name,
                            item_name=_item_label(anc),
                            item_guid=_guid_str(anc),
                            reason=(
                                f"{field_name} multistring read incomplete: "
                                + "; ".join(_ms_errors)
                            ),
                        ))
                apply_failure = None
                try:
                    # `ws_map` was already applied above (source-resolver
                    # branch) to build target-id-keyed `create_props`
                    # directly, so it is NOT forwarded again here (would
                    # double-translate) -- same invariant as the UPDATE arm.
                    ops.ApplySyncableProperties(new_obj, create_props, ws_map=None)
                except Exception as exc:
                    # Issue #129: was `except (AttributeError, TypeError):
                    # pass`. The item already exists and is owned, so it is
                    # still residue-tagged, cached and linked; the failed
                    # content copy is recorded, never swallowed.
                    _log.warning(
                        "apply_reference CREATE: ApplySyncableProperties failed "
                        "for %s: %r", _guid_str(anc), exc)
                    apply_failure = _drop_record(
                        owner_kind=spec.owner_class,
                        owner_guid=owner_guid,
                        owner_label=owner_label,
                        field_name=spec.field_name,
                        item_name=_item_label(anc),
                        item_guid=_guid_str(anc),
                        reason=(
                            "created item's Name/Abbreviation/Description "
                            f"could not be copied: {exc!r}"
                        ),
                    )
                if apply_failure is not None:
                    # Nothing was written: no relocation happened. The
                    # failure goes FIRST so it is the loss the
                    # collector's first-in dedup keeps; the per-WS drops
                    # the relocations had replaced are losses again.
                    append_dropped_once(dropped, apply_failure)
                    for rec in item_losses:
                        append_dropped_once(dropped, rec)
                    for rec in relocation_fallback:
                        append_dropped_once(dropped, rec)
                else:
                    for rec in item_losses:
                        append_dropped_once(dropped, rec)
                    for rec in item_relocations:
                        append_dropped_once(dropped, rec)
                apply_residue(new_obj, ws, tag, class_name=_anc_class_name(anc))
                cache[anc_guid] = new_obj
                created_item = new_obj
            parent_target_item = created_item

        if owner_obj is not None and created_item is not None:
            verified_setattr_or_raise(
                owner_obj, spec.field_name, created_item,
                label=spec.field_name, catch=(), log=_log)
        return created_item

    return None


# ============================================================================
# Feature 030 (US2) -- dynamic-owner thesaurus resolver
# ============================================================================
#
# `LexSense.ThesaurusItemsRC` targets a generic `CmPossibility` with NO fixed
# home list (legacy, dynamic-owner), so it cannot be a static
# `REFERENCE_FIELD_MAP` row. 030 discovers the owning `ICmPossibilityList`
# per item by walking `.Owner`, mirrors it onto the target by owner-class +
# `OwningFlid` (both LCM-model-stable), then delegates the item's
# create/link/update/report to the SAME `decide_reference`/`apply_reference`
# 024 machinery via a synthetic per-item `ReferenceFieldSpec`.
#
# Possibility-list GUIDs are NOT stable across projects (live-confirmed 030
# research Finding 3: source SemanticDomainList c924bfce != target 90aa3d0a),
# so the owning list is NEVER matched by its GUID -- only by owner+flid, with a
# Name fallback for custom-owned lists.

_OWNER_WALK_DEPTH_CAP = 32


def _cast_possibility_list(obj):
    """Return `obj` cast to `ICmPossibilityList`, or None if it is not one.

    A node is confirmed to be a possibility list only when the (cast) object
    actually exposes `PossibilitiesOS` -- a `CmPossibility` has
    `SubPossibilitiesOS`, not `PossibilitiesOS`, so this cleanly distinguishes
    the two. The `PossibilitiesOS` post-check is required (not just the cast):
    real pythonnet raises on a bad interface cast, but a test's identity-cast
    `SIL.LCModel` stub returns ANY object unchanged, so the cast succeeding is
    not by itself proof the object is a list."""
    try:
        from SIL.LCModel import ICmPossibilityList
        casted = ICmPossibilityList(obj)
    except Exception:
        casted = obj  # real: non-list cast raised; stub-absent: use obj directly
    return casted if hasattr(casted, "PossibilitiesOS") else None


def discover_owning_possibility_list(item):
    """Walk `item.Owner` upward to the owning `ICmPossibilityList` (030 US2,
    research Finding 4). Returns the owning list or None. Never raises.

    The first hop (the item itself) is a `CmPossibility`, not a list, so the
    loop naturally steps to `.Owner` until the first successful list cast --
    depth-capped and null-owner-guarded so it can never spin."""
    if item is None:
        return None
    try:
        from SIL.LCModel import ICmObject
        cur = ICmObject(item)
    except Exception:
        cur = item  # fakes / offline
    for _ in range(_OWNER_WALK_DEPTH_CAP):
        as_list = _cast_possibility_list(cur)
        if as_list is not None:
            return as_list
        owner = getattr(cur, "Owner", None)
        if owner is None:
            return None
        cur = owner
    return None


# ---- target-lookup failure vs genuine absence (issue #42) ------------------
#
# The target-side mirror helpers below answer "does the target have this?" by
# returning None. A blanket `except Exception` made that None mean BOTH "the
# target genuinely does not have it" and "the lookup itself blew up", so the
# resulting `DroppedItemRecord.reason` read as target-missing even when the
# true cause was a COM/LCM failure. These helpers stay fail-soft (they still
# never raise -- a partial transfer must not become a crash), but they now
# separate the two: the EXPECTED shapes below mean "not present / not
# applicable" and return None quietly, while anything else is logged with a
# traceback AND appended to the caller's optional `errors` accumulator so the
# drop reason can say the presence is UNKNOWN rather than absent.

# ImportError  : no `SIL.LCModel` host at all (offline / unit-test context).
# AttributeError, TypeError : the object does not carry the property/shape the
#                            lookup needs (fakes, absent optional owned objs).
# ValueError   : a malformed value reached a cast/conversion.
_EXPECTED_LOOKUP_ERRORS = (ImportError, AttributeError, TypeError, ValueError)


def _note_lookup_error(errors, where: str, exc: BaseException) -> None:
    """Record an UNEXPECTED target-lookup exception (issue #42). Always logged
    with a traceback -- never silent -- even when the caller passed no
    accumulator; `errors` (when given) additionally carries a short rendering
    up to whoever builds the `DroppedItemRecord.reason`."""
    _log.warning("%s: unexpected target-lookup failure: %r",
                 where, exc, exc_info=True)
    if errors is not None:
        errors.append("%s: %s: %s" % (where, type(exc).__name__, exc))


def _target_singleton_owner(target, owner_class_name, errors=None):
    """The target's unique owner object for a singleton owner class
    (`LangProject` / `LexDb`); None for any other class (custom-owned lists
    fall through to the Name match). Never raises; an unexpected failure is
    logged and recorded in `errors` (issue #42)."""
    try:
        from SIL.LCModel import ILangProject, ILexDb
        lp = ILangProject(target.Cache.LangProject)
        if owner_class_name == "LangProject":
            return lp
        if owner_class_name == "LexDb":
            return ILexDb(lp.LexDbOA)
    except _EXPECTED_LOOKUP_ERRORS:
        return None
    except Exception as exc:  # noqa: BLE001 -- recorded, not swallowed
        _note_lookup_error(errors, "target singleton owner %r" % owner_class_name, exc)
        return None
    return None


def _target_list_by_owner_flid(target, src_owner, flid, errors=None):
    """Mirror the source list's location onto the target: same owner class +
    same `OwningFlid` (both model-stable) -> the equivalent target list.
    Returns the target `ICmPossibilityList` or None. Never raises; an
    unexpected failure is logged and recorded in `errors` (issue #42)."""
    try:
        from SIL.LCModel import ICmObject, ICmPossibilityList
        owner_class = ICmObject(src_owner).ClassName
    except _EXPECTED_LOOKUP_ERRORS:
        return None
    except Exception as exc:  # noqa: BLE001 -- recorded, not swallowed
        _note_lookup_error(errors, "source list owner class", exc)
        return None
    tgt_owner = _target_singleton_owner(target, owner_class, errors=errors)
    if tgt_owner is None:
        return None
    try:
        sda = target.Cache.DomainDataByFlid
        hvo = sda.get_ObjectProp(tgt_owner.Hvo, flid)
        if not hvo:
            return None
        obj = target.Cache.ServiceLocator.ObjectRepository.GetObject(hvo)
        return ICmPossibilityList(obj)
    except _EXPECTED_LOOKUP_ERRORS:
        return None
    except Exception as exc:  # noqa: BLE001 -- recorded, not swallowed
        _note_lookup_error(
            errors, "target list by owner %s + flid %r" % (owner_class, flid), exc)
        return None


def _list_name_key(lst) -> str:
    """Lowercased best-alt Name of a possibility list, or "" -- the Name-match
    fallback key (research Finding 3)."""
    return _item_label(lst).strip().lower()


def _iter_target_possibility_lists(target, errors=None):
    """Yield the target's discoverable `ICmPossibilityList`s for the Name
    fallback: a fake target's `possibility_lists` iterable when present, else
    every DISTINCT list DERIVED from `REFERENCE_FIELD_MAP` itself (cycle-2
    fix) -- rather than a separately hand-maintained accessor tuple that can
    (and did) silently drift out of sync with the closed dispatch table. This
    closes a latent gap where `TranslationTagsOA` (`CmTranslation.TypeRA`),
    `LexDbOA.VariantEntryTypesOA` and `LexDbOA.ComplexEntryTypesOA` were
    MISSING from the old hardcoded set -- a thesaurus item owned by one of
    those lists would DROP-report instead of Name-match LINK.

    Each `spec.target_list_path` is called with `target` exactly like the
    024 resolver does; any row whose accessor raises (e.g. a real
    `MoForm.StemNameRA` row whose `target_list_path` is `None`, or a project
    missing an optional owned object) or whose result is not itself a
    `PossibilitiesOS`-bearing list (e.g. `MoForm.PhoneEnvRC` ->
    `PhonologicalDataOA.EnvironmentsOS`, a flat owned sequence with no
    `PossibilitiesOS` nesting) is naturally skipped -- no special-casing
    needed, the `hasattr` guard alone excludes both. Distinct lists are
    de-duplicated by `id()` since several rows in the map legitimately share
    the same underlying list (e.g. `PublishIn`/`DoNotPublishInRC` both ->
    `PublicationTypesOA`). Never raises; skips any row whose accessor is
    `None` or fails. An UNEXPECTED accessor failure (not the expected
    absent-optional shapes) is recorded in ``errors`` when given, so a
    Name-match miss can say the target inventory was only partially
    readable instead of reading as "no such list"."""
    fake = getattr(target, "possibility_lists", None)
    if fake is not None:
        try:
            for lst in fake:
                yield lst
        except Exception as exc:  # noqa: BLE001 -- recorded, not swallowed
            _note_lookup_error(
                errors, "target possibility_lists iteration", exc)
        return
    seen: set = set()
    for spec in REFERENCE_FIELD_MAP:
        if spec.target_list_path is None:
            continue
        try:
            lst = spec.target_list_path(target)
        except _EXPECTED_LOOKUP_ERRORS:
            continue
        except Exception as exc:  # noqa: BLE001 -- recorded, not swallowed
            _note_lookup_error(
                errors,
                f"target possibility list {spec.owner_class}."
                f"{spec.field_name} accessor",
                exc)
            continue
        if lst is None or not hasattr(lst, "PossibilitiesOS"):
            continue
        if id(lst) in seen:
            continue
        seen.add(id(lst))
        yield lst


def _target_list_by_name(target, src_list, errors=None):
    """Fallback: a target possibility list whose Name matches `src_list`'s, or
    None. Never raises; unexpected inventory-read failures go to `errors`."""
    want = _list_name_key(src_list)
    if not want:
        return None
    for cand in _iter_target_possibility_lists(target, errors=errors):
        if _list_name_key(cand) == want:
            return cand
    return None


def mirror_possibility_list_to_target(src_list, target, errors=None):
    """Find the target's equivalent of `src_list` by owner-class + `OwningFlid`
    (primary), falling back to a Name match (030 US2, research Finding 3).
    NEVER matches by list GUID (list GUIDs differ per project). Returns the
    target `ICmPossibilityList` or None. Never raises.

    `errors` (optional list) accumulates UNEXPECTED lookup failures from the
    primary owner+flid matcher so a caller building a drop reason can tell
    "the target has no such list" from "we could not find out" (issue #42).
    The Name fallback is still attempted after a failed primary lookup -- a
    hit there is a real answer and leaves the recorded error informational."""
    if src_list is None:
        return None
    flid = getattr(src_list, "OwningFlid", None)
    owner = getattr(src_list, "Owner", None)
    if flid and owner is not None:
        tgt = _target_list_by_owner_flid(target, owner, flid, errors=errors)
        if tgt is not None:
            return tgt
    return _target_list_by_name(target, src_list, errors=errors)


def _list_is_hierarchical(lst) -> bool:
    """Whether `lst` is a tree-shaped possibility list, read from the LIVE
    `CmPossibilityList.Depth` (LCM `Integer`, min 0 / max 127 per liblcm
    `MasterLCModel.xml`) instead of a hardcoded guess (issue #42).

    Only an explicit `Depth == 1` is treated as flat; 0, 127, absent and
    unreadable all stay hierarchical -- the conservative reading AND the value
    030 previously hardcoded, so nothing changes for the fakes or for any list
    that does not positively say it is flat. Never raises.

    Live-validated on `Ejagham Mini` over all 28 reachable possibility lists
    (FLExTools MCP, 2026-08-10):

    - `Depth == 1` lists (SenseTypes, MorphTypes, Roles, Status, ...): **0 of
      them actually have nesting** -- every one reports
      `tops_with_children = 0`, so "1 means flat" holds live, not just in the
      liblcm sources (`prf.Depth = 1`).
    - `Depth == 127` lists are the trees (Anthro, SemanticDomain,
      PartsOfSpeech) but SOME are flat in a given project (Education,
      ComplexEntryTypes, Locations) -- exactly the "flagged hierarchical even
      when flat here" case the `decide_reference` comment describes, and the
      reason this flag must never gate the CREATE-ancestor walk.
    - `Depth == 0` occurs live AND can genuinely nest: `AnnotationDefsOA` is
      `Depth=0` with 3 of 4 top items carrying children. Treating 0 as flat
      would therefore have been WRONG; hierarchical is correct for it.

    The cast is not decoration: live, `Depth` is absent on an uncast
    `ICmObject` and reappears after `ICmPossibilityList(...)` (it disappears
    and returns together with `PossibilitiesOS`). Both real call paths already
    hand us a cast list -- `_target_list_by_owner_flid` returns
    `ICmPossibilityList(obj)`, and `_iter_target_possibility_lists`' own
    `hasattr(..., "PossibilitiesOS")` guard admits only objects exposing the
    same interface -- but casting here keeps the read correct for any future
    caller that passes a bare `ICmObject` instead of silently falling back to
    the conservative default."""
    casted = _cast_possibility_list(lst)
    if casted is not None:
        lst = casted
    try:
        return int(getattr(lst, "Depth", 0) or 0) != 1
    except (TypeError, ValueError):
        return True


def build_thesaurus_spec(target_list) -> "ReferenceFieldSpec":
    """Synthetic per-item `ReferenceFieldSpec` for a thesaurus reference whose
    owning list has already been discovered + mirrored to `target_list`. Built
    at resolve time (not import time) because the target list is dynamic, so
    `target_list_path` closes over the resolved list rather than an accessor.

    `hierarchical` is DERIVED from the mirrored list's live `Depth`
    (`_list_is_hierarchical`) rather than hardcoded: the flag is
    documentation/census-only (`decide_reference`'s CREATE-ancestor logic is
    driven by the live `OwningPossibility` chain, see the comment there), but
    this spec is forwarded through the same machinery as the accurate
    `REFERENCE_FIELD_MAP` rows, so it should not carry a synthetic value
    (issue #42)."""
    return ReferenceFieldSpec(
        owner_class="LexSense",
        field_name="ThesaurusItemsRC",
        cardinality=ReferenceCardinality.COLLECTION,
        target_list_path=lambda _target: target_list,
        hierarchical=_list_is_hierarchical(target_list),
    )


def _thesaurus_drop(src_item, reason, owner_guid="", owner_label="",
                    dropped=None, context=None) -> "ReferenceDecision":
    """A REPORT_DROPPED decision carrying a 030-specific `DroppedItemRecord`
    (never-silent) for a thesaurus item whose owning list could not be
    discovered/mirrored. Already owned (#285); appended exactly once when
    ``dropped`` is given."""
    record = _drop_record(
        owner_kind="LexSense",
        owner_guid=owner_guid,
        owner_label=owner_label,
        field_name="ThesaurusItemsRC",
        item_name=_item_label(src_item),
        item_guid=_guid_str(src_item),
        reason=reason,
    )
    cats = _categories_mod()
    cats._report_entry_closure_create_failure(dropped, record, context)
    return ReferenceDecision(
        action=ReferenceAction.REPORT_DROPPED,
        source_item=src_item,
        dropped=record,
    )


def _mirror_failure_reason(errors) -> str:
    """Drop reason for a thesaurus item whose owning list could not be mirrored
    -- distinguishing "the target has no equivalent list" from "the lookup
    raised, so target presence is UNKNOWN" (issue #42). Both are still
    never-silent drops; only the triage text differs."""
    if errors:
        return (
            "owning CmPossibilityList lookup FAILED against target -- presence "
            "is UNKNOWN, not confirmed absent (030 dynamic-owner): "
            + "; ".join(errors))
    return ("owning CmPossibilityList has no equivalent in target "
            "(030 dynamic-owner)")


def resolve_thesaurus_item(src_item, target, cache: dict, source=None,
                           owner_guid="", owner_label="", dropped=None,
                           context=None):
    """Resolve one `LexSense.ThesaurusItemsRC` `CmPossibility` (030 US2,
    contracts/thesaurus-dynamic-owner.md). Returns `(decision, spec)`:

    - `(None, None)` when `src_item` is None (FR-007 no-op).
    - `(REPORT_DROPPED decision, None)` when the owning list cannot be
      discovered on the source or mirrored onto the target (FR-005, G-B3).
    - `(decide_reference(...) decision, spec)` otherwise -- the item's
      create/link/update/report is delegated unchanged to 024's resolver via
      the synthetic `spec` (FR-004). Never raises on discovery/mirror.

    `owner_guid` / `owner_label` / `dropped` (issue #285): forwarded so every
    drop is already owned and collected exactly once at the writer.

    Issue #287 remainder: on Move (`context` carries the planned-record
    index) Preview's recorded decision is APPLIED via `decide_or_planned`,
    never re-decided -- including a REPORT_DROPPED for an unmirrorable
    owning list, which stands verbatim even if the list has since become
    mirrorable. No record (Preview itself, or an item Preview never saw)
    decides fresh exactly as before."""
    if src_item is None:
        return None, None
    record = planned_record_for(context, owner_guid, "ThesaurusItemsRC", src_item)
    if record is not None and record.action == ReferenceAction.REPORT_DROPPED \
            and not (getattr(record, "target_guid", "") or ""):
        # Preview refusal with no spec to reconstruct through (owning list
        # undiscoverable/unmirrorable, or diverged with no target): re-emit
        # it verbatim instead of retrying discovery/mirror/create.
        return _thesaurus_drop(
            src_item,
            getattr(record, "reason", "")
            or "planned REPORT_DROPPED: Preview refusal preserved on Move",
            owner_guid=owner_guid, owner_label=owner_label, dropped=dropped,
            context=context,
        ), None
    src_list = discover_owning_possibility_list(src_item)
    if src_list is None:
        return _thesaurus_drop(
            src_item,
            "owning CmPossibilityList not found on source item "
            "(030 dynamic-owner)",
            owner_guid=owner_guid, owner_label=owner_label, dropped=dropped,
            context=context,
        ), None
    mirror_errors: list = []
    tgt_list = mirror_possibility_list_to_target(
        src_list, target, errors=mirror_errors)
    if tgt_list is None:
        return _thesaurus_drop(
            src_item, _mirror_failure_reason(mirror_errors),
            owner_guid=owner_guid, owner_label=owner_label, dropped=dropped,
            context=context,
        ), None
    spec = build_thesaurus_spec(tgt_list)
    return decide_or_planned(
        src_item, target, spec, cache, source=source,
        owner_guid=owner_guid, owner_label=owner_label, dropped=dropped,
        context=context,
    ), spec
