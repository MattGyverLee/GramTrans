"""Phase 2 — per-field conflict detection and resolution.

This module is the seam between the Preview-phase planner
(`Lib/preview.py`) and the user-interactive resolver
(`Lib/ui/conflict_dialog.py` in production, FakeConflictResolver in
tests).  Per constitution Principle III (Preview-Before-Mutate), every
ConflictPrompt is produced during planning, BEFORE any LCM mutation.

Public surface:
- `UserCancelled`: raised by `ConflictResolver.resolve` if the user
  dismisses the dialog. The caller MUST catch this and exit before any
  `transfer.execute()` call.
- `ConflictResolver`: Protocol — the interactive prompt's contract.
  Production impl: `Lib/ui/conflict_dialog.py.ConflictDialog`.
- `detect_conflicts(...)`: producer (T017, Phase 3 / US1).
- `_deterministic_merge(...)`: research.md R4 (T018, US1).
- `load_prior_decision(...)`: US3 prior-run recall (T040).
- `decide_merge_write(...)`: issue #289's one props-level write decision.
  The UPDATE writer, Overwrite blanking Preview/Move, and the merge pane
  all render/apply this decision instead of re-deriving outcomes from the
  same source/target property dicts.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Protocol

_log = logging.getLogger(__name__)

if __package__:
    from .residue import strip_residue_props
    from .sync_props import read_syncable_props as _read_syncable_props
    from .lcm_unwrap import unwrap as _shared_unwrap
    from .models import (
        ConflictPrompt,
        DroppedItemRecord,
        MergeDecision,
        MergeDecisionLog,
        MergeResolution,
        Skip,
        SkipReason,
        dropped_dedup_key,
    )
else:
    from residue import strip_residue_props  # type: ignore
    from sync_props import read_syncable_props as _read_syncable_props  # type: ignore
    from lcm_unwrap import unwrap as _shared_unwrap  # type: ignore
    from models import (  # type: ignore
        ConflictPrompt,
        DroppedItemRecord,
        MergeDecision,
        MergeDecisionLog,
        MergeResolution,
        Skip,
        SkipReason,
        dropped_dedup_key,
    )


def _record_conflict_failure(dropped, context, exec_skips, *, category=None,
                             owner_kind, owner_guid="", owner_label="",
                             field_name, item_name="", item_guid="",
                             reason):
    """Route one failure to a report sink; return a ``Skip`` iff no sink.

    Precedence mirrors the transfer executor's (#782): ``context._dropped``
    -> ``exec_skips`` / ``context._exec_skips`` -> explicit ``dropped``.
    A log/report-sink line alone never counts as reported: when no sink is
    wired the caller gets the ``Skip`` back to fold into its own return.
    De-duplicated on the dropped-record identity / skip detail."""
    record = DroppedItemRecord(
        owner_kind=owner_kind or "Conflict",
        owner_guid=owner_guid or "",
        owner_label=owner_label or owner_guid or owner_kind or "Conflict",
        field_name=field_name,
        item_name=item_name,
        item_guid=item_guid or "",
        reason=reason,
    )

    def _append_once(collector):
        key = dropped_dedup_key(record)
        if not any(dropped_dedup_key(existing) == key
                   for existing in collector):
            collector.append(record)

    wired = getattr(context, "_dropped", None) if context is not None else None
    if wired is not None:
        _append_once(wired)
        return None
    skips = exec_skips
    if skips is None and context is not None:
        skips = getattr(context, "_exec_skips", None)
    if skips is not None and category is not None:
        detail = f"{record.owner_label}: {field_name} — {reason}"
        guid = (owner_guid or item_guid or "?").lower()
        if not any(getattr(s, "source_guid", None) == guid
                   and getattr(s, "detail", None) == detail for s in skips):
            skips.append(Skip(
                category=category,
                source_guid=guid,
                reason=SkipReason.DEPENDENCY_UNRESOLVED,
                detail=detail,
            ))
        return None
    if dropped is not None:
        _append_once(dropped)
        return None
    if category is None:
        return None
    return Skip(
        category=category,
        source_guid=(owner_guid or item_guid or "?").lower(),
        reason=SkipReason.DEPENDENCY_UNRESOLVED,
        detail=f"{record.owner_label}: {field_name} — {reason}",
    )


# Property-name patterns that are NEVER merge-eligible (scalar fields
# whose "merge" semantics are not defined: ints, bools, GUID refs).
# When detected, the ConflictPrompt is emitted with merge_eligible=False
# and the UI hides the MERGE button -- only TAKE_SOURCE / KEEP_TARGET /
# SKIP / EDIT_CUSTOM remain.
_NON_MERGEABLE_TYPES = (int, bool, type(None))


class UserCancelled(Exception):
    """The user dismissed an interactive dialog without completing it.

    Phase 2 (FR-213) requires this to be raised by ConflictResolver /
    WSResolver implementations.  The outermost MainFunction catches it
    and returns before any transfer.execute() call, so the target
    project is left bit-identical.
    """


class ConflictResolver(Protocol):
    """Production: PyQt ConflictDialog.  Tests: FakeConflictResolver.

    The protocol is structural -- any object exposing a compatible
    `resolve(...)` method satisfies it.  No runtime check is performed.
    """

    def resolve(self, prompts):
        """Block until the user has answered every prompt.

        Args:
            prompts: tuple[ConflictPrompt, ...].

        Returns:
            tuple[MergeDecision, ...] of the same length and order.

        Raises:
            UserCancelled: if the user dismisses the dialog.
        """
        ...


# ============================================================================
# T017 -- detect_conflicts: produce ConflictPrompt list from a (src, tgt) pair
# ============================================================================

def _is_merge_eligible(value) -> bool:
    """research.md R4: scalars (int/bool/None) are NOT merge-eligible.
    Strings, lists, tuples, sets, dicts (multistrings live as dicts of
    ws_handle -> str), and arbitrary objects with __eq__ are eligible.
    """
    return not isinstance(value, _NON_MERGEABLE_TYPES)


def detect_conflicts(
    src_props,
    tgt_pre_props,
    target_guid: str,
    target_class_name: str,
    prior_log: Optional[MergeDecisionLog] = None,
):
    """Produce a ConflictPrompt tuple from a source/target syncable-props pair.

    Per FR-216 / contracts/conflict-prompt.md:
    - Iterate the INTERSECTION of keys (a key present only on one side
      is not a conflict; Phase 1's source-wins or target-preserved
      applies automatically).
    - Suppress identical-valued pairs (structural equality).
    - For surviving conflicts, attach `prior_log`'s matching decision
      as `prior_decision` when present (US3 recall).
    - Determine `merge_eligible` per type.
    - Return tuple ordered alphabetically by `field_name`.

    Args:
        src_props: dict of source's syncable properties.
        tgt_pre_props: dict of target's pre-overwrite syncable properties.
        target_guid: target object's GUID (string).
        target_class_name: target's LCM ClassName.
        prior_log: optional MergeDecisionLog from a prior run's residue.

    Returns:
        tuple[ConflictPrompt, ...] sorted by field_name.
    """
    if not isinstance(src_props, dict) or not isinstance(tgt_pre_props, dict):
        return ()
    # Build prior-decision lookup once.
    prior_by_field = {}
    if prior_log is not None:
        for d in prior_log.decisions:
            prior_by_field[d.field_name] = d
    prompts = []
    for key in sorted(set(src_props) & set(tgt_pre_props)):
        right = src_props[key]
        left = tgt_pre_props[key]
        if left == right:
            continue  # FR-216: identical -> no prompt
        prompts.append(
            ConflictPrompt(
                target_guid=target_guid,
                target_class_name=target_class_name,
                field_name=key,
                left_value=left,
                right_value=right,
                prior_decision=prior_by_field.get(key),
                merge_eligible=_is_merge_eligible(left) and _is_merge_eligible(right),
            )
        )
    return tuple(prompts)


# ============================================================================
# T018 -- _deterministic_merge: research.md R4 semantics
# ============================================================================

class _MergeNotEligible(Exception):
    """Raised when callers try to merge two scalars."""


def _deterministic_merge(left, right, run_id: str):
    """research.md R4 deterministic merge semantics:

    - str: <left>\\n--- merged GT-<run_id> ---\\n<right>
    - dict (multistring-shaped: {ws_handle: str}): recurse per-key,
      passing through left/right slots when only one side has them.
    - list / tuple / set: set-union preserving left order followed by
      right-only entries.
    - int / bool / None: not eligible -> raise _MergeNotEligible.

    Args:
        left: target's pre-overwrite value.
        right: source's value.
        run_id: GT-YYYYMMDD-HHMMSS run id, embedded in the separator.

    Returns:
        The merged value of the same type as the inputs.

    Raises:
        _MergeNotEligible: if either side is a scalar (int/bool/None).
    """
    if isinstance(left, _NON_MERGEABLE_TYPES) or isinstance(right, _NON_MERGEABLE_TYPES):
        raise _MergeNotEligible(
            f"cannot merge scalar values: left={type(left).__name__} "
            f"right={type(right).__name__}"
        )
    if isinstance(left, str) and isinstance(right, str):
        return f"{left}\n--- merged {run_id} ---\n{right}"
    if isinstance(left, dict) and isinstance(right, dict):
        out = {}
        for k in sorted(set(left) | set(right)):
            if k in left and k in right:
                out[k] = _deterministic_merge(left[k], right[k], run_id)
            elif k in left:
                out[k] = left[k]
            else:
                out[k] = right[k]
        return out
    if isinstance(left, (list, tuple, set, frozenset)) and isinstance(
        right, (list, tuple, set, frozenset)
    ):
        seen = set()
        out_list = []
        for item in list(left) + list(right):
            try:
                key = item
                if key in seen:
                    continue
                seen.add(key)
            except TypeError:
                # Unhashable item -- fall back to linear search.
                if item in out_list:
                    continue
            out_list.append(item)
        if isinstance(left, tuple):
            return tuple(out_list)
        if isinstance(left, (set, frozenset)):
            return type(left)(out_list)
        return out_list
    # Mixed types -- last resort: stringify and concat.
    return f"{left!r}\n--- merged {run_id} ---\n{right!r}"


# ============================================================================
# Conflict-collection helper used by MainFunction (US1 wiring)
# ============================================================================
# Per research.md R1, the planner does not itself capture tgt_pre_props
# (which would double the LCM read for every overwritten object).
# Instead, MainFunction calls this helper after build_run_plan to walk
# plan.overwrites once, capture pre-props + src_props for each, and emit
# ConflictPrompts.  The resolver then runs once on the whole tuple; the
# resolution is folded into an InteractiveSession that execute() consumes.

# Mapping from GrammarCategory.value to the Operations attribute pair
# (source-side accessor, target-side accessor, target-object lookup
# function name) used to fetch syncable properties.  For categories that
# don't have a simple ApplySyncableProperties surface (Templates / Slots /
# MSAs / PhEnvironments), we fall back to None and skip conflict detection.
_OW_OPS = {
    "pos":       ("POS",       "POS",       "_find_target_pos_by_guid"),
    "entry":     ("LexEntry",  "LexEntry",  "_find_target_entry_by_guid"),
    "sense":     ("Senses",    "Senses",    "_find_target_sense_by_guid"),
    "allomorph": ("Allomorphs", "Allomorphs", "_find_target_allo_by_guid"),
}


def _unwrap(obj):
    """flexicon sometimes returns wrapper objects with a .concrete attr
    holding the underlying LCM interface; unwrap before any ICmObject cast.
    Delegates to lcm_unwrap.unwrap (.concrete -> _concrete -> _obj)."""
    return _shared_unwrap(obj)


def _obj_guid(obj) -> str:
    """Extract a GUID string from an LCM object or a duck-typed fake.

    Issue #289: this is the one GUID reader for the entry/sense/allomorph
    target lookups shared by conflict collection and the merge pane.  The
    live path casts through ``ICmObject`` exactly as the former copies did;
    the ``guid``/``Guid`` fallback keeps the pane's offline fakes working
    without a second lookup implementation.
    """
    try:
        from SIL.LCModel import ICmObject  # lazy

        return str(ICmObject(_unwrap(obj)).Guid).lower()
    except Exception:
        for attr in ("guid", "Guid"):
            value = getattr(obj, attr, None)
            if value is not None:
                return str(value).lower()
        return ""


def find_target_entry_by_guid(target, guid):
    """Locate a LexEntry in ``target`` by GUID (issue #289 shared lookup)."""
    wanted = str(guid or "").lower()
    for te in target.LexEntry.GetAll():
        if _obj_guid(te) == wanted:
            return _unwrap(te)
    return None


def find_target_sense_by_guid(target, guid, owner_entry_guid=""):
    """Locate a Sense by GUID, scoped to its owner entry when given.

    Without an owner this scans every entry — the merge pane's historical
    behaviour when a row carries no owner GUID.  Conflict collection keeps
    its stricter owner-required contract through
    :func:`_find_target_sense_by_guid` below.
    """
    wanted = str(guid or "").lower()
    if owner_entry_guid:
        entry = find_target_entry_by_guid(target, owner_entry_guid)
        entries = (entry,) if entry is not None else ()
    else:
        entries = target.LexEntry.GetAll()
    for entry in entries:
        for sense in target.LexEntry.GetSenses(entry):
            if _obj_guid(sense) == wanted:
                return _unwrap(sense)
    return None


def find_target_allo_by_guid(target, guid, owner_entry_guid=""):
    """Locate an Allomorph by GUID, scoped to its owner entry when given.

    The unscoped scan preserves the merge pane's historical behaviour;
    conflict collection uses the owner-required wrapper below.
    """
    wanted = str(guid or "").lower()
    if owner_entry_guid:
        entry = find_target_entry_by_guid(target, owner_entry_guid)
        entries = (entry,) if entry is not None else ()
    else:
        entries = target.LexEntry.GetAll()
    for entry in entries:
        for allo in target.Allomorphs.GetAll(entry):
            if _obj_guid(allo) == wanted:
                return _unwrap(allo)
    return None


# Historical conflict-collection names.  ``_OW_OPS`` looks these up by
# string through ``globals()``, and tests monkeypatch them, so the names
# stay.  Sense/allomorph keep the writer-side owner-required contract: a
# conflict prompt without an owner entry must not silently widen to a
# whole-lexicon scan.
_find_target_entry_by_guid = find_target_entry_by_guid


def _find_target_sense_by_guid(target, guid, owner_entry_guid=""):
    if not owner_entry_guid:
        return None
    return find_target_sense_by_guid(target, guid, owner_entry_guid)


def _find_target_allo_by_guid(target, guid, owner_entry_guid=""):
    if not owner_entry_guid:
        return None
    return find_target_allo_by_guid(target, guid, owner_entry_guid)


def _find_target_pos_by_guid(target, guid):
    """#284: thin delegate to `categories._resolve_target_pos` (identity
    only when called without `src_pos`/`source_handle`).

    T106: the one caller passes `ow.target_guid` -- already a DESTINATION
    GUID -- so omitting the natural-key kwargs is deliberate. The scan
    itself lives in one place; this name remains only because `_OW_OPS`
    looks it up by string via `globals()`.
    """
    try:
        if __package__:
            from . import categories as _categories
        else:
            import categories as _categories  # type: ignore
    except ImportError:  # pragma: no cover -- categories.py is always present
        return None
    # Explicit None kwargs (T094 pin): destination GUID, so the natural key
    # must stay inert. Omitting the keywords would look like a pre-T094
    # two-positional call site.
    return _categories._resolve_target_pos(
        target, guid, src_pos=None, source_handle=None)


def _is_live_project(project) -> bool:
    """True iff `project` is a live flexicon `FLExProject`, judged by its
    `lp` (the LCM LangProject) being a real .NET object.

    Delegates to the single `_is_dotnet_object` definition in `Lib/texts.py`
    (imported lazily, as categories.py/reversals.py do). Never raises."""
    if __package__:
        from . import texts as _texts
    else:
        import texts as _texts  # type: ignore
    try:
        lp = getattr(project, "lp", None)
    except Exception:  # noqa: BLE001 -- a fake may raise on attribute access
        return False
    return _texts._is_dotnet_object(lp)


def collect_overwrite_conflicts(plan, source, target, prior_logs_by_guid=None,
                                dropped=None, context=None, exec_skips=None):
    """Walk plan.overwrites; for every category whose ops surface supports
    GetSyncableProperties, capture src_props + tgt_pre_props and call
    detect_conflicts.  Returns a flat tuple of ConflictPrompt across all
    overwrites.

    `prior_logs_by_guid` (US3 recall): optional dict[str -> MergeDecisionLog]
    threaded into detect_conflicts per object.

    `dropped` / `context` / `exec_skips`: report sink for an overwrite whose
    conflict prompt could NOT be collected (no ops wiring, accessor or
    finder absent, source/target object not found, props unreadable).
    Skipping it silently would let the overwrite proceed unprompted with
    nothing in the report saying so; each such overwrite records one
    de-duplicated drop/skip instead. Callers that pass no sink still get
    the log warning.

    NOTE: this helper is for caller-side MVP collection BEFORE execute()
    runs.  It performs LCM reads but no writes; safe to call during
    Preview phase or just before Move (the user prompt happens between
    this call and execute()).
    """
    prior_logs_by_guid = prior_logs_by_guid or {}
    # Liveness test asks the OBJECT, not the process (#57; the bug class of
    # f9676ad / 201d9cd). This used to bail only on `ImportError` from
    # `from SIL.LCModel import ICmObject` -- a fact about the PROCESS. Once
    # anything has imported flexicon the import succeeds, the bail is dead,
    # and a mocked source/target reaches `ICmObject(fake)`, which raises
    # `TypeError` out of this function instead of returning ().
    if not (_is_live_project(source) and _is_live_project(target)):
        # Not a live LCM project pair -- caller is presumably running unit
        # tests with mocked source/target.  Bail.
        return ()
    from SIL.LCModel import ICmObject  # lazy; both projects are live
    prompts = []
    # Build source-entry index once for entry/sense/allomorph lookups.
    src_entry_by_guid = {}
    for se in source.LexEntry.GetAll():
        concrete = _unwrap(se)
        src_entry_by_guid[str(ICmObject(concrete).Guid).lower()] = concrete
    def _absent(ow, reason):
        _log.warning(
            "collect_overwrite_conflicts: %s guid=%s -- %s; "
            "no conflict prompt collected",
            ow.category.value, ow.source_guid, reason)
        _record_conflict_failure(
            dropped, context, exec_skips,
            category=ow.category,
            owner_kind=ow.category.value,
            owner_guid=ow.source_guid,
            owner_label=(getattr(ow, "summary", "") or "").strip()
            or ow.source_guid,
            field_name="(conflict collection)",
            item_name=ow.category.value,
            item_guid=ow.source_guid,
            reason=f"conflict prompt not collected: {reason}",
        )

    for ow in getattr(plan, "overwrites", ()):
        cat = ow.category.value
        ops_info = _OW_OPS.get(cat)
        if ops_info is None:
            _absent(ow, "category has no conflict-collection ops wiring")
            continue
        src_ops_name, tgt_ops_name, finder_name = ops_info
        src_ops = getattr(source, src_ops_name, None)
        tgt_ops = getattr(target, tgt_ops_name, None)
        if src_ops is None or tgt_ops is None:
            _absent(ow, f"ops accessor {src_ops_name!r}/{tgt_ops_name!r} "
                        "absent on source/target")
            continue
        finder = globals().get(finder_name)
        if finder is None:
            _absent(ow, f"target finder {finder_name!r} absent")
            continue
        # Look up source object.
        if cat == "pos":
            # T106 + #284: same seam as every other category-presence lookup
            # (`categories._resolve_target_pos`), called WITHOUT natural-key
            # kwargs. `ow.target_guid` is already a DESTINATION GUID -- the
            # same value this function uses a few lines down as a destination
            # identity key (`prior_logs_by_guid.get(ow.target_guid)`), and
            # every producer of a POS overwrite either verified the GUID
            # present in the target or took it from the matched destination
            # object itself. Passing `src_pos` here would re-derive a decision
            # Preview already recorded and could override a T091 reuse.
            # Principle III.
            tgt_obj = finder(target, ow.target_guid)
            src_obj = None
            for p in source.POS.GetAll(recursive=True):
                concrete = _unwrap(p)
                if str(ICmObject(concrete).Guid).lower() == ow.source_guid.lower():
                    src_obj = concrete
                    break
        elif cat == "entry":
            tgt_obj = finder(target, ow.target_guid)
            src_obj = src_entry_by_guid.get(ow.source_guid.lower())
        elif cat == "sense":
            tgt_obj = finder(target, ow.target_guid, ow.owner_guid)
            src_entry = src_entry_by_guid.get(ow.owner_guid.lower())
            src_obj = None
            if src_entry is not None:
                for s in source.LexEntry.GetSenses(src_entry):
                    concrete = _unwrap(s)
                    if str(ICmObject(concrete).Guid).lower() == ow.source_guid.lower():
                        src_obj = concrete
                        break
        elif cat == "allomorph":
            tgt_obj = finder(target, ow.target_guid, ow.owner_guid)
            src_entry = src_entry_by_guid.get(ow.owner_guid.lower())
            src_obj = None
            if src_entry is not None:
                for a in source.Allomorphs.GetAll(src_entry):
                    concrete = _unwrap(a)
                    if str(ICmObject(concrete).Guid).lower() == ow.source_guid.lower():
                        src_obj = concrete
                        break
        else:
            _absent(ow, "category has no conflict-collection lookup")
            continue
        if src_obj is None or tgt_obj is None:
            _absent(ow, "source or target object not found "
                        f"(src={'found' if src_obj is not None else 'missing'}, "
                        f"tgt={'found' if tgt_obj is not None else 'missing'})")
            continue
        try:
            # Issue #305: source incl. stored-but-inactive alternatives;
            # target stays active-only (see Lib/sync_props.py).
            src_props = _read_syncable_props(src_ops, src_obj)
            # Issue #87: compare the target without our own [GT-Tag] line.
            tgt_pre_props = strip_residue_props(
                tgt_ops.GetSyncableProperties(tgt_obj)
            )
        except (AttributeError, TypeError) as exc:
            _absent(ow, f"syncable properties unreadable "
                        f"({type(exc).__name__}: {exc})")
            continue
        prior_log = prior_logs_by_guid.get(ow.target_guid)
        for p in detect_conflicts(
            src_props=src_props,
            tgt_pre_props=tgt_pre_props,
            target_guid=ow.target_guid,
            target_class_name=cat,
            prior_log=prior_log,
        ):
            prompts.append(p)
    return tuple(prompts)


def load_prior_log(tgt_object):
    """T040 / US3 -- read the target object's residue tag and recover the
    MergeDecisionLog from its `merge=` segment, or None if absent /
    unparseable.

    Per FR-215 graceful degradation: a corrupted tag returns None so
    the caller falls back to fresh-prompt behaviour for that field.

    Args:
        tgt_object: an LCM object exposing `LiftResidue` (str-typed on
            ILexEntry / IMoAffixAllomorph / IMoInflAffMsa per Phase 1.3c)
            or `Description` (multistring on Carrier-B objects).

    Returns:
        MergeDecisionLog or None.
    """
    if __package__:
        from .residue import ImportResidueTag
    else:
        from residue import ImportResidueTag
    if tgt_object is None:
        return None
    # Try LiftResidue first (Carrier A); fall back to Description (Carrier B).
    lift = getattr(tgt_object, "LiftResidue", None)
    text = None
    if isinstance(lift, str) and lift:
        text = lift
    elif lift is not None and hasattr(lift, "get_String"):
        # Multistring LiftResidue: pull best-available text.
        try:
            ts = lift.BestAnalysisAlternative
            text = (ts.Text or "") if ts is not None else ""
        except (AttributeError, TypeError):
            text = ""
    if not text:
        desc = getattr(tgt_object, "Description", None)
        if desc is not None:
            try:
                ts = desc.BestAnalysisAlternative
                text = (ts.Text or "") if ts is not None else ""
            except (AttributeError, TypeError):
                text = ""
    if not text:
        return None
    tag = ImportResidueTag.parse(text)
    if tag is None:
        return None
    return tag.decode_merge_log()


def load_prior_decision(tgt_object, field_name: str):
    """T040 / US3 -- recover the prior-run MergeDecision for `field_name`
    on `tgt_object`, or None if absent.

    Convenience wrapper around `load_prior_log` for callers that want a
    per-field lookup.
    """
    log = load_prior_log(tgt_object)
    if log is None:
        return None
    for d in log.decisions:
        if d.field_name == field_name:
            return d
    return None


def build_session_from_resolutions(prompts, decisions):
    """Helper: given a tuple of ConflictPrompts and the matching tuple of
    MergeDecisions returned by a ConflictResolver, build an
    InteractiveSession with merge_decisions_by_guid populated.

    Args:
        prompts: tuple[ConflictPrompt, ...] -- the input the resolver received.
        decisions: tuple[MergeDecision, ...] -- same length, same order.

    Returns:
        InteractiveSession.

    Raises:
        ValueError: if lengths differ.
    """
    if __package__:
        from .models import InteractiveSession
    else:
        from models import InteractiveSession
    if len(prompts) != len(decisions):
        raise ValueError(
            f"prompts/decisions length mismatch: {len(prompts)} vs {len(decisions)}"
        )
    decisions_by_guid = {}
    for p, d in zip(prompts, decisions):
        log = decisions_by_guid.setdefault(p.target_guid, [])
        log.append(d)
    # Build MergeDecisionLog per target_guid.
    if __package__:
        from .models import MergeDecisionLog
    else:
        from models import MergeDecisionLog
    out = {
        guid: MergeDecisionLog(target_guid=guid, decisions=tuple(decs))
        for guid, decs in decisions_by_guid.items()
    }
    return InteractiveSession(merge_decisions_by_guid=out)


# ============================================================================
# 022-disposition-model: per-item disposition computation (T015-T017, T020-T022)
# ============================================================================

import enum as _enum


class ItemDisposition(_enum.Enum):
    """Per-item outcome computed during the Preview / plan phase (022 FR-005).

    IGNORE   : item was never selected by the user; it never enters the plan.
    SKIP     : selected, present in target, all user-editable fields in sync
               (2-way: source == target; or 3-way: baseline unchanged too).
               No write occurs.
    ADD      : not present in target; will be added regardless of intent.
    UPDATE   : present; >=1 diverged field; UPDATE intent governs write
               (non-destructive: source wins where diverged, preserves where
               source is empty).
    OVERWRITE: present; >=1 diverged field; OVERWRITE intent governs write
               (destructive: source wins unconditionally, may blank target).
    """
    IGNORE = "ignore"
    SKIP = "skip"
    ADD = "add"
    UPDATE = "update"
    OVERWRITE = "overwrite"


def _is_empty(value) -> bool:
    """Return True if `value` is semantically empty for UPDATE skip-write decisions.

    Empty means:
    - None
    - str: empty or whitespace-only, OR the flexicon empty-sentinel "***" (after
      strip).  A value that strips to "***" is treated as unset (FR-003 P1-1/P1-2).
    - dict (multistring): empty dict, OR every value is itself _is_empty (all-empty
      multistring like {"en":"","fr":""} must be treated as empty — P1-1).
    - list/tuple/set/frozenset: zero-length.
    Non-empty scalars (int 0, bool False) are considered non-empty because they
    carry intentional data.
    """
    _EMPTY_SENTINEL = "***"
    if value is None:
        return True
    if isinstance(value, str):
        stripped = value.strip()
        return stripped == "" or stripped == _EMPTY_SENTINEL
    if isinstance(value, dict):
        if len(value) == 0:
            return True
        # Multistring: empty iff every value is itself empty (P1-1).
        return all(_is_empty(v) for v in value.values())
    if isinstance(value, (list, tuple, set, frozenset)):
        return len(value) == 0
    return False


#: Public name for the one empty-value definition (issue #289).  The merge
#: pane used to treat only ``None``/``""`` as empty while the writer also
#: treats whitespace and the flexicon ``"***"`` sentinel as empty, so the
#: pane could promise a fill/blanking the write never performs (or hide one
#: it does).  Every props-level consumer now asks this function.
is_empty_value = _is_empty


def compute_field_diff(src_props: dict, tgt_props: dict) -> dict:
    """Return a dict of {field_name: (src_value, tgt_value)} for fields that differ.

    Only keys present in BOTH dicts are compared (intersection).  A key absent
    from one side is not a conflict (source-wins or target-preserved by caller).
    """
    if not isinstance(src_props, dict) or not isinstance(tgt_props, dict):
        return {}
    diff = {}
    for key in sorted(set(src_props) & set(tgt_props)):
        if src_props[key] != tgt_props[key]:
            diff[key] = (src_props[key], tgt_props[key])
    return diff


def _is_multistring(value) -> bool:
    """True for a {ws_id: text} multistring dict as GetSyncableProperties emits
    it (every value a str or None). Nested-structure dicts (feature specs etc.)
    are NOT multistrings and are compared whole."""
    return isinstance(value, dict) and all(
        v is None or isinstance(v, str) for v in value.values()
    )


def _text_eq(a, b) -> bool:
    """Exact equality, deliberately: the Preview planner's per-WS comparison
    (`categories._compare_multistring_per_ws`) compares text exactly, and the
    Merge writer must not disagree with what Preview promised. Unicode
    normalisation, if adopted, belongs in both places at once."""
    return a == b


def _merge_delta(src_val, tgt_val, ws_map=None):
    """The ONE real-Merge write decision for a single field (issue #22 Part 1).

    Returns the value to hand to ``ApplySyncableProperties`` for this field,
    or None when Merge must not write it:

    - empty source (None / "" / "***" / {} / [] / all-empty multistring)
      -> None: never blank a target from an empty source;
    - multistring -> only the NON-EMPTY source alternatives whose text differs
      from the target's alternative at the (``ws_map``-translated) target WS.
      Target-only alternatives are never in the delta, and an alternative that
      already matches is not re-written, so a source ``{"en": "x"}`` against a
      target ``{"en": "x", "fr": "z"}`` is NOT a divergence (it used to be:
      the whole-dict compare made every re-run an UPDATE);
    - anything else -> the source value when it differs from the target.

    A target key that is absent (flexicon omits empty fields from
    GetSyncableProperties) is treated as empty, so a source-only key is filled.
    """
    if _is_empty(src_val):
        return None
    if _is_multistring(src_val):
        tgt_alts = tgt_val if isinstance(tgt_val, dict) else {}
        delta = {}
        for ws_id, text in src_val.items():
            if _is_empty(text):
                continue
            tgt_ws = ws_map.get(ws_id, ws_id) if ws_map else ws_id
            if _text_eq(text, tgt_alts.get(tgt_ws)):
                continue
            delta[ws_id] = text
        return delta or None
    if _text_eq(src_val, tgt_val):
        return None
    return src_val


def compute_merge_fillable(src_props: dict, tgt_props: dict, ws_map=None) -> dict:
    """Return {field: (value_to_write, tgt_value)} for every field the UPDATE
    (real Merge) write semantic writes.

    Iterates the SOURCE keys (a key absent from the target is an empty target
    field -- audit blind spot 6) and applies :func:`_merge_delta` per field.
    :func:`apply_update_semantic` writes exactly this dict, and
    :func:`compute_disposition` resolves UPDATE vs SKIP from it, so disposition
    and writer agree by construction.

    This is the UPDATE arm of :func:`decide_merge_write` (issue #289);
    the OVERWRITE arm pairs its source writes with
    :func:`compute_overwrite_deletions`.
    """
    if not isinstance(src_props, dict) or not isinstance(tgt_props, dict):
        return {}
    fillable = {}
    for key in sorted(src_props):
        tgt_val = tgt_props.get(key)
        delta = _merge_delta(src_props[key], tgt_val, ws_map=ws_map)
        if delta is not None:
            fillable[key] = (delta, tgt_val)
    return fillable


def compute_disposition(
    src_props,
    tgt_props,
    intent,
    prior_baseline=None,
    ws_map=None,
) -> "ItemDisposition":
    """Compute the per-item ItemDisposition (022 FR-005, T015, T020, T022).

    Args:
        src_props: dict of source's syncable properties (or None if item is
            new / not-yet-fetched).  None -> ADD.
        tgt_props: dict of target's syncable properties.  None -> ADD (not
            present in target).
        intent: ConflictMode — the user's chosen transfer intent for the
            category (LINK / UPDATE / OVERWRITE / ADD_NEW).
        prior_baseline: optional dict of the target's props at the time of the
            PRIOR run (from residue snapshot).  When provided, enables 3-way
            comparison: a field that matches *both* the baseline and the current
            target is "untouched" and contributes no divergence (auto-SKIP).
            When absent, 2-way comparison only (first-run behaviour, T022).
        ws_map: optional {source_ws_id: target_ws_id}; the same mapping the
            UPDATE writer receives, so the per-alternative comparison here
            matches the one :func:`apply_update_semantic` performs.

    Returns:
        ItemDisposition.

    Note: IGNORE is NOT computed here -- IGNORE is the disposition for items
    that were never selected and thus never enter the plan.  Callers that
    enumerate unselected items must assign IGNORE themselves.
    """
    # Lazy import to avoid a top-level circular dependency.
    if __package__:
        from .models import ConflictMode as _ConflictMode
    else:
        from models import ConflictMode as _ConflictMode  # type: ignore

    # Item not present in target -> ADD (regardless of intent).
    if tgt_props is None or src_props is None:
        return ItemDisposition.ADD

    # UPDATE (real Merge, issue #22 Part 1) without a baseline: the disposition
    # is decided by the SAME per-field delta the writer applies, so UPDATE
    # means "apply_update_semantic will write >= 1 field" and SKIP means it
    # would write nothing (identical, empty-source-only, or target-only-alt
    # differences). The intersection diff below is not consulted -- it can
    # neither see a source-only key nor tell an empty source from a change.
    if intent == _ConflictMode.UPDATE and prior_baseline is None:
        if compute_merge_fillable(src_props, tgt_props, ws_map=ws_map):
            return ItemDisposition.UPDATE
        return ItemDisposition.SKIP

    # Compute effective diff.
    if prior_baseline is not None:
        # 3-way: suppress fields where target matches baseline (untouched, T020).
        # A field is "diverged" only if it changed since the prior run in the
        # source direction, i.e. src != tgt AND (tgt changed since baseline OR
        # src changed since baseline).  Simplest safe interpretation: exclude
        # fields where tgt == baseline (no change in target since last run).
        raw_diff = compute_field_diff(src_props, tgt_props)
        diff = {
            k: v
            for k, v in raw_diff.items()
            if prior_baseline.get(k) != tgt_props.get(k)  # target drifted from baseline
            or src_props.get(k) != prior_baseline.get(k)   # source changed since baseline
        }
    else:
        # 2-way: any src != tgt is diverged (first-run behaviour, T022).
        diff = compute_field_diff(src_props, tgt_props)

    if not diff:
        # Zero diverged fields by intersection diff.  Under UPDATE (real Merge),
        # a source-only or empty-target field that a non-empty source would fill
        # is still a reason to write, but the intersection diff never sees it.
        # Detect those fillable fields so the item resolves to UPDATE, not SKIP.
        if intent == _ConflictMode.UPDATE and compute_merge_fillable(
            src_props, tgt_props, ws_map=ws_map
        ):
            return ItemDisposition.UPDATE
        # Issue #22 Part 2: a deletion-only divergence (target-only WS
        # alternative, source-blanked scalar) is invisible to the
        # intersection diff, but true Overwrite blanks it -- disposition
        # and writer agree by consulting the same deletion computation.
        if intent == _ConflictMode.OVERWRITE and compute_overwrite_deletions(
            src_props, tgt_props, ws_map=ws_map
        ):
            return ItemDisposition.OVERWRITE
        # Zero diverged fields -> SKIP (no write needed).
        return ItemDisposition.SKIP

    # >=1 diverged field: disposition follows intent.
    if intent in (_ConflictMode.LINK, _ConflictMode.ADD_NEW):
        # LINK / ADD_NEW: no field-level writes to existing items -> SKIP
        # (the item IS present; LINK writes nothing to it).
        return ItemDisposition.SKIP
    if intent == _ConflictMode.UPDATE:
        return ItemDisposition.UPDATE
    if intent == _ConflictMode.OVERWRITE:
        return ItemDisposition.OVERWRITE
    # Unknown intent: conservative SKIP.
    return ItemDisposition.SKIP


def _unapplied_parts(key, written, readback, ws_map=None):
    """Return a description of what of `written` is NOT on the read-back, or
    "" when everything requested landed.

    `readback` is a fresh ``GetSyncableProperties`` of the target taken after
    the writes. flexicon omits empty fields from that dict, so a key we wrote
    with a non-empty value that is still absent did not land. For a
    multistring only the alternatives we wrote are checked (at their
    ``ws_map``-translated target WS); a list is checked for containment.
    """
    if key not in readback:
        return "field absent on read-back"
    got = readback[key]
    if _is_multistring(written):
        got_alts = got if isinstance(got, dict) else {}
        missing = []
        for ws_id, text in written.items():
            tgt_ws = ws_map.get(ws_id, ws_id) if ws_map else ws_id
            if not _text_eq(text, got_alts.get(tgt_ws)):
                missing.append(tgt_ws)
        return ("writing system(s) %s not applied" % ", ".join(missing)) if missing else ""
    if isinstance(written, (list, tuple)) and isinstance(got, (list, tuple)):
        absent = [v for v in written if v not in got]
        return ("%d of %d value(s) not applied" % (len(absent), len(written))) if absent else ""
    return "" if _text_eq(written, got) else "read-back value differs"


#: Syncable-props keys the per-field writer cannot carry, by category value
#: (issue #54/#22; moved here from transfer.py for #289 so the pane's
#: unwritable-key projection and the writer share one table).
#: ``PhonemeGuids`` is a list of SOURCE phoneme GUIDs -- flexicon's base loop
#: cannot write it and a source GUID does not name a natural-key-matched
#: starter phoneme; membership is wired by Deferred Links. ``Questions`` is
#: an aggregate read of QuestionsOS with no writable ``item.Questions``.
#: Keys are GrammarCategory values (strings) so this module needs no
#: category enum import at table-definition time.
UNWRITABLE_PROPS_KEYS: dict = {
    "natural_classes": ("PhonemeGuids",),
    "semantic_domains": ("Questions",),
}


def unwritable_props_keys(category) -> tuple:
    """Unwritable props keys for a category (enum, value string, or None)."""
    key = getattr(category, "value", category)
    return UNWRITABLE_PROPS_KEYS.get(str(key or ""), ())


def apply_update_semantic(src_props: dict, tgt_props: dict, ops, tgt_obj,
                          ws_map=None, report_sink=None, label: str = "",
                          dropped=None, context=None, exec_skips=None,
                          category=None, owner_kind="", owner_guid="",
                          owner_label="", _mode=None, skipped_ws=(),
                          keep_fields=()) -> int:
    """Apply the real Merge (UPDATE) decision (022 FR-003, issue #22).

    Issue #289: ``_mode`` selects another ``MergeWriteMode`` decision to
    apply through the same per-field write + read-back verification
    (``apply_fill_gaps_semantic`` is the public FILL_GAPS entry); the
    decision object is ``decide_merge_write`` either way, so SIMILAR/GOLD
    executors no longer re-decide via flexicon ``fill_gaps=True``.

    Writes exactly :func:`compute_merge_fillable`'s delta, field by field:
    the SOURCE keys drive (a key the target dict omits is an empty target
    field and is filled); an empty source never blanks the target; for a
    multistring only the non-empty, differing source alternatives are written,
    so a target-only writing-system alternative is never touched.

    Partial applies are auditable (audit blind spot 5). Two failure kinds are
    surfaced on `report_sink.Warning` (and the module log), recorded on the
    `dropped` / `context` / `exec_skips` sink, and neither is counted as
    written:

    - a per-field ``ApplySyncableProperties`` raising AttributeError/TypeError;
    - a write flexicon accepted but silently skipped (its ``_apply_props_loop``
      drops object-reference values, unresolvable writing systems and other
      shapes it does not handle without raising). These are detected by
      reading the target back with ``ops.GetSyncableProperties`` after the
      writes and checking that every requested value is present. When the
      read-back raises (or returns a non-dict), every attempted field is
      recorded unverified and NONE is counted as written -- an unverified
      write must not read as a confirmed one. (An `ops` with no getter at
      all is a test double with no verification surface; its writes keep
      the legacy count.)

    Args:
        src_props: dict returned by GetSyncableProperties on the source object.
        tgt_props: dict returned by GetSyncableProperties on the target object.
        ops: the Operations instance (must expose ApplySyncableProperties).
        tgt_obj: the target LCM object to write to.
        ws_map: optional {source_ws_id: target_ws_id} dict forwarded to
            ApplySyncableProperties so multilingual values under a source WS Id
            the target lacks are remapped instead of silently dropped.
        report_sink: optional sink with ``Warning(str)``; when None the
            warnings go to the module log only.
        label: prefix for the warning lines (e.g. ``"[pos] guid=1234abcd"``).
        dropped / context / exec_skips: report sink for per-field failures
            (see `_record_conflict_failure` precedence). Production callers
            must thread one; a warning line alone is not a report.
        category / owner_kind / owner_guid / owner_label: identity stamped
            on the failure records.

    Returns:
        int: number of fields written AND confirmed on read-back. 0 if
        nothing needed writing, or if the read-back failed (unverified).
    """
    def _warn(msg):
        line = ("  %s %s" % (label, msg)) if label else ("  " + msg)
        _log.warning("apply_update_semantic: %s", line.strip())
        if report_sink is not None:
            report_sink.Warning(line)

    def _record(key, reason):
        _record_conflict_failure(
            dropped, context, exec_skips,
            category=category,
            owner_kind=owner_kind or "UpdateSemantic",
            owner_guid=owner_guid,
            owner_label=owner_label or label or owner_guid,
            field_name=str(key),
            item_name=str(key),
            reason=reason,
        )

    attempted = {}
    # Issue #289: the writer applies the same decision object the pane
    # renders, rather than a writer-private derivation of it.
    decision = decide_merge_write(
        src_props, tgt_props,
        _mode if _mode is not None else MergeWriteMode.UPDATE,
        ws_map=ws_map, skipped_ws=skipped_ws, keep_fields=keep_fields)
    for key, value in decision.writes:
        try:
            ops.ApplySyncableProperties(tgt_obj, {key: value}, ws_map=ws_map)
        except (AttributeError, TypeError) as exc:
            _warn("MERGE partial apply: field %r NOT written (%s: %s)"
                  % (key, type(exc).__name__, exc))
            _record(key, "MERGE partial apply: field not written "
                         f"({type(exc).__name__}: {exc})")
            continue
        attempted[key] = value
    if not attempted:
        return 0

    # Target read-back stays active-only: a mapped CREATE target WS is
    # ensured active before writes, so a carried inactive-source
    # alternative is visible here (issue #305; Lib/sync_props.py).
    getter = getattr(ops, "GetSyncableProperties", None)
    if getter is None:
        return len(attempted)  # nothing to verify against (test doubles)
    try:
        readback = getter(tgt_obj)
    except Exception as exc:  # noqa: BLE001 -- LCM/COM failures are wide
        _warn("MERGE read-back failed (%s: %s); %d field write(s) unverified"
              % (type(exc).__name__, exc, len(attempted)))
        for key in attempted:
            _record(key, "MERGE write unverified: read-back failed "
                         f"({type(exc).__name__}: {exc})")
        return 0
    if not isinstance(readback, dict):
        _warn("MERGE read-back returned %s, not a props dict; "
              "%d field write(s) unverified"
              % (type(readback).__name__, len(attempted)))
        for key in attempted:
            _record(key, "MERGE write unverified: read-back returned "
                         f"{type(readback).__name__}, not a props dict")
        return 0

    written = 0
    for key, value in attempted.items():
        problem = _unapplied_parts(key, value, readback, ws_map=ws_map)
        if problem:
            _warn("MERGE partial apply: field %r not applied -- requested "
                  "value not present on read-back after ApplySyncableProperties"
                  " (%s)" % (key, problem))
            _record(key, "MERGE partial apply: field not applied -- "
                         f"requested value not present on read-back ({problem})")
        else:
            written += 1
    return written


def apply_fill_gaps_semantic(src_props: dict, tgt_props: dict, ops, tgt_obj,
                             ws_map=None, report_sink=None, label: str = "",
                             dropped=None, context=None, exec_skips=None,
                             category=None, owner_kind="", owner_guid="",
                             owner_label="", skipped_ws=(),
                             keep_fields=()) -> int:
    """Apply the FILL_GAPS (SIMILAR/GOLD merge) decision (issue #289).

    Same per-field write + read-back verification as
    :func:`apply_update_semantic`, deciding via
    ``decide_merge_write(..., MergeWriteMode.FILL_GAPS)`` -- the decision
    the pane renders for MERGE_KEEP -- instead of handing the whole props
    dict to flexicon ``ApplySyncableProperties(fill_gaps=True)`` to
    re-decide with its own empty definition."""
    return apply_update_semantic(
        src_props, tgt_props, ops, tgt_obj, ws_map=ws_map,
        report_sink=report_sink, label=label, dropped=dropped,
        context=context, exec_skips=exec_skips, category=category,
        owner_kind=owner_kind, owner_guid=owner_guid,
        owner_label=owner_label, _mode=MergeWriteMode.FILL_GAPS,
        skipped_ws=skipped_ws, keep_fields=keep_fields)


# ============================================================================
# 022 T014: Flexicon version gate for Phoneme/Environment field-diff promotion
# ============================================================================

# First pyflexicon release whose PhonemeOperations / EnvironmentOperations
# GetSyncableProperties no longer call ``.get_String()`` on the scalar
# ITsString fields (``BasicIPASymbol``, ``StringRepresentation``), AND whose
# write half round-trips them: flexicon commit 1f9f747b ("guard mono ITsString
# vs multi-string in Phoneme/Environment GetSyncableProperties"), first tagged
# v4.1.2 (absent from v4.1.1).  That same commit added
# ``PhonemeOperations.__ApplyBasicIPASymbol`` (scalar-tolerant setter); the
# Environment write rides ``BaseOperations``' ITsString ``MakeString``
# fallback for a plain-str value, present at v4.1.2.  Issue #16 / Ruling Y.
#
# The pyproject floor (pyflexicon>=4.8.0) is already above this, so on any
# supported install the gate is open; it stays as a fail-closed guard against
# an out-of-floor or metadata-less install rather than moving the floor.
_FLEXICON_ITSTRING_FIX_VERSION = "4.1.2"


def _phoneme_env_field_diff_enabled() -> bool:
    """Return True if the installed pyflexicon version supports
    GetSyncableProperties on Phoneme and PH_ENVIRONMENT objects without
    the ITsString.get_String defect (022 T014 / Ruling Y, issue #16).

    At or above _FLEXICON_ITSTRING_FIX_VERSION, Phoneme and PH_ENVIRONMENT
    get full field-diff UPDATE (Tier A).  Below it -- or when the installed
    version cannot be read -- they stay SELECTOR-ONLY (Tier C).
    """
    try:
        import importlib.metadata as _meta
        installed = _meta.version("pyflexicon")
        from packaging.version import Version
        return Version(installed) >= Version(_FLEXICON_ITSTRING_FIX_VERSION)
    except Exception:
        return False  # fail-closed: stay SELECTOR-ONLY if version unreadable


# ============================================================================
# Issue #22 Part 2 -- true Overwrite blanking (GramTrans-side mirror)
# ============================================================================
#
# flexicon (checked at main d65aa5a5, 4.14.0) still has no mirror mode:
# ``BaseOperations._apply_props_loop`` skips ``None`` values and empty text
# alternatives and never touches target WS alternatives absent from the
# source dict, and ``ApplySyncableProperties`` takes no ``mode=`` argument.
# GramTrans therefore mirrors the blanking half itself, from the same two
# props dicts the overwrite executor already holds (source props + the
# pre-overwrite target snapshot that also feeds the residue tag):
#
# - :func:`compute_overwrite_deletions` is the ONE decision function. Preview
#   renders its rows (``preview.render_overwrite_deletions``) and Move applies
#   exactly them, so what Preview promises to blank is what Move blanks.
# - :func:`apply_overwrite_deletions` performs the clears directly on the
#   target object (multistring ``set_String(handle, None)`` -- the LCM
#   alternative-removal idiom flexicon itself uses -- scalar ``""``, RA
#   ``None``), each verified by read-back; a clear that does not land is
#   recorded on the report sink, never counted.
#
# Scope, deliberately: only shapes whose "source is blank" is unambiguous
# from the props dicts -- multistring alternatives, plain-string scalars,
# atomic references (``*RA`` GUID strings, only when the source key is
# present-and-empty), bool/int scalars (only on an EXPLICIT source
# False/0/None: flexicon emits those defaults unconditionally for the
# fields it syncs, e.g. ``IsAbstract``/``HomographNumber``/``Disabled``,
# while an ABSENT key may mean "not syncable" and never blanks), and
# reference-collection/sequence members (``*RC``/``*RS``/``PublishIn``
# GUID sets, only when the source key is present -- an explicit empty
# set clears, a present set removes target-only members). The
# resolver-routed reference fields stay FR-007 through ``keep_fields``
# (their empty source is a resolver no-op, never a clear), and owning
# ``*OC``/``*OS`` collections are never member-removed here: removing an
# owned child deletes it, which is not safe to decide from GUID sets
# alone offline. Template slot sequences are ``*RS`` references, so
# reconciling them removes the reference and the slot object survives
# under its POS. Custom fields are decided by the #306 value filler
# (``custom_values.ValueFiller.overwrite_plan``), the one place that can
# read them; Preview renders its rows beside these.
#
# Writing-system guardrails: an alternative in a writing system the
# operator SKIPped, or whose source tag is present but unmapped, is never
# blanked -- the operator chose not to manage that writing system in this
# run. A target-only alternative (no source counterpart under the mapping)
# IS blanked: clearing target-only WS alternatives is the defining half of
# true Overwrite that Merge must never do.

import collections as _collections

#: One blanking Move will perform: ``field`` on the target object, at
#: writing system ``ws_id`` (None for a whole-field clear), removing
#: ``target_value`` (kept for the Preview line / report). ``kind`` is
#: ``"blank"`` (multistring alternative / string scalar / ``*RA``),
#: ``"reset"`` (bool/int back to the explicit source default
#: ``source_value``), or ``"member"`` (one ``member_guid`` removed from a
#: reference collection/sequence). Custom-field rows reuse the shape
#: with ``kind="custom"`` and are applied by the value filler, never by
#: :func:`apply_overwrite_deletions`.
OverwriteDeletion = _collections.namedtuple(
    "OverwriteDeletion",
    ("field", "ws_id", "target_value", "kind", "member_guid",
     "source_value"),
    defaults=("blank", "", None))


def _is_ref_collection_field(field) -> bool:
    """True for reference collection/sequence fields whose members are
    GUID-identified and whose removal only unlinks (never deletes)."""
    return (str(field).endswith(("RC", "RS"))
            or field == "PublishIn")


def compute_overwrite_deletions(src_props, tgt_props, ws_map=None,
                                skipped_ws=(), keep_fields=()):
    """Return the tuple of :class:`OverwriteDeletion` true Overwrite performs.

    ``src_props`` / ``tgt_props`` are the source and pre-overwrite target
    ``GetSyncableProperties`` dicts. ``ws_map`` is the run's
    source->target writing-system dict (None/empty = identity).
    ``skipped_ws`` names source writing systems the operator SKIPped.
    ``keep_fields`` names fields an interactive MergeDecision resolved
    against taking the source (KEEP_TARGET / SKIP / MERGE / EDIT_CUSTOM):
    those fields are never blanked.
    """
    if not isinstance(src_props, dict) or not isinstance(tgt_props, dict):
        return ()
    ws_map = dict(ws_map or {})
    skipped = {str(t) for t in (skipped_ws or ())}
    keep = {str(f) for f in (keep_fields or ())}
    # target WS id -> source WS ids mapped onto it
    src_by_tgt_ws = {}
    for src_ws, tgt_ws in ws_map.items():
        src_by_tgt_ws.setdefault(tgt_ws, []).append(src_ws)
    out = []
    for field in sorted(tgt_props):
        if field in keep or not str(field).isidentifier():
            continue
        tgt_val = tgt_props[field]
        src_val = src_props.get(field)
        if _is_multistring(tgt_val) and tgt_val:
            src_alts = src_val if isinstance(src_val, dict) else {}
            for tgt_ws in sorted(tgt_val):
                text = tgt_val[tgt_ws]
                if _is_empty(text):
                    continue
                if tgt_ws in skipped:
                    continue
                mapped_from = src_by_tgt_ws.get(tgt_ws, ())
                if mapped_from:
                    if any(s in skipped for s in mapped_from):
                        continue
                    if all(_is_empty(src_alts.get(s)) for s in mapped_from):
                        out.append(OverwriteDeletion(field, tgt_ws, text))
                elif ws_map and not _is_empty(src_alts.get(tgt_ws)):
                    # Source holds text in this tag but it is unmapped:
                    # that text is not being transferred, so blanking the
                    # target alternative would destroy data on both sides.
                    # (An empty/absent source alternative is the blanking
                    # case proper; an operator SKIP is guarded above.)
                    continue
                elif not ws_map and not _is_empty(src_alts.get(tgt_ws)):
                    continue
                else:
                    # Target-only alternative under the mapping (or an
                    # identity-mapped alternative the source has blanked).
                    out.append(OverwriteDeletion(field, tgt_ws, text))
            continue
        if isinstance(tgt_val, str) and not _is_empty(tgt_val):
            if field.endswith("RA"):
                # Atomic reference: blank only on an explicit empty source
                # key -- an absent key may mean "not syncable", and
                # clearing a reference on that guess severs graph edges.
                if field in src_props and _is_empty(src_val):
                    out.append(OverwriteDeletion(field, None, tgt_val))
            elif _is_empty(src_val):
                out.append(OverwriteDeletion(field, None, tgt_val))
            continue
        if isinstance(tgt_val, bool):
            # Explicit source False (or the None empty sentinel) resets a
            # True target; an absent key never blanks (see scope note).
            if tgt_val and field in src_props and (
                    src_val is False or src_val is None):
                out.append(OverwriteDeletion(
                    field, None, tgt_val, kind="reset",
                    source_value=False))
            continue
        if isinstance(tgt_val, int):
            if tgt_val != 0 and field in src_props and (
                    src_val is None
                    or (isinstance(src_val, int)
                        and not isinstance(src_val, bool)
                        and src_val == 0)):
                out.append(OverwriteDeletion(
                    field, None, tgt_val, kind="reset", source_value=0))
            continue
        if _is_ref_collection_field(field) and isinstance(
                tgt_val, (list, tuple, set, frozenset)) and tgt_val:
            # Present source key only: an explicit empty set / None
            # sentinel clears every member, a present set removes the
            # target-only members. Resolver-routed fields arrive in
            # ``keep_fields`` (FR-007) and never reach here.
            if field not in src_props:
                continue
            if src_val is None:
                src_guids = set()
            elif isinstance(src_val, (list, tuple, set, frozenset)) and all(
                    isinstance(g, str) for g in src_val):
                src_guids = {g.lower() for g in src_val}
            else:
                continue  # unidentifiable source members: never guess
            for guid in sorted({str(g) for g in tgt_val
                                if isinstance(g, str) and g}):
                if guid.lower() not in src_guids:
                    out.append(OverwriteDeletion(
                        field, None, guid, kind="member",
                        member_guid=guid))
    return tuple(out)


#: Template slot reference sequences (issue #22 owned-collection
#: reconciliation): removing a member unlinks the slot from the
#: template; the slot itself stays owned by its POS.
TEMPLATE_SLOT_FIELDS = (
    "PrefixSlotsRS", "SuffixSlotsRS", "EncliticSlotsRS",
    "ProcliticSlotsRS", "SlotsRS",
)

#: Overwrite category value -> owner class whose registered reference
#: fields (``references.REFERENCE_FIELD_MAP``) reconcile beyond the
#: resolver-routed subset. POS/template rows are not in that map.
_OVERWRITE_COLLECTION_OWNERS = {
    "entry": "LexEntry", "affixes": "LexEntry", "stems": "LexEntry",
    "sense": "LexSense", "allomorph": "MoForm",
}


def overwrite_collection_fields(category_value) -> tuple:
    """Reference-collection fields true Overwrite reconciles for a category.

    Entry/sense/allomorph rows come from the one reference-field map
    (COLLECTION/SEQUENCE cardinality only; atomic ``*RA`` blanking is
    the props decision above). POS reconciles ``InflectableFeatsRC``
    only -- its owning ``*OC``/``*OS`` collections are held (removing an
    owned child deletes it; see the scope note). Templates reconcile
    their slot reference sequences.
    """
    category_value = str(getattr(category_value, "value", category_value))
    if category_value in ("pos", "gram_categories"):
        return ("InflectableFeatsRC",)
    if category_value == "affix_templates":
        return TEMPLATE_SLOT_FIELDS
    owner = _OVERWRITE_COLLECTION_OWNERS.get(category_value)
    if owner is None:
        return ()
    if __package__:
        from . import references as _references
    else:  # pragma: no cover - script-mode import shim
        import references as _references  # type: ignore
    return tuple(
        spec.field_name
        for spec in _references.field_specs_for(owner)
        if str(getattr(spec.cardinality, "value", spec.cardinality))
        in ("collection", "sequence"))


def _member_guid(member) -> str:
    guid = getattr(member, "Guid", None)
    if guid is None:
        guid = getattr(member, "guid", None)
    return str(guid).lower() if guid else ""


def _collection_members(obj, field):
    """``[members]`` for ``field`` on ``obj``, or None when unreadable.

    None (absent attribute, non-iterable, a member with no GUID) is
    "cannot reconcile", never "empty": the caller omits the field from
    the decision and reports it, so an unreadable collection is neither
    silently cleared nor silently kept.
    """
    if obj is None:
        return None
    raw = getattr(obj, field, None)
    if raw is None and field == "InflectableFeatsRC":
        # Declared on IPartOfSpeech; invisible on a base proxy. The
        # categories seam owns the cast table.
        try:
            if __package__:
                from . import categories as _cats
            else:  # pragma: no cover
                import categories as _cats  # type: ignore
            _spelling, children = _cats._pos_owned_collection(obj, field)
            raw = children
        except Exception:  # noqa: BLE001 -- unreadable, reported by caller
            return None
    if raw is None:
        return None
    try:
        members = list(raw)
    except TypeError:
        return None
    if any(not _member_guid(m) for m in members):
        return None
    return members


def overwrite_collection_props(src_obj, tgt_obj, category_value):
    """Synthetic ``({field: guids}, {field: guids}, errors)`` for a category.

    The GUID sets feed :func:`compute_overwrite_deletions` exactly like
    props-dict ``*RC`` values, so Preview and Move decide member
    removals in the one place. A field unreadable on either side is
    omitted from both dicts (no removal decided) and named in
    ``errors`` as ``(field, reason)`` for the caller to report.
    """
    src_props, tgt_props, errors = {}, {}, []
    for field in overwrite_collection_fields(category_value):
        if not hasattr(src_obj, field) and not hasattr(tgt_obj, field) \
                and field != "InflectableFeatsRC":
            continue  # not applicable to this concrete class
        src_members = _collection_members(src_obj, field)
        tgt_members = _collection_members(tgt_obj, field)
        if src_members is None and tgt_members is None \
                and not hasattr(src_obj, field) \
                and not hasattr(tgt_obj, field):
            continue  # cast-invisible on both sides: nothing decided
        if src_members is None or tgt_members is None:
            side = "source" if src_members is None else "target"
            errors.append((field, "%s collection unreadable; "
                           "target members kept" % side))
            continue
        src_props[field] = tuple(_member_guid(m) for m in src_members)
        tgt_props[field] = tuple(_member_guid(m) for m in tgt_members)
    return src_props, tgt_props, tuple(errors)


# ============================================================================
# Issue #289 -- one merge decision for write and pane
# ============================================================================
# Before this seam the merge pane re-derived outcomes from the same props
# dicts the writer had already decided, with its own mode taxonomy and its
# own empty-value definition.  ``decide_merge_write`` is now the single
# props-level decision: ``apply_update_semantic`` applies its UPDATE writes,
# Preview/Move apply its OVERWRITE deletions, and ``merge_preview.diff_props``
# renders its writes/deletions.  The pane's display modes map onto these
# writer modes in exactly one place (``merge_preview``); in particular the
# pane's MERGE_KEEP is the SIMILAR-resolution fill-gaps semantic, NOT the
# UPDATE real-Merge semantic that updates diverged fields.  Keeping those
# two named separately is deliberate: the bare word "merge" has meant both,
# so it is rejected here rather than silently guessed.


class MergeWriteMode(str, Enum):
    """Canonical props-level write semantics (issue #289)."""

    UPDATE = "update"
    """Real Merge (#22 Part 1): source wins where non-empty and diverged;
    target-only alternatives and empty-source fields are preserved."""

    FILL_GAPS = "fill_gaps"
    """SIMILAR-resolution merge: source fills only empty target slots;
    a diverged non-empty target value wins."""

    OVERWRITE = "overwrite"
    """True Overwrite (#22 Part 2): source wins, and the decision's
    deletions blank what the source no longer holds."""

    LINK = "link"
    """Identity only: no field writes, no deletions."""

    NEW = "new"
    """Create: every non-empty source field is a write."""

    CONCAT = "concat"
    """Interactive MERGE resolution (research R4): target and source text
    are concatenated with a run separator (sequences union); a scalar pair
    falls back to TAKE_SOURCE. Named apart from UPDATE/FILL_GAPS so the
    bare word "merge" stays rejected."""


@dataclass(frozen=True)
class MergeWriteDecision:
    """The decided field writes + blankings for one props pair.

    ``writes`` is an ordered tuple of ``(field, value_to_write)`` pairs —
    for a multistring, only the alternatives being written, keyed by
    SOURCE writing-system id (the shape ``ApplySyncableProperties``
    consumes with ``ws_map``).  ``deletions`` is non-empty only under
    OVERWRITE.  Renderers must not re-derive either half.
    """

    mode: MergeWriteMode
    writes: tuple = ()
    deletions: tuple = ()

    def write_map(self) -> dict:
        """``{field: value_to_write}`` for renderers/appliers."""
        return dict(self.writes)

    def write_for(self, field, default=None):
        """The decided write for ``field``, or ``default`` if none."""
        for name, value in self.writes:
            if name == field:
                return value
        return default

    def deletions_for(self, field) -> tuple:
        """The decided blankings for ``field`` (OVERWRITE only)."""
        return tuple(d for d in self.deletions if d.field == field)


_MERGE_WRITE_MODE_ALIASES = {
    "update": MergeWriteMode.UPDATE,
    "fill_gaps": MergeWriteMode.FILL_GAPS,
    # Pane display taxonomy (merge_preview) -> writer semantics.
    "merge_keep": MergeWriteMode.FILL_GAPS,
    "overwrite": MergeWriteMode.OVERWRITE,
    "link": MergeWriteMode.LINK,
    "link_only": MergeWriteMode.LINK,
    "new": MergeWriteMode.NEW,
    "add_new": MergeWriteMode.NEW,
    "add": MergeWriteMode.NEW,
    "concat": MergeWriteMode.CONCAT,
}


def _normalize_merge_write_mode(mode) -> MergeWriteMode:
    if isinstance(mode, MergeWriteMode):
        return mode
    key = str(getattr(mode, "value", mode) or "").strip().lower()
    try:
        return _MERGE_WRITE_MODE_ALIASES[key]
    except KeyError:
        raise ValueError(
            "unknown merge write mode %r; the bare word 'merge' is "
            "ambiguous (UPDATE real Merge vs FILL_GAPS) and must be "
            "named explicitly" % (mode,)) from None


def _without_skipped_alts(value, skipped):
    """Drop operator-SKIPped source alternatives from a multistring write."""
    if not skipped or not _is_multistring(value):
        return value
    kept = {ws: text for ws, text in value.items() if ws not in skipped}
    return kept or None


def _fill_gaps_delta(src_val, tgt_val, ws_map=None, skipped=()):
    """The FILL_GAPS write for one field, or None (issue #289).

    Mirrors the SIMILAR-resolution writer's ``fill_gaps=True`` contract
    (flexicon ``_apply_props_loop``) with the canonical empty definition:
    an empty source (None / "" / whitespace / "***" / all-empty
    multistring) never writes; a multistring alternative fills only an
    empty target alternative at the mapped WS; a bool never writes (a
    stored False is a real choice); an int fills only an absent/zero
    target; anything else fills only an empty target.
    """
    if _is_empty(src_val):
        return None
    if _is_multistring(src_val):
        tgt_alts = tgt_val if isinstance(tgt_val, dict) else {}
        delta = {}
        for ws_id, text in src_val.items():
            if ws_id in skipped or _is_empty(text):
                continue
            tgt_ws = ws_map.get(ws_id, ws_id) if ws_map else ws_id
            if _is_empty(tgt_alts.get(tgt_ws)):
                delta[ws_id] = text
        return delta or None
    if isinstance(src_val, bool):
        return None
    if isinstance(src_val, int):
        return src_val if tgt_val is None or tgt_val == 0 else None
    if isinstance(src_val, (list, tuple, set, frozenset)):
        # flexicon's fill-gaps loop has no sequence shape; it skips them.
        # The pane still renders member-level union display for nested
        # collections, which are not syncable-props fields.
        return None
    if _is_empty(tgt_val) and src_val != tgt_val:
        return src_val
    return None


def _overwrite_write_delta(src_val, tgt_val, ws_map=None, skipped=()):
    """The OVERWRITE source write for one field, or None (issue #289).

    The blanking half is :func:`compute_overwrite_deletions`; this is the
    writing half the pane renders as added/replaced.  An empty source
    writes nothing here — if it blanks anything, that is a deletion row,
    never an added empty value.
    """
    if src_val == tgt_val:
        return None
    if _is_multistring(src_val):
        tgt_alts = tgt_val if isinstance(tgt_val, dict) else {}
        delta = {}
        for ws_id, text in src_val.items():
            if ws_id in skipped or _is_empty(text):
                continue
            tgt_ws = ws_map.get(ws_id, ws_id) if ws_map else ws_id
            if not _text_eq(text, tgt_alts.get(tgt_ws)):
                delta[ws_id] = text
        return delta or None
    if isinstance(src_val, dict):
        return None if _is_empty(src_val) else src_val
    if isinstance(src_val, str) and _is_empty(src_val):
        return None
    if src_val is None:
        return None
    # Explicit bool/int defaults and empty collections are deletions
    # (reset/member rows), not added values, when the target holds
    # something to clear. Against an absent/default target there is
    # nothing to blank and nothing worth writing either.
    if src_val is False or (isinstance(src_val, int)
                            and not isinstance(src_val, bool)
                            and src_val == 0):
        return None
    if isinstance(src_val, (list, tuple, set, frozenset)) and not src_val:
        return None
    return src_val


def decide_merge_write(src_props, tgt_props, mode, ws_map=None,
                       skipped_ws=(), keep_fields=(),
                       run_id="") -> MergeWriteDecision:
    """Decide the field writes + blankings for one source/target props pair.

    This is the ONE decision the writer applies and the pane renders
    (issue #289).  ``mode`` is a :class:`MergeWriteMode` (pane display
    strings ``merge_keep``/``link_only`` and ConflictMode values are
    accepted through the alias table; the ambiguous bare ``"merge"`` is
    rejected).  ``ws_map`` is the run's source->target writing-system
    mapping, ``skipped_ws`` the operator-SKIPped source tags (never
    written or blanked), and ``keep_fields`` fields an interactive
    decision resolved against taking the source (never written or
    blanked).
    """
    write_mode = _normalize_merge_write_mode(mode)
    src = src_props if isinstance(src_props, dict) else {}
    tgt = tgt_props if isinstance(tgt_props, dict) else {}
    skipped = {str(t) for t in (skipped_ws or ())}
    keep = {str(f) for f in (keep_fields or ())}

    if write_mode is MergeWriteMode.LINK:
        return MergeWriteDecision(mode=write_mode)
    if write_mode is MergeWriteMode.CONCAT:
        writes = []
        for field in sorted(src):
            if field in keep:
                continue
            try:
                value = _deterministic_merge(tgt.get(field), src[field],
                                             run_id)
            except _MergeNotEligible:
                value = src[field]  # R4 scalar fallback: TAKE_SOURCE
            writes.append((field, value))
        return MergeWriteDecision(mode=write_mode, writes=tuple(writes))
    if write_mode is MergeWriteMode.NEW:
        return MergeWriteDecision(
            mode=write_mode,
            writes=tuple(
                (field, src[field]) for field in sorted(src)
                if field not in keep and not _is_empty(src[field])),
        )
    if write_mode is MergeWriteMode.UPDATE:
        writes = []
        for field, (value, _tgt_val) in compute_merge_fillable(
                src, tgt, ws_map=ws_map).items():
            if field in keep:
                continue
            value = _without_skipped_alts(value, skipped)
            if value is not None:
                writes.append((field, value))
        return MergeWriteDecision(mode=write_mode, writes=tuple(writes))
    if write_mode is MergeWriteMode.FILL_GAPS:
        writes = []
        for field in sorted(src):
            if field in keep:
                continue
            delta = _fill_gaps_delta(
                src[field], tgt.get(field), ws_map=ws_map, skipped=skipped)
            if delta is not None:
                writes.append((field, delta))
        return MergeWriteDecision(mode=write_mode, writes=tuple(writes))
    # OVERWRITE
    writes = []
    for field in sorted(src):
        if field in keep:
            continue
        delta = _overwrite_write_delta(
            src[field], tgt.get(field), ws_map=ws_map, skipped=skipped)
        if delta is not None:
            writes.append((field, delta))
    return MergeWriteDecision(
        mode=write_mode,
        writes=tuple(writes),
        deletions=compute_overwrite_deletions(
            src, tgt, ws_map=ws_map, skipped_ws=skipped,
            keep_fields=keep),
    )


def _target_ws_handles(target):
    """``{ws_id: handle}`` for the target, active + stored-inactive."""
    handles = {}
    ops = getattr(target, "WritingSystems", None)
    for method in ("GetAll", "GetAllInStore"):
        getter = getattr(ops, method, None)
        if not callable(getter):
            continue
        try:
            for ws in getter() or ():
                wid = getattr(ws, "Id", None)
                handle = getattr(ws, "Handle", None)
                if wid and handle is not None and wid not in handles:
                    handles[wid] = handle
        except Exception:  # noqa: BLE001 -- a missing handle is reported per deletion
            _log.debug("overwrite blanking: %s enumeration failed",
                       method, exc_info=True)
    return handles


def apply_overwrite_deletions(tgt_obj, deletions, target, *,
                              dropped=None, context=None, exec_skips=None,
                              category=None, owner_kind="", owner_guid="",
                              owner_label=""):
    """Perform ``deletions`` on ``tgt_obj``; return ``(applied, failures)``.

    Every clear is verified by read-back (``Lib/verified_write``); a clear
    that raises, silently no-ops, or cannot be addressed (no target WS
    handle, no such property) is recorded on the report sink and counted
    as a failure, never as applied. The pre-overwrite residue snapshot
    (already stamped by the caller) is the undo trail for what was blanked.
    """
    if not deletions:
        return 0, 0
    if __package__:
        from .verified_write import verified_set_string, verified_setattr
    else:
        from verified_write import verified_set_string, verified_setattr  # type: ignore
    handles = _target_ws_handles(target)
    applied = failures = 0

    def _record_blanking_failure(deletion, reason):
        nonlocal failures
        failures += 1
        _log.warning("overwrite blanking: %s", reason)
        _record_conflict_failure(
            dropped, context, exec_skips, category=category,
            owner_kind=owner_kind or "Overwrite",
            owner_guid=owner_guid,
            owner_label=owner_label or owner_guid,
            field_name=deletion.field,
            item_name=(f"{deletion.field}[{deletion.ws_id}]"
                       if deletion.ws_id else deletion.field),
            reason=reason)

    for deletion in deletions:
        label = (f"{deletion.field}[{deletion.ws_id}]"
                 if deletion.ws_id else deletion.field)
        kind = getattr(deletion, "kind", "blank")
        if kind == "member":
            guid = str(getattr(deletion, "member_guid", "") or "").lower()
            coll = getattr(tgt_obj, deletion.field, None)
            if coll is None and deletion.field == "InflectableFeatsRC":
                try:
                    if __package__:
                        from . import categories as _cats
                    else:  # pragma: no cover
                        import categories as _cats  # type: ignore
                    cast = _cats._cast_lcm(tgt_obj, "IPartOfSpeech")
                    coll = getattr(cast, deletion.field, None)
                except Exception:  # noqa: BLE001 -- reported below
                    coll = None
            if coll is None:
                _record_blanking_failure(deletion, f"overwrite blanking of {label} member "
                                f"{guid} not applied: target object has "
                                f"no {deletion.field!r}")
                continue
            try:
                members = list(coll)
            except TypeError as exc:
                _record_blanking_failure(deletion, f"overwrite blanking of {label} member "
                                f"{guid} not applied: collection "
                                f"unreadable ({exc})")
                continue
            index = next((i for i, m in enumerate(members)
                          if _member_guid(m) == guid), None)
            if index is None:
                applied += 1  # already gone: idempotent re-run
                continue
            try:
                remove = getattr(coll, "Remove", None)
                if callable(remove):
                    remove(members[index])
                elif callable(getattr(coll, "RemoveAt", None)):
                    coll.RemoveAt(index)
                elif isinstance(coll, list):
                    coll.pop(index)
                else:
                    raise TypeError("collection has no Remove/RemoveAt")
                still = guid in {_member_guid(m) for m in coll}
            except Exception as exc:  # noqa: BLE001 -- recorded, not raised
                _record_blanking_failure(deletion, f"overwrite blanking of {label} member "
                                f"{guid} not applied: "
                                f"{type(exc).__name__}: {exc}")
                continue
            if still:
                _record_blanking_failure(deletion, f"overwrite blanking of {label} member "
                                f"{guid} not applied: member still "
                                f"present on read-back")
            else:
                applied += 1
            continue
        if deletion.ws_id is not None:
            handle = handles.get(deletion.ws_id)
            prop = getattr(tgt_obj, deletion.field, None)
            if handle is None:
                _record_blanking_failure(deletion, f"overwrite blanking of {label} not applied: "
                                f"no target writing-system handle for "
                                f"{deletion.ws_id!r}")
                continue
            if prop is None:
                _record_blanking_failure(deletion, f"overwrite blanking of {label} not applied: "
                                f"target object has no {deletion.field!r}")
                continue
            if not hasattr(prop, "set_String"):
                # Single-string (ITsString) field: props carry it as a
                # one-alternative {ws: text} dict, but the LCM property
                # itself is cleared by assigning None.
                ok, detail = verified_setattr(
                    tgt_obj, deletion.field, None, label=label,
                    catch=(Exception,))
            else:
                ok, detail = verified_set_string(
                    prop, handle, None, text="", label=label,
                    catch=(Exception,))
        else:
            value = (deletion.source_value if kind == "reset"
                     else None if deletion.field.endswith("RA") else "")
            if not hasattr(tgt_obj, deletion.field):
                _record_blanking_failure(deletion, f"overwrite blanking of {label} not applied: "
                                f"target object has no {deletion.field!r}")
                continue
            ok, detail = verified_setattr(
                tgt_obj, deletion.field, value, label=label,
                catch=(Exception,))
        if ok:
            applied += 1
        else:
            _record_blanking_failure(deletion, f"overwrite blanking of {label} not applied: "
                            f"{detail}")
    return applied, failures
