"""Part A -- reversal closure walk (feature 025-full-reversals).

For every sense the transfer copies, discover the source reversal-index
entries that link back to it (`IReversalIndexEntry.SensesRS` /
`IReversalIndex.EntriesForSense`), reproduce those entries on the target's
matching per-writing-system index (creating the index via
`ReversalIndexOperations.Create` when absent), carry the entry's reversal
form and recurse its owned sub-entries (`SubentriesOS`), and resolve each
entry's reversal category (`PartOfSpeechRA`) against that index's OWN
`PartsOfSpeechOA` possibility list -- never `LangProject.PartsOfSpeechOA`
-- via feature 024's generic referenced-possibility resolver.

This module is closure-scoped: only reversal indexes with >=1 entry linking
a copied sense enter the plan (research.md R0.1/R3). See
specs/025-full-reversals/data-model.md and
specs/025-full-reversals/contracts/reversal-walk.md /
reversal-category-resolution.md for the full contract.

Reuses (feature 024, unchanged):
- `references.decide_reference` / `references.apply_reference` +
  `ReferenceFieldSpec` -- drives `PartOfSpeechRA` resolution against the
  per-index `PartsOfSpeechOA` list.
- `owned.walk_owned_children` -- the recursive owned-child walk pattern,
  reused for `SubentriesOS` recursion.
- `report.DroppedItemRecord` / `FidelityStatus` -- the unified never-silent
  report channel (new owner_kind values: "ReversalIndexEntry",
  "ReversalIndex"; see `report.py`).
- `protection._is_protected` -- custom-vs-shared classification for
  reversal-category divergence handling.
- `ws_mapping` -- source->target analysis-WS mapping; gates every reversal
  index (R4) before any of its entries are considered in-scope.

This is decision/scaffolding-only (Phase 1 + 2 of tasks.md): `plan_reversals`
/ `apply_reversals` bodies land with User Story 1 (T014/T016).
"""
from __future__ import annotations

import logging

_log = logging.getLogger("gramtrans.Lib.reversals")

if __package__:
    from . import owned
    from . import protection
    from . import report
    from . import references
    from .sync_props import active_ws_ids as _active_ws_ids
    from .sync_props import inactive_not_carried as _inactive_not_carried
    from . import residue
    from . import texts as _texts
    from . import verified_write as _verified_write
    from . import ws_mapping
    from .models import (
        DroppedItemRecord,
        GrammarCategory,
        ReferenceAction,
        ReferenceCardinality,
        ReferenceDecision,
        ReferenceFieldSpec,
        ReversalDecision,
        ReversalFieldSpec,
        Skip,
        SkipReason,
    )
else:
    import owned
    import protection
    import report
    import references
    from sync_props import active_ws_ids as _active_ws_ids  # type: ignore
    from sync_props import inactive_not_carried as _inactive_not_carried  # type: ignore
    import residue
    import texts as _texts  # type: ignore
    import verified_write as _verified_write  # type: ignore
    import ws_mapping
    from models import (  # type: ignore
        DroppedItemRecord,
        GrammarCategory,
        ReferenceAction,
        ReferenceCardinality,
        ReferenceDecision,
        ReferenceFieldSpec,
        ReversalDecision,
        ReversalFieldSpec,
        Skip,
        SkipReason,
    )


# ============================================================================
# Reversal field map (T008; data-model.md "Reversal field map")
# ============================================================================
# The reference/owned fields on a reversal entry, routed through the 024
# resolver (`references.py`) or the owned-walk (`owned.py`). This is the
# completeness contract the fidelity census (T033/tasks.md) verifies against
# live MCP-confirmed LCM members -- every populated field on
# IReversalIndexEntry MUST appear here or be explicitly out of scope.
#
# Each row is a `ReversalFieldSpec` (T005 shape confirmed + wired live this
# cycle -- see the "T005 SHAPE CHECK" note in `plan_reversals`'s docstring
# below for the kept/changed rationale). `PartOfSpeechRA` carries a nested
# `reference_spec` (routed through `references.decide_reference`/
# `apply_reference`); the other three rows carry `reference_spec=None` and
# are handled by dedicated logic in `plan_reversals`/`apply_reversals`
# instead of the generic resolver: `SensesRS` (re-wire to the copied-sense
# set, not a possibility-list reference), `ReversalForm` (IMultiUnicode
# value copy, non-destructive), and `SubentriesOS` (owned recurse mirroring
# `owned.walk_owned_children`'s pattern).

REVERSAL_FIELD_MAP = {
    "PartOfSpeechRA": ReversalFieldSpec(
        field_name="PartOfSpeechRA",
        kind="reference_atomic",
        reference_spec=ReferenceFieldSpec(
            owner_class="ReversalIndexEntry",
            field_name="PartOfSpeechRA",
            cardinality=ReferenceCardinality.ATOMIC,
            target_list_path=lambda tgt_index: tgt_index.PartsOfSpeechOA,
            hierarchical=True,
        ),
    ),
    "SensesRS": ReversalFieldSpec(
        field_name="SensesRS",
        kind="ref_seq_rewire",
    ),
    "ReversalForm": ReversalFieldSpec(
        field_name="ReversalForm",
        kind="multi_unicode_value_copy",
    ),
    "SubentriesOS": ReversalFieldSpec(
        field_name="SubentriesOS",
        kind="owned_recurse",
    ),
}


# ============================================================================
# T014 -- plan_reversals (User Story 1, decision-only, Principle III)
# ============================================================================
#
# Contract: specs/025-full-reversals/contracts/reversal-walk.md. Reuses the
# 024 resolver (references.py), the `ws_mapping` convention (`ctx._ws_map`,
# the same `{source_ws_id: target_ws_id}` dict every other closure-walk site
# in this codebase reads via `getattr(ctx, "_ws_map", None)`), and the
# `DroppedItemRecord`/never-silent channel.

def _target_ws_ids(target) -> frozenset:
    """The set of writing-system Ids actually registered in `target`
    (`target.WritingSystems.GetAll()`) -- the R4 WS-gate membership test.
    Never raises; returns an empty frozenset on any duck-typing gap."""
    try:
        return frozenset(
            ws.Id for ws in (target.WritingSystems.GetAll() or []) if getattr(ws, "Id", None)
        )
    except (AttributeError, TypeError):
        return frozenset()


def _find_target_index(target, target_ws_id: str):
    """The target `IReversalIndex` already registered for `target_ws_id`, or
    `None` when absent (R4: "if the target has a reversal index for the
    mapped WS, reuse it; else create"). Never raises."""
    try:
        candidates = target.ReversalIndexes.GetAll() or []
    except (AttributeError, TypeError):
        return None
    for idx in candidates:
        if getattr(idx, "WritingSystem", None) == target_ws_id:
            return idx
    return None


def _entry_has_scope(src_entry, copied_senses) -> bool:
    """True iff `src_entry`'s own `SensesRS` intersects `copied_senses`, OR
    any descendant (recursively, via `SubentriesOS`) does. Used to decide
    whether a TOP-LEVEL entry (and its full subtree) enters the plan at
    all -- a nested sub-entry's own qualifying link is what pulls its
    top-level ancestor chain in even when the ancestor itself links nothing
    (mirrors the `_iter_relations_touching_copy_set` "found at ANY depth"
    posture, rather than gating purely on the top-level entry's own
    content)."""
    for sense in getattr(src_entry, "SensesRS", None) or []:
        if references._guid_str(sense) in copied_senses:
            return True
    for sub in getattr(src_entry, "SubentriesOS", None) or []:
        if _entry_has_scope(sub, copied_senses):
            return True
    return False


def _gather_in_scope_entries(src_index, copied_senses) -> list:
    """Every TOP-LEVEL entry (`src_index.EntriesOC`) that is in scope per
    `_entry_has_scope` -- the R3/R0.1 closure-scope gate. An index with none
    of these is excluded from the plan entirely (never even reaches the WS
    gate) -- research.md R0.1/R3."""
    try:
        top_level = list(getattr(src_index, "EntriesOC", None) or [])
    except TypeError:
        return []
    return [e for e in top_level if _entry_has_scope(e, copied_senses)]


def _resolve_sense_links(src_entry, copied_senses, entry_guid: str, dropped, ctx=None) -> tuple:
    """Split `src_entry.SensesRS` into (linked_guids, dropped_records) per
    the FR-008 partial-member policy (024 / R3): copied members are linked,
    every non-copied member produces exactly one `DroppedItemRecord`
    (owner_kind 'ReversalIndexEntry', reason 'member not in copy set'),
    routed through `_report_reversal_drop` (issue #531) and mirrored on the
    returned tuple (`ReversalDecision.dropped_sense_members`)."""
    linked: list = []
    records: list = []
    for sense in getattr(src_entry, "SensesRS", None) or []:
        s_guid = references._guid_str(sense)
        if s_guid and s_guid in copied_senses:
            linked.append(s_guid)
            continue
        record = DroppedItemRecord(
            owner_kind="ReversalIndexEntry",
            owner_guid=entry_guid,
            owner_label=references._item_label(src_entry),
            field_name="SensesRS",
            item_name=references._item_label(sense),
            item_guid=s_guid,
            reason="member not in copy set",
        )
        records.append(record)
        _report_reversal_drop(dropped, ctx, record)
    return tuple(linked), tuple(records)


def _reversal_form_alts(src_entry, src_project, ctx) -> dict:
    """Mapped target-WS-id -> source `ReversalForm` text, NON-EMPTY VALUES
    ONLY (R6 / 024 FR-007 non-destructive copy): an empty/absent source alt
    is simply never a key here, so a later write pass over this dict can
    never blank an existing populated target alt for that WS -- there is
    nothing to write for it.

    Uses the SAME per-project handle->Id resolver (`references.
    _project_handle_to_id`) the 024 resolver's WS-keying hardening relies
    on, so a real multi-WS `ICmMultiString` snapshot keys correctly by
    portable Id rather than per-project handle."""
    ws_map = getattr(ctx, "_ws_map", None) or {}
    handle_to_id = references._project_handle_to_id(src_project, include_stored_inactive=True)
    src_snapshot = references._multistring_dict(
        getattr(src_entry, "ReversalForm", None), handle_to_id or None)
    src_active_ids = _active_ws_ids(src_project)
    alts: dict = {}
    for src_id, text in src_snapshot.items():
        if not text:
            continue
        if _inactive_not_carried(src_id, src_active_ids, ws_map):
            continue  # per-WS loss record covers it (#305)
        target_ws_id = ws_map.get(src_id, src_id)
        alts[target_ws_id] = text
    return alts


def _entry_label_from_form_alts(form_alts: dict) -> str:
    """Best-effort human label for a `ReversalIndexEntry`-owned
    `DroppedItemRecord` -- the entry's OWN `ReversalForm` text (the field
    024's `categories._owner_label_for` convention would read for this
    owner class, but `ReversalIndexEntry` has no registered row there --
    024 only knows LexEntry/LexSense/MoForm's label fields). Reads from
    the ALREADY-COMPUTED `reversal_form_alts` dict (`_reversal_form_alts`
    at plan time / `ReversalDecision.reversal_form_alts` at apply time)
    rather than re-deriving it from the live entry object, since neither
    call site otherwise has a cheap `.Name`-shaped accessor to read (a
    `references._item_label(src_entry)` call, mirroring `_resolve_sense_
    links`'s existing pattern, would always return "" here -- an
    `IReversalIndexEntry` has no `.Name` field at all). Returns "" when
    `form_alts` is empty (never raises)."""
    return next(iter(form_alts.values()), "") if form_alts else ""


def _decide_reversal_category(src_entry, entry_guid: str, target_index_ref, form_alts: dict,
                               resolver_cache, dropped, ctx=None):
    """T025 (US2) -- resolve `src_entry.PartOfSpeechRA` against the TARGET
    REVERSAL INDEX's OWN `PartsOfSpeechOA` (never `LangProject.
    PartsOfSpeechOA`) via the full 024 three-way resolver (`references.
    decide_reference`), replacing the US1 LINK-if-present stub
    (`_resolve_reversal_category_link_if_present`, US1 T015).

    Returns `None` (no-op, FR-007) when the source `PartOfSpeechRA` is
    unset -- callers must not call `apply_reference` in that case.

    Guard (contracts/reversal-category-resolution.md's "index absent"
    row): `target_index_ref is None` (a to-create index -- calling
    `spec.target_list_path(None)` would raise `AttributeError` reading
    `None.PartsOfSpeechOA`) OR the index's own `PartsOfSpeechOA` is `None`
    (list absent on an otherwise-existing index) BOTH collapse to the SAME
    `REPORT_DROPPED` outcome, built directly here (bypassing `references.
    decide_reference` entirely for this one case) so the reason text is
    exactly `"target reversal category list absent"` -- 024's OWN
    `decide_reference` would instead say the more generic `"target list
    absent"` for the present-but-empty-list case, and would crash outright
    for a `None` index; neither matches this feature's contract verbatim.

    Every other case (index present, list present) is delegated wholesale
    to `references.decide_reference` -- LINK / CREATE (+ancestor chain) /
    UPDATE / REPORT_DROPPED (shared-default divergence) all come from the
    SAME 024 resolver + shared `resolver_cache`, with NO reversal-specific
    reimplementation of `protection._is_protected` classification or
    ancestor-chain walking.

    *** DEVIATION (discovered this cycle, documented for QC) ***
    `decide_reference` is called with `source=None` -- deliberately NOT
    threading the source project handle through, even though this codebase's
    OTHER `decide_reference` call sites (`categories._decide_reference_fields`)
    always do. Rationale: `decide_reference`'s own `target` argument here is
    the reversal INDEX (per the contract's explicit "target_list_path
    receives the index, not the project" requirement) -- an index has no
    `.WritingSystems` accessor, so `references._project_handle_to_id(target)`
    always resolves empty and `_fields_identical` falls back to the
    NO-RESOLVER positional fingerprint for the target side. If a REAL
    `source` project were threaded through, the SOURCE side would instead use
    the genuinely Id-keyed fingerprint format -- which is a structurally
    DIFFERENT tuple shape (`((ws_id, text),)` pairs) than the target side's
    positional format (`(text,)`), so the two can NEVER compare equal even
    for byte-identical content. Confirmed empirically (T021): threading
    `source=src_project` made every identical-content case report `UPDATE`
    (spuriously "diverged") instead of `LINK`. Passing `source=None` keeps
    BOTH sides on the SAME (less sophisticated, but symmetric and correct)
    positional fallback -- the only combination that works given `target`
    must be an index, not a project, for this one field.

    Every `DroppedItemRecord` this produces -- the guard's own, or one
    from `decide_reference` -- is already stamped with the REAL owner
    identity (issue #285). The US1 stub never dropped anything; reporting
    is new in US2.
    """
    src_pos = getattr(src_entry, "PartOfSpeechRA", None)
    if src_pos is None:
        return None

    owner_label = _entry_label_from_form_alts(form_alts)
    target_list = (
        getattr(target_index_ref, "PartsOfSpeechOA", None)
        if target_index_ref is not None else None
    )
    # Issue #287: Move's re-plan applies Preview's planned record when the
    # run context carries one -- refusal verbatim (even if a category list
    # has since appeared), LINK/UPDATE rebound by GUID, absent target =
    # stale-plan REPORT_DROPPED, never re-decided into CREATE. No record
    # (Preview itself / entry Preview never saw) decides fresh below.
    planned = references.planned_record_for(
        ctx, entry_guid, "PartOfSpeechRA", src_pos)
    if planned is not None:
        spec = REVERSAL_FIELD_MAP["PartOfSpeechRA"].reference_spec
        if target_list is not None:
            decision = references.decide_or_planned(
                src_pos, target_index_ref, spec, resolver_cache, source=None,
                owner_guid=entry_guid, owner_label=owner_label,
                dropped=dropped, context=ctx)
            if (
                decision is not None
                and decision.action == ReferenceAction.REPORT_DROPPED
                and decision.dropped is not None
                and dropped is None
            ):
                _report_reversal_drop(None, ctx, decision.dropped)
            return decision
        # Planned decision exists but the target index/list is absent at
        # Move: a planned refusal stands verbatim; anything else is a
        # stale plan (Preview saw a list Move no longer has).
        if planned.action == ReferenceAction.REPORT_DROPPED:
            reason = (getattr(planned, "reason", "")
                      or "target reversal category list absent")
        else:
            reason = (
                f"planned {planned.action.value} target absent at Move "
                "time; not re-decided (stale plan -- re-run Preview)")
        record = DroppedItemRecord(
            owner_kind="ReversalIndexEntry",
            owner_guid=entry_guid,
            owner_label=owner_label,
            field_name="PartOfSpeechRA",
            item_name=references._item_label(src_pos),
            item_guid=references._guid_str(src_pos),
            reason=reason,
        )
        _report_reversal_drop(dropped, ctx, record)
        return ReferenceDecision(
            action=ReferenceAction.REPORT_DROPPED, source_item=src_pos,
            dropped=record,
        )
    if target_list is None:
        record = DroppedItemRecord(
            owner_kind="ReversalIndexEntry",
            owner_guid=entry_guid,
            owner_label=owner_label,
            field_name="PartOfSpeechRA",
            item_name=references._item_label(src_pos),
            item_guid=references._guid_str(src_pos),
            reason="target reversal category list absent",
        )
        _report_reversal_drop(dropped, ctx, record)
        return ReferenceDecision(
            action=ReferenceAction.REPORT_DROPPED, source_item=src_pos, dropped=record,
        )

    spec = REVERSAL_FIELD_MAP["PartOfSpeechRA"].reference_spec
    decision = references.decide_reference(
        src_pos, target_index_ref, spec, resolver_cache, source=None,
        owner_guid=entry_guid, owner_label=owner_label, dropped=dropped)
    # Issue #539: decide_reference only appends to the per-call dropped list;
    # exec_skips / ctx._dropped hosts pass dropped=None (same hole as #533).
    if (
        decision is not None
        and decision.action == ReferenceAction.REPORT_DROPPED
        and decision.dropped is not None
        and dropped is None
    ):
        _report_reversal_drop(None, ctx, decision.dropped)
    return decision


def _gate_form_alts(form_alts: dict, target_ws_ids, entry_guid: str, dropped, ctx=None) -> dict:
    """Issue #46: apply the SAME target-WS membership test the index's own
    writing system gets (`plan_reversals`) to every `ReversalForm` alt.

    `_reversal_form_alts` maps each source alt through `ctx._ws_map`, but an
    UNMAPPED source id passes straight through as if it were a target id, so
    an alt in a writing system the target lacks used to reach the write path,
    where `WSHandle` returns `None` and `TsStringUtils.MakeString` raised a
    .NET `ArgumentNullException` that aborted the Move mid-write. Each alt
    discarded here is reported as a `DroppedItemRecord` at decision time,
    where the rest of the machinery reports its losses.

    An empty `target_ws_ids` means the target's writing systems could not be
    enumerated at all (a duck-typing gap, not an empty target); the alts pass
    through ungated and the write path's own guard reports any miss."""
    if not target_ws_ids:
        return form_alts
    kept: dict = {}
    for ws_id, text in form_alts.items():
        if ws_id in target_ws_ids:
            kept[ws_id] = text
            continue
        # An alt has no GUID of its own; its WS id stands in for the item
        # identity so two discarded alts on one entry stay two records
        # under the `(owner_guid, field_name, item_guid)` dedup key.
        _report_reversal_drop(dropped, ctx, DroppedItemRecord(
            owner_kind="ReversalIndexEntry",
            owner_guid=entry_guid,
            owner_label=text,
            field_name="ReversalForm",
            item_name=ws_id,
            item_guid=ws_id,
            reason=f"writing system '{ws_id}' absent in target",
        ))
    return kept


def _build_entry_decision(src_entry, target_ws_id: str, target_index_ref, src_project,
                           ctx, copied_senses, resolver_cache, dropped,
                           target_ws_ids=frozenset()) -> ReversalDecision:
    """Build one `ReversalDecision` for `src_entry` (top-level or a
    sub-entry -- the shape is identical at every depth), recursing
    `SubentriesOS` UNCONDITIONALLY (R6: owned hierarchical collection,
    mirrors 024's unconditional sub-sense recursion -- a sub-entry that
    itself links nothing still gets its own decision, just with empty
    `linked_sense_guids`)."""
    entry_guid = references._guid_str(src_entry)
    linked, dropped_members = _resolve_sense_links(
        src_entry, copied_senses, entry_guid, dropped, ctx)
    form_alts = _gate_form_alts(
        _reversal_form_alts(src_entry, src_project, ctx), target_ws_ids,
        entry_guid, dropped, ctx=ctx)
    # US2 (T025): `_decide_reversal_category` deliberately does NOT thread a
    # `source` project handle into `decide_reference` -- see its own
    # docstring's "DEVIATION" note for why (an index-shaped `target` has no
    # `.WritingSystems` to build a comparable resolver from, so threading a
    # real source resolver alongside it breaks identical-content detection
    # entirely rather than improving it).
    pos_decision = _decide_reversal_category(
        src_entry, entry_guid, target_index_ref, form_alts, resolver_cache, dropped, ctx,
    )
    sub_decisions = tuple(
        _build_entry_decision(
            sub, target_ws_id, target_index_ref, src_project, ctx, copied_senses,
            resolver_cache, dropped, target_ws_ids)
        for sub in (getattr(src_entry, "SubentriesOS", None) or [])
    )
    return ReversalDecision(
        source_entry_guid=entry_guid,
        target_index_ref=target_index_ref,
        target_ws_id=target_ws_id,
        pos_decision=pos_decision,
        linked_sense_guids=linked,
        dropped_sense_members=dropped_members,
        reversal_form_alts=form_alts,
        sub_entry_decisions=sub_decisions,
        # Issue #287: flat record of the PartOfSpeechRA decision, indexed
        # by transfer.execute so Move's re-plan applies Preview's decision
        # instead of re-deciding it.
        reference_decisions=(
            (references.reference_decision_record(
                "ReversalIndexEntry", entry_guid,
                REVERSAL_FIELD_MAP["PartOfSpeechRA"].reference_spec,
                pos_decision),)
            if pos_decision is not None else ()),
    )


def plan_reversals(copied_senses, src_project, target, ctx, resolver_cache, dropped) -> list:
    """T014 (US1) -- decision-only reversal closure walk (contracts/
    reversal-walk.md `plan_reversals`). Never writes; never throws on a
    missing/duck-typing-gapped source or target handle (fails soft to an
    empty plan for the affected index, reporting via `dropped` where the
    contract specifies a report).

    `copied_senses`: any container supporting ``in`` (a `set`/`frozenset` of
    GUID strings, OR the run's own `ctx._copy_set` dict -- entry/sub-sense/
    allomorph GUIDs mixed into that dict are harmless: a
    `ReversalIndexEntry.SensesRS` member's GUID never collides with a
    non-sense GUID, so membership testing here only ever matches real
    copied senses). `Lib/categories.py.plan_reversal_decisions`/
    `reproduce_reversal_entries` (T018) pass `ctx._copy_set` directly.

    `resolver_cache` (US2, T025): threaded straight through to `references.
    decide_reference` for every entry's `PartOfSpeechRA` (via
    `_decide_reversal_category`) -- the SAME dict instance for every entry
    in this run, so a reversal category shared by K entries is resolved
    against the target list only until the first CREATE/LINK settles it;
    `apply_reversals`' own use of this same cache (T026) is what makes a
    shared to-create category actually get CREATEd at most once.

    *** T005 SHAPE CHECK (spurt 2) *** -- `ReversalFieldSpec`/
    `ReversalDecision` (models.py) were unconfirmed scaffolding from spurt 1.
    This function is their first real consumer:
    - `ReversalFieldSpec` KEPT as designed, but `REVERSAL_FIELD_MAP`
      (reversals.py, T008) is REVISED to actually wrap every row in a
      `ReversalFieldSpec` (it previously stored a bare `ReferenceFieldSpec`
      for `PartOfSpeechRA` and plain descriptor dicts for the other three
      rows -- the dataclass existed but nothing built with it). Now every
      row is a real `ReversalFieldSpec`, dispatched by `.kind` in the
      docstring above each row; the class is genuinely load-bearing for the
      future fidelity census (T033) rather than vestigial.
    - `ReversalDecision` KEPT with one ADDITION: `target_ws_id: str = ""`.
      `target_index_ref` alone cannot identify which target WS a TO-CREATE
      index (`target_index_ref is None`) is for -- both Preview's per-index
      grouping (T019) and `apply_reversals`'s
      `ReversalIndexOperations.Create(name, target_ws)` call (T016) need
      the WS id even when no target object exists yet. See models.py's
      updated `ReversalDecision` docstring for the full rationale.

    Discovery choice (documented, not from the contract verbatim): rather
    than depending on the live `IReversalIndex.EntriesForSense(list)`
    method's exact signature (untestable offline, per this feature's own
    research.md R1 note that flexicon-direct code has no offline unit-test
    surface), this walk scans `EntriesOC`/`SubentriesOS` directly and tests
    `SensesRS` membership against `copied_senses` -- the contract's own
    documented alternative ("or scan `entry.SensesRS ∩ copied_senses`").
    """
    decisions: list = []
    ws_map = getattr(ctx, "_ws_map", None) or {}
    try:
        src_indexes = list(src_project.ReversalIndexes.GetAll() or [])
    except (AttributeError, TypeError):
        return decisions

    target_ws_ids = _target_ws_ids(target)

    for src_index in src_indexes:
        src_ws_id = getattr(src_index, "WritingSystem", "") or ""
        in_scope_entries = _gather_in_scope_entries(src_index, copied_senses)
        if not in_scope_entries:
            # R0.1/R3: no entry in this index links a copied sense at any
            # depth -- the whole index is excluded, silently (this is scope,
            # not a mapping failure, so no DroppedItemRecord here).
            continue

        target_ws_id = ws_map.get(src_ws_id, src_ws_id) if src_ws_id else ""
        if not target_ws_id or target_ws_id not in target_ws_ids:
            _report_reversal_drop(dropped, ctx, DroppedItemRecord(
                owner_kind="ReversalIndex",
                owner_guid=references._guid_str(src_index),
                owner_label=references._item_label(src_index) or src_ws_id,
                field_name="WritingSystem",
                item_name=src_ws_id,
                item_guid=references._guid_str(src_index),
                reason=(f"writing system '{target_ws_id}' absent in target"
                        if target_ws_id else "writing system not mapped"),
                # Issue #78: the WHOLE index is skipped, not one alt.
                severity="warning",
            ))
            continue  # R4 -- never guess; whole index skipped.

        target_index_ref = _find_target_index(target, target_ws_id)
        for src_entry in in_scope_entries:
            decisions.append(_build_entry_decision(
                src_entry, target_ws_id, target_index_ref, src_project, ctx,
                copied_senses, resolver_cache, dropped, target_ws_ids,
            ))

    return decisions


# ============================================================================
# T016 -- apply_reversals (User Story 1, Move-mode executor)
# ============================================================================
#
# Contract: contracts/reversal-walk.md `apply_reversals`. Signature
# EXTENSION vs. the contract's literal `(decisions, target, ctx,
# resolver_cache, dropped)`: a `tag: ImportResidueTag` positional parameter
# is inserted after `ctx` -- the contract prose itself requires
# `apply_residue` on every created entry/index (R7), and every OTHER
# Move-mode reproduce function in this codebase that calls `apply_residue`
# takes `tag` as an explicit parameter (e.g.
# `categories.reproduce_lexical_relation(src_relation, ctx, tag,
# resolver_cache, dropped)`) rather than threading it invisibly through
# `ctx` -- this mirrors that established convention rather than inventing a
# new one.

_INDEX_CREATED_KEY = "__reversals_index_created__"


def _report_reversal_form_write_failure(
    dropped, ctx, entry_guid: str, ws_id: str, text: str, reason: str,
) -> None:
    """Issue #436 / #138: ReversalForm write failure — drop list, else run Skip."""
    record = DroppedItemRecord(
        owner_kind="ReversalIndexEntry",
        owner_guid=entry_guid,
        owner_label=text,
        field_name="ReversalForm",
        item_name=ws_id,
        item_guid=ws_id,
        reason=reason,
    )
    wired_dropped = getattr(ctx, "_dropped", None) if ctx is not None else None
    if wired_dropped is not None:
        wired_dropped.append(record)
        return
    exec_skips = getattr(ctx, "_exec_skips", None) if ctx is not None else None
    if exec_skips is not None:
        guid_for_skip = (entry_guid or ws_id or "?").lower()
        exec_skips.append(Skip(
            category=GrammarCategory.ENTRY,
            source_guid=guid_for_skip,
            reason=SkipReason.DEPENDENCY_UNRESOLVED,
            detail=f"ReversalForm {ws_id}: {reason}",
        ))
        return
    if dropped is not None:
        dropped.append(record)


def _set_reversal_form_alt(entry, target, ws_id: str, text: str,
                           dropped=None, entry_guid: str = "",
                           ctx=None) -> None:
    """Best-effort per-WS `ReversalForm` write. Never raises.

    Issue #46: a live write whose `WSHandle` lookup misses (returns `None`)
    or that raises anything -- including the .NET `ArgumentNullException`
    `TsStringUtils.MakeString(text, None)` throws, which is NOT a Python
    `TypeError` -- is reported to `dropped` (when given) instead of
    escaping or vanishing.

    Branches on WHAT `ReversalForm` IS, not on what this process happens to
    have loaded. The previous version reached for the live path whenever
    `TsStringUtils` was importable, which is a fact about the PROCESS: any
    run that has imported flexicon (pythonnet + the SIL assemblies) makes
    that import succeed regardless of the object in hand. Two ways that bit:

      * a duck-typed multistring exposing the LCM-style `set_String` -- the
        dominant fake shape in this suite -- was handed a REAL .NET
        `ITsString` built by `TsStringUtils.MakeString`, which succeeds for
        a plain `str` and so poisons a pure-Python object; and
      * host-free, `TsStringUtils` import failure (issue #372) now reports a
        `ReversalForm` drop instead of returning silently.

    Three shapes, in order: this module's own Id-keyed fake
    (`set_string(ws_id, text)`, lowercase); any other duck-typed
    multistring (`set_String(ws_id, text)` with PLAIN text -- the shape
    `residue.apply_carrier_b` already writes); and a genuine .NET
    `ICmMultiUnicode` (`set_String(wsHandle, ITsString)`).
    """
    ms = getattr(entry, "ReversalForm", None)
    if ms is None:
        return

    # R6 verified write (#873): every shape below writes through
    # verified_write and reads the alt back -- a setter that returns
    # normally but stores nothing is WRITE_FAILED, never silent; a
    # setter that raised but landed is success (logged by the helper).
    got_box: list = []

    def _read_alt() -> bool:
        got = None
        if not _texts._is_dotnet_object(ms):
            getter = getattr(ms, "get_string", None)
            lcm_get = getattr(ms, "get_String", None)
            data = getattr(ms, "_data", None)
            calls = getattr(ms, "calls", None)
            if callable(getter):
                try:
                    got = getter(ws_id)
                except Exception:  # noqa: BLE001 -- verifies nothing
                    got = None
            elif callable(lcm_get):
                try:
                    val = lcm_get(ws_id)
                except Exception:  # noqa: BLE001 -- verifies nothing
                    val = None
                if val is not None:
                    text_attr = getattr(val, "Text", None)
                    got = text_attr if text_attr is not None else val
            elif isinstance(data, dict):
                got = data.get(ws_id)
            elif isinstance(calls, list):
                for ws_key, val in reversed(calls):
                    if ws_key == ws_id:
                        text_attr = getattr(val, "Text", None)
                        got = text_attr if text_attr is not None else val
                        break
        else:
            try:
                ws_handle = target.WSHandle(ws_id)
                ts = (ms.get_String(ws_handle)
                      if ws_handle is not None else None)
            except Exception:  # noqa: BLE001 -- verifies nothing
                ts = None
            if ts is not None:
                try:
                    if __package__:
                        from . import categories as _categories
                    else:  # pragma: no cover
                        import categories as _categories  # type: ignore
                    got = _categories._tss_read_text(ts)
                except Exception:  # noqa: BLE001 -- verifies nothing
                    got = None
        got_box[:] = [got]
        return got == text

    def _confirm(write, catch, *, log_write_error: bool) -> None:
        ok, detail = _verified_write.verified_write(
            write, _read_alt, label="ReversalForm", catch=catch, log=_log)
        if ok:
            return
        got = got_box[0] if got_box else None
        if "returned normally" in detail:
            detail = (
                "ReversalForm alt absent on read-back after write"
                if got is None
                else f"read-back differs (got {got!r}, wanted {text!r})")
        else:
            write_error = f"ReversalForm write failed: {detail}"
            if log_write_error:
                _log.warning(
                    "_set_reversal_form_alt: %s (entry %s)",
                    write_error, entry_guid)
            detail = (
                f"{write_error}; read-back shows {got!r}, wanted {text!r}"
                if got is not None
                else f"{write_error}; alt absent on read-back")
        reason = (detail if detail.startswith("WRITE_FAILED:")
                  else f"WRITE_FAILED: {detail}")
        _report_reversal_form_write_failure(
            dropped, ctx, entry_guid, ws_id, text, reason)

    if not _texts._is_dotnet_object(ms):
        fake_setter = getattr(ms, "set_string", None)
        if callable(fake_setter):
            _confirm(lambda: fake_setter(ws_id, text),
                     (AttributeError, TypeError), log_write_error=True)
            return
        lcm_shaped = getattr(ms, "set_String", None)
        if callable(lcm_shaped):
            _confirm(lambda: lcm_shaped(ws_id, text),
                     (AttributeError, TypeError), log_write_error=True)
        return

    try:
        from SIL.LCModel.Core.Text import TsStringUtils  # lazy -- host-only
    except ImportError as exc:
        reason = f"ReversalForm write failed: ImportError: {exc}"
        _log.warning("_set_reversal_form_alt: %s (entry %s)", reason, entry_guid)
        _report_reversal_form_write_failure(
            dropped, ctx, entry_guid, ws_id, text, reason)
        return
    try:
        ws_handle = target.WSHandle(ws_id)
    except Exception as exc:  # noqa: BLE001 -- .NET exceptions are not TypeError
        reason = f"ReversalForm write failed: {type(exc).__name__}: {exc}"
        _log.warning("_set_reversal_form_alt: %s (entry %s)", reason, entry_guid)
        _report_reversal_form_write_failure(
            dropped, ctx, entry_guid, ws_id, text, reason)
        return
    if ws_handle is None:
        reason = f"writing system '{ws_id}' absent in target"
        _log.warning("_set_reversal_form_alt: %s (entry %s)", reason, entry_guid)
        _report_reversal_form_write_failure(
            dropped, ctx, entry_guid, ws_id, text, reason)
        return
    _confirm(
        lambda: ms.set_String(
            ws_handle, TsStringUtils.MakeString(text, ws_handle)),
        (Exception,), log_write_error=False)


def _primary_form(decision: "ReversalDecision"):
    """Best (ws_id, text) pair for the single-WS `form` parameter
    `ReversalIndexEntryOperations.Create`/the raw factory path needs up
    front. Prefers the entry's own `target_ws_id` alt when populated, else
    the first populated alt (sorted by WS id for determinism). Returns
    `(None, None)` when `reversal_form_alts` is empty entirely (nothing to
    create from -- reported by the caller, never silently skipped)."""
    alts = decision.reversal_form_alts
    if not alts:
        return None, None
    if decision.target_ws_id in alts:
        return decision.target_ws_id, alts[decision.target_ws_id]
    ws_id = sorted(alts)[0]
    return ws_id, alts[ws_id]


def _ensure_target_index(decision: "ReversalDecision", target, tag, resolver_cache, dropped,
                          ctx=None):
    """Resolve (or create) the target `IReversalIndex` for `decision`.
    Per-run cache (`resolver_cache[_INDEX_CREATED_KEY]`, keyed by
    `target_ws_id`) so multiple top-level decisions targeting the SAME
    to-create WS only call `ReversalIndexOperations.Create` once --
    `ReversalIndexOperations.Create` raises if an index for that WS already
    exists (flexicon `FP_ParameterError`), so a second call for the same
    run would otherwise fail. Returns `None` (never raises) on a genuine
    create failure, having already appended a `DroppedItemRecord`."""
    if decision.target_index_ref is not None:
        return decision.target_index_ref

    cache = resolver_cache.setdefault(_INDEX_CREATED_KEY, {})
    existing = cache.get(decision.target_ws_id)
    if existing is not None:
        return existing

    try:
        new_index = target.ReversalIndexes.Create(decision.target_ws_id, decision.target_ws_id)
    except Exception as exc:
        _log.warning(
            "reversals._ensure_target_index: Create failed for ws=%s: %s",
            decision.target_ws_id, exc, exc_info=True,
        )
        _report_reversal_drop(dropped, ctx, DroppedItemRecord(
            owner_kind="ReversalIndex",
            owner_guid="",
            owner_label=decision.target_ws_id,
            field_name="WritingSystem",
            item_name=decision.target_ws_id,
            item_guid="",
            reason=f"create failed: {exc}",
            severity="warning",  # issue #78: the whole index is lost
        ))
        return None

    cache[decision.target_ws_id] = new_index
    try:
        ws = getattr(getattr(target, "Cache", None), "DefaultAnalWs", None)
        residue.apply_residue(new_index, ws, tag, class_name="ReversalIndex")
    except (AttributeError, TypeError):
        pass
    return new_index


def _find_existing_entry_by_form(entries, target, ws_id, text):
    """Identity match for a `ReversalIndexEntry`: its `ReversalForm` alt in
    `ws_id` equals `text` (case-sensitive, exact) -- mirrors FLEx's own
    per-index form uniqueness. `entries` is any iterable of live/duck-typed
    `IReversalIndexEntry`-shaped objects (`target_index.EntriesOC` or a
    parent entry's `SubentriesOS`).

    Reads `ReversalForm` via the SAME idiom `_reversal_form_alts` already
    uses for source entries (`references._multistring_dict` + `references.
    _project_handle_to_id`), never a new string-access path. Returns `None`
    (never raises) when `text` is falsy or no entry matches."""
    if not text:
        return None
    handle_to_id = references._project_handle_to_id(target)
    for entry in entries:
        alts = references._multistring_dict(
            getattr(entry, "ReversalForm", None), handle_to_id or None)
        if alts.get(ws_id) == text:
            return entry
    return None


def _report_reversal_drop(dropped, ctx, record: DroppedItemRecord) -> None:
    """Issue #525 / #523 / #138: prefer ctx collectors, else the per-call dropped list."""
    wired_dropped = getattr(ctx, "_dropped", None) if ctx is not None else None
    if wired_dropped is not None:
        references.append_dropped_once(wired_dropped, record)
        return
    exec_skips = getattr(ctx, "_exec_skips", None) if ctx is not None else None
    if exec_skips is not None:
        guid_for_skip = (record.owner_guid or record.item_guid or "?").lower()
        exec_skips.append(Skip(
            category=GrammarCategory.ENTRY,
            source_guid=guid_for_skip,
            reason=SkipReason.DEPENDENCY_UNRESOLVED,
            detail=(
                f"{record.owner_kind}.{record.field_name}: "
                f"{record.reason}"
            ),
        ))
        return
    if dropped is not None:
        dropped.append(record)


def _formless_drop_record(decision: "ReversalDecision", *, sub_entry: bool) -> DroppedItemRecord:
    reason = (
        "no reversal form alt to create sub-entry from"
        if sub_entry
        else "no reversal form alt to create entry from"
    )
    return DroppedItemRecord(
        owner_kind="ReversalIndexEntry",
        owner_guid=decision.source_entry_guid,
        owner_label="",
        field_name="ReversalForm",
        item_name="",
        item_guid=decision.source_entry_guid,
        reason=reason,
    )


def _report_formless_entry(decision: "ReversalDecision", dropped, ctx=None) -> None:
    """Report a top-level entry with no populated form alt (nothing to
    create it from). Shared by `_apply_one_entry`'s pre-index guard and
    `_create_top_level_entry`'s defensive one."""
    _report_reversal_drop(dropped, ctx, _formless_drop_record(decision, sub_entry=False))


def _create_top_level_entry(target, target_index, primary_ws_id, primary_text, first_sense,
                             decision, dropped, ctx=None):
    """Create -- or REUSE, if an entry with the same `ReversalForm` already
    exists on `target_index` (dedup: repeat-Move idempotency, mirroring
    texts.py finding #2's "form/structural fingerprint IS identity, no
    GUID-preserving Create overload exists" fix) -- `decision`'s target
    entry via `ReversalIndexEntryOperations.Create(index, form, sense)`, the
    confirmed-live wrapper (research.md R1). Does NOT preserve the source
    GUID on the CREATE path (the wrapper's `Create` has no guid parameter --
    contract's own "where the create path allows" hedge). Reports (never
    silently skips) when there is no populated form alt to create from at
    all.

    On REUSE, `first_sense` is NOT linked by the create call (there is no
    create call) -- the caller (`_apply_one_entry`) links it explicitly
    afterwards via `_link_remaining_senses`, so both the create and reuse
    paths leave `first_sense` linked before returning."""
    if not primary_text:
        _report_formless_entry(decision, dropped, ctx)
        return None
    existing = _find_existing_entry_by_form(
        getattr(target_index, "EntriesOC", None) or [], target, primary_ws_id, primary_text)
    if existing is not None:
        if first_sense is not None:
            _link_remaining_senses(
                existing, [first_sense], dropped=dropped, ctx=ctx,
                owner_guid=decision.source_entry_guid,
                owner_label=_entry_label_from_form_alts(decision.reversal_form_alts),
            )
        return existing
    try:
        return target.ReversalEntries.Create(target_index, primary_text, first_sense)
    except Exception as exc:
        _log.warning(
            "reversals._create_top_level_entry: Create failed for %s: %s",
            decision.source_entry_guid, exc, exc_info=True,
        )
        _report_reversal_drop(dropped, ctx, DroppedItemRecord(
            owner_kind="ReversalIndexEntry",
            owner_guid=decision.source_entry_guid,
            owner_label="",
            field_name="ReversalForm",
            item_name=primary_text,
            item_guid=decision.source_entry_guid,
            reason=f"create failed: {exc}",
        ))
        return None


def _create_sub_entry(target, parent_entry, primary_ws_id, primary_text, first_sense,
                       decision, dropped, ctx=None):
    """Create `decision`'s target SUB-entry. `ReversalIndexEntryOperations.
    Create` always attaches to `index.EntriesOC` (no parent-entry overload)
    -- sub-entries fall back to the raw `IReversalIndexEntryFactory`
    (`owned._get_owned_factory`, the SAME service-locator idiom every other
    raw-factory create in this codebase uses) plus a manual
    `parent.SubentriesOS.Add(...)`, matching research.md R1's "fall back to
    GetService only if needed" posture.

    `first_sense` (T037 Phase-2 cycle-12 Finding 1 / cycle-13 fix): unlike
    `_create_top_level_entry`'s `ReversalEntries.Create(index, form, sense)`
    wrapper, the raw factory's bare `.Create()` has no sense parameter at
    all -- it links NOTHING. `_apply_one_entry` unconditionally slices
    `remaining_senses = target_senses[1:] if first_sense is not None else
    target_senses`, i.e. it ALWAYS assumes the create call already linked
    `first_sense`, for both branches. That assumption was only ever true
    for the top-level branch; for a sub-entry with exactly one linked sense
    this silently dropped it (no exception, no `DroppedItemRecord` -- live
    proof: 9/10 sampled sub-entries had senses=0 where Preview predicted 1).
    Linking `first_sense` here -- via the SAME `_link_remaining_senses`
    mechanism every other sense-Add in this module uses (never inventing a
    second linking path) -- makes the top-level and sub-entry branches
    consume `first_sense` identically, so the single `remaining_senses`
    slice back in `_apply_one_entry` is correct for both.

    Dedup (repeat-Move idempotency, same shape as `_create_top_level_entry`
    -- texts.py finding #2's "form IS identity, no GUID-preserving Create
    overload exists" fix): before falling back to the raw factory, scans
    `parent_entry.SubentriesOS` for an entry whose `ReversalForm` alt in
    `primary_ws_id` already equals `primary_text`, and REUSEs it instead of
    creating a duplicate. `first_sense` is linked on BOTH the create and
    reuse paths (the create path already does so explicitly below; the
    reuse path does so here) so the caller's `remaining_senses` slice stays
    correct either way."""
    if not primary_text:
        _report_reversal_drop(
            dropped, ctx, _formless_drop_record(decision, sub_entry=True))
        return None
    existing = _find_existing_entry_by_form(
        getattr(parent_entry, "SubentriesOS", None) or [], target, primary_ws_id, primary_text)
    if existing is not None:
        if first_sense is not None:
            _link_remaining_senses(
                existing, [first_sense], dropped=dropped, ctx=ctx,
                owner_guid=decision.source_entry_guid,
                owner_label=_entry_label_from_form_alts(decision.reversal_form_alts),
            )
        return existing
    try:
        factory = owned._get_owned_factory(target, "IReversalIndexEntryFactory")
        # 033: a transferred sub-entry keeps its source GUID, so a later run
        # recognises it as the same object instead of minting a duplicate.
        # Any fallback to a new identity is logged by the helper.
        new_sub = owned._create_owned_via_factory(
            factory, decision.source_entry_guid, "ReversalIndexEntry")
        if new_sub is None:
            raise RuntimeError("IReversalIndexEntryFactory create returned None")
    except Exception as exc:
        _log.warning(
            "reversals._create_sub_entry: create failed for %s: %s",
            decision.source_entry_guid, exc, exc_info=True,
        )
        _report_reversal_drop(dropped, ctx, DroppedItemRecord(
            owner_kind="ReversalIndexEntry",
            owner_guid=decision.source_entry_guid,
            owner_label="",
            field_name="SubentriesOS",
            item_name=primary_text,
            item_guid=decision.source_entry_guid,
            reason=f"create failed: {exc}",
        ))
        return None
    # R6 verified write (#861): a silent SubentriesOS Add no-op must not
    # return an unattached sub-entry as created -- WRITE_FAILED drop and
    # None, exactly like a raised Add that did not land. Already-present
    # is success without re-Adding.
    subentries = getattr(parent_entry, "SubentriesOS", None)
    if subentries is None:
        _report_reversal_drop(dropped, ctx, DroppedItemRecord(
            owner_kind="ReversalIndexEntry",
            owner_guid=decision.source_entry_guid,
            owner_label="",
            field_name="SubentriesOS",
            item_name=primary_text,
            item_guid=decision.source_entry_guid,
            reason="SubentriesOS unavailable on parent entry",
        ))
        return None
    ok, detail = _verified_write.verified_add(
        subentries, new_sub,
        item_guid=references._guid_str(new_sub) or decision.source_entry_guid,
        label="SubentriesOS", catch=(Exception,),
        skip_if_present=True, log=_log)
    if not ok:
        if "returned normally" in detail:
            detail = "Add returned normally but member absent on read-back"
        _report_reversal_drop(dropped, ctx, DroppedItemRecord(
            owner_kind="ReversalIndexEntry",
            owner_guid=decision.source_entry_guid,
            owner_label="",
            field_name="SubentriesOS",
            item_name=primary_text,
            item_guid=decision.source_entry_guid,
            reason=f"WRITE_FAILED: {detail}",
        ))
        return None
    _set_reversal_form_alt(
        new_sub, target, primary_ws_id, primary_text,
        dropped, decision.source_entry_guid, ctx)
    if first_sense is not None:
        _link_remaining_senses(
            new_sub, [first_sense], dropped=dropped, ctx=ctx,
            owner_guid=decision.source_entry_guid,
            owner_label=_entry_label_from_form_alts(decision.reversal_form_alts),
        )
    return new_sub


def _link_remaining_senses(
    entry,
    senses,
    *,
    dropped=None,
    ctx=None,
    owner_guid: str = "",
    owner_label: str = "",
) -> None:
    """`.Add()` every sense in `senses` onto `entry.SensesRS` (the first
    copied sense was already linked via `Create(..., sense=...)` for a
    top-level entry, or needs an explicit first Add for a sub-entry --
    either way this covers "every remaining copied sense"). Never raises;
    tolerates a collection lacking `__contains__` by falling through to a
    bare `.Add()`.

    Issue #361: failed `.Add()` calls emit a `DroppedItemRecord` when
    `dropped` is wired (Move path); bare `pass` left sense links missing
    with no run-report line.

    Issue #367: a missing `SensesRS` collection used to return silently
    even when senses were pending; mirror `owned._link_resolved_item`.

    Issue #525: route every drop through `_report_reversal_drop` so
    `ctx._exec_skips` harnesses see failures without a `dropped` list."""
    coll = getattr(entry, "SensesRS", None)
    if coll is None:
        if not senses:
            return
        for sense in senses:
            _log.warning(
                "reversals._link_remaining_senses: SensesRS unavailable "
                "for entry=%s sense=%s",
                owner_guid or references._guid_str(entry),
                references._guid_str(sense),
            )
            _report_reversal_drop(dropped, ctx, DroppedItemRecord(
                owner_kind="ReversalIndexEntry",
                owner_guid=owner_guid or references._guid_str(entry),
                owner_label=owner_label,
                field_name="SensesRS",
                item_name=references._item_label(sense),
                item_guid=references._guid_str(sense),
                reason="SensesRS unavailable on entry",
            ))
        return
    for sense in senses:
        try:
            if sense in coll:
                continue
        except TypeError:
            pass
        # R6 verified write (#859): already-present (by GUID) is success;
        # a silent Add no-op and a raised Add that did not land both
        # report WRITE_FAILED. Catch stays (AttributeError, TypeError) --
        # other exceptions propagate as before.
        ok, detail = _verified_write.verified_add(
            coll, sense, item_guid=references._guid_str(sense),
            label="SensesRS", catch=(AttributeError, TypeError),
            skip_if_present=True, log=_log)
        if ok:
            continue
        if "returned normally" in detail:
            detail = "Add returned normally but member absent on read-back"
        else:
            _log.warning(
                "reversals._link_remaining_senses: SensesRS.Add failed "
                "for entry=%s sense=%s: %s",
                owner_guid or references._guid_str(entry),
                references._guid_str(sense), detail,
            )
        _report_reversal_drop(dropped, ctx, DroppedItemRecord(
            owner_kind="ReversalIndexEntry",
            owner_guid=owner_guid or references._guid_str(entry),
            owner_label=owner_label,
            field_name="SensesRS",
            item_name=references._item_label(sense),
            item_guid=references._guid_str(sense),
            reason=f"WRITE_FAILED: {detail}",
        ))


def _apply_pos_decision(pos_decision, target_project, target_index, new_entry, resolver_cache,
                         tag, ws_map, source, dropped, entry_guid: str, owner_label: str,
                         ctx=None) -> None:
    """T026 (US2) -- apply one entry's `PartOfSpeechRA` `ReferenceDecision`
    (built at plan time by `_decide_reversal_category`) via the SAME 024
    `references.apply_reference` executor every other reference field in
    this codebase writes through -- CREATE (+ancestors) / UPDATE / LINK all
    write against `target_index`'s OWN `PartsOfSpeechOA` (never
    `LangProject.PartsOfSpeechOA`), replacing the US1 LINK-only block.

    *** DEVIATION (discovered this cycle, documented for QC) *** --
    `apply_reference` is called with `target=target_project` (the FULL
    target FLExProject, `_apply_one_entry`'s own `target` parameter), NOT
    `target_index` -- and with a PER-CALL `ReferenceFieldSpec` (`apply_spec`
    below, built via `dataclasses.replace` off the static
    `REVERSAL_FIELD_MAP["PartOfSpeechRA"].reference_spec`) whose
    `target_list_path` closes over the ALREADY-RESOLVED `target_index`
    instead of reading it from whatever `apply_reference` passes as
    `target`. Rationale: `apply_reference`'s UPDATE arm reads `target.
    PossibilityLists` and its CREATE arm reads `target.Cache`/`target.
    GetFactory(...)` in addition to `spec.target_list_path(target)` --
    `PossibilityLists`/`GetFactory` are FLExProject-level flexicon
    conveniences (confirmed: `flexicon/code/FLExProject.py:315`'s
    `GetFactory`; `BaseOperations.__init__` stores `self.project =
    project`, i.e. `PossibilityLists` is only ever reachable off a project
    handle) -- a bare `IReversalIndex` object has NEITHER. Passing
    `target=target_index` (matching `decide_reference`'s OWN `target`
    binding, per the contract) would make CREATE/UPDATE raise
    `AttributeError` on `target.GetFactory`/`target.PossibilityLists` --
    caught by this function's own fail-soft wrapper below, but silently
    turning EVERY CREATE/UPDATE into a total no-op (not even the LINK
    `setattr` reached) in production. Passing the real project instead
    fixes this: `target.Cache`/`target.PossibilityLists`/`target.
    GetFactory` all resolve correctly, `target.WritingSystems` gives a REAL
    resolver for `source`'s Id-keyed write (unlike `decide_reference`'s
    index-shaped `target`, see `_decide_reversal_category`'s own deviation
    note), and `apply_spec.target_list_path` still ultimately reads
    `target_index.PartsOfSpeechOA` -- R5's "never touch LangProject.
    PartsOfSpeechOA" guarantee is unaffected; only the SIGNAL VALUE plumbed
    through `apply_reference`'s `target` parameter changes, not which
    possibility list ends up written to. LINK/REPORT_DROPPED (the two
    actions that never read `target` at all inside `apply_reference`) are
    unaffected either way.

    The shared `resolver_cache` (the SAME dict threaded through every
    entry `apply_reversals` processes this run) is what actually
    guarantees a reversal category used by K entries is CREATEd at most
    once: `apply_reference`'s CREATE arm checks `cache.get(anc_guid) or
    _find_in_possibility_list(...)` before calling the factory, so every
    entry after the first one to CREATE a given ancestor GUID finds it
    already cached and links to it instead (see `references.py`'s CREATE
    arm) -- no reversal-specific cache logic needed here at all.

    No-ops (never raises) when `pos_decision` is `None` (source
    `PartOfSpeechRA` was unset -- FR-007) or `target_index` is `None` (the
    to-create-index case -- `_decide_reversal_category`'s own guard already
    resolved this to `REPORT_DROPPED` with `target_item=None` at plan time,
    so there is nothing left to write here).

    Issue #285: owner identity is passed into `apply_reference`; drops it
    emits are already owned and exactly-once. Callers do not restamp."""
    if pos_decision is None or target_index is None:
        return
    import dataclasses
    base_spec = REVERSAL_FIELD_MAP["PartOfSpeechRA"].reference_spec
    apply_spec = dataclasses.replace(
        base_spec,
        target_list_path=lambda _project, _idx=target_index: _idx.PartsOfSpeechOA,
    )
    try:
        references.apply_reference(
            pos_decision, target_project, new_entry, apply_spec, resolver_cache, tag,
            ws_map=ws_map, source=source, dropped=dropped,
            owner_guid=entry_guid, owner_label=owner_label,
        )
    except references.UnmappedItemClassError as exc:
        if exc.dropped is not None:
            _report_reversal_drop(dropped, ctx, exc.dropped)  # already owned (#285)
    except RuntimeError as exc:
        _log.warning(
            "reversals._apply_pos_decision: RuntimeError applying "
            "PartOfSpeechRA for entry=%s: %s", entry_guid, exc, exc_info=True,
        )
        _report_reversal_drop(dropped, ctx, DroppedItemRecord(
            owner_kind="ReversalIndexEntry", owner_guid=entry_guid,
            owner_label=owner_label, field_name="PartOfSpeechRA",
            item_name="", item_guid="",
            reason=f"apply_reference failed: {exc}",
        ))
    except (AttributeError, TypeError) as exc:
        _log.warning(
            "reversals._apply_pos_decision: %s applying PartOfSpeechRA "
            "for entry=%s: %s",
            type(exc).__name__, entry_guid, exc, exc_info=True,
        )
        _report_reversal_drop(dropped, ctx, DroppedItemRecord(
            owner_kind="ReversalIndexEntry", owner_guid=entry_guid,
            owner_label=owner_label, field_name="PartOfSpeechRA",
            item_name="", item_guid="",
            reason=f"apply_reference failed: {type(exc).__name__}: {exc}",
        ))


def _apply_one_entry(decision: "ReversalDecision", target, ctx, tag, resolver_cache,
                      dropped, parent_target_entry):
    """Apply one `ReversalDecision` (Move mode): resolve/create the target
    index (every depth -- top-level entries create/reuse it via
    `_ensure_target_index`; sub-entries hit the SAME per-run cache the
    first top-level call already populated), create the entry (top-level
    via the `ReversalIndexEntryOperations` wrapper, which links
    `first_sense` as part of `Create(index, form, sense)`; sub-entry via
    the raw factory, which now ALSO links `first_sense` explicitly --
    cycle-13 fix for T037 Phase-2 Finding 1, see `_create_sub_entry`'s own
    docstring -- so both branches consume `first_sense` identically and the
    `remaining_senses = target_senses[1:] if first_sense is not None else
    target_senses` slice below is correct for both), write every remaining
    `ReversalForm` alt non-destructively, link every remaining copied
    sense, apply the US2 three-way
    `PartOfSpeechRA` decision against the target index's OWN
    `PartsOfSpeechOA` (`_apply_pos_decision`, T026 -- replaces the US1
    LINK-only block), tag with residue (R7 -- `ReversalIndexEntry` has NO
    residue carrier at all per `residue.NO_RESIDUE_CARRIER_CLASSES`; the
    creation itself, recorded here via `dropped`/the caller's own
    accounting, is the audit trail for that case), and recurse
    `SubentriesOS`. Never raises."""
    copy_set = getattr(ctx, "_copy_set", None) or {}
    target_senses = [
        copy_set[g] for g in decision.linked_sense_guids
        if g in copy_set and copy_set[g] is not True
    ]
    first_sense = target_senses[0] if target_senses else None
    primary_ws_id, primary_text = _primary_form(decision)

    # US2 (T025/T026): resolved/created UNCONDITIONALLY now (not just for
    # top-level entries) -- a sub-entry's own `PartOfSpeechRA` also
    # resolves against this SAME per-index list. `_ensure_target_index` is
    # idempotent (per-run cache keyed by `target_ws_id`), so re-deriving it
    # here for every sub-entry in the same tree is a cheap cache hit, never
    # a second `ReversalIndexes.Create` call.
    # Issue #188 (#163 pattern): a top-level entry with no form can never
    # be created, so it must not be the one that creates the target index --
    # otherwise an index whose only entries are formless is left empty in
    # the target. Drop it BEFORE `_ensure_target_index`. (Sub-entries reuse
    # the index their surviving parent already made.)
    if parent_target_entry is None and not primary_text:
        _report_formless_entry(decision, dropped, ctx)
        return None

    target_index = _ensure_target_index(
        decision, target, tag, resolver_cache, dropped, ctx)

    if parent_target_entry is None:
        if target_index is None:
            return None
        new_entry = _create_top_level_entry(
            target, target_index, primary_ws_id, primary_text, first_sense, decision, dropped,
            ctx)
    else:
        new_entry = _create_sub_entry(
            target, parent_target_entry, primary_ws_id, primary_text, first_sense,
            decision, dropped, ctx)
    if new_entry is None:
        return None

    for ws_id, text in decision.reversal_form_alts.items():
        if ws_id == primary_ws_id:
            continue  # already written via Create()'s single-WS form param
        _set_reversal_form_alt(
            new_entry, target, ws_id, text,
            dropped, decision.source_entry_guid, ctx)

    remaining_senses = target_senses[1:] if first_sense is not None else target_senses
    entry_label = _entry_label_from_form_alts(decision.reversal_form_alts)
    _link_remaining_senses(
        new_entry, remaining_senses, dropped=dropped, ctx=ctx,
        owner_guid=decision.source_entry_guid, owner_label=entry_label,
    )

    _apply_pos_decision(
        decision.pos_decision, target, target_index, new_entry, resolver_cache, tag,
        getattr(ctx, "_ws_map", None), getattr(ctx, "source_handle", None), dropped,
        decision.source_entry_guid, entry_label, ctx,
    )

    if residue.has_residue_carrier("ReversalIndexEntry"):
        try:
            ws = getattr(getattr(target, "Cache", None), "DefaultAnalWs", None)
            residue.apply_residue(new_entry, ws, tag, class_name="ReversalIndexEntry")
        except (AttributeError, TypeError):
            pass

    for sub_decision in decision.sub_entry_decisions:
        _apply_one_entry(
            sub_decision, target, ctx, tag, resolver_cache, dropped,
            parent_target_entry=new_entry,
        )
    return new_entry


def apply_reversals(decisions, target, ctx, tag, resolver_cache, dropped) -> None:
    """T016 (US1) -- Move-mode executor for `plan_reversals`'s decisions
    (contracts/reversal-walk.md `apply_reversals`; see the module-level
    banner above for the `tag` signature extension rationale). Never
    raises: every per-entry/per-index failure is caught and reported
    (`_ensure_target_index`/`_create_top_level_entry`/`_create_sub_entry`)
    rather than aborting the rest of the run; anything those helpers do not
    anticipate is caught here per top-level entry and recorded as a
    `DroppedItemRecord` (issue #46 -- this docstring used to promise more
    than the code delivered)."""
    for decision in decisions:
        try:
            _apply_one_entry(
                decision, target, ctx, tag, resolver_cache, dropped,
                parent_target_entry=None,
            )
        except Exception as exc:  # noqa: BLE001 -- issue #46: one entry must not abort the Move
            _log.warning(
                "apply_reversals: entry %s failed: %s: %s",
                decision.source_entry_guid, type(exc).__name__, exc,
            )
            _report_reversal_drop(dropped, ctx, DroppedItemRecord(
                owner_kind="ReversalIndexEntry",
                owner_guid=decision.source_entry_guid,
                owner_label=_entry_label_from_form_alts(decision.reversal_form_alts),
                field_name="ReversalIndexEntry",
                item_name=_entry_label_from_form_alts(decision.reversal_form_alts),
                item_guid=decision.source_entry_guid,
                reason=f"reversal entry apply failed: {type(exc).__name__}: {exc}",
            ))
