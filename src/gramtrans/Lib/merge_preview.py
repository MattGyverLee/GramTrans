"""Merge-Preview Diff Engine & HTML Rendering (feature 012).

Three layers, one Qt-free module:

1. **Pure diff core** -- ``diff_props`` / ``DiffSegment`` / ``FieldDiff`` /
   ``MergePreview``.  Renders the one props-level write decision from
   ``conflict.decide_merge_write`` (issue #289) across four pane modes and
   five value shapes.  No I/O; no registry.

2. **LCM props fetch + category registry** -- ``props_for`` / ``ws_role_map``.
   Pulls a comparable ``{field: value}`` dict per transfer category via
   ``GetSyncableProperties``, with direct-read fallbacks for the three
   gap categories (Slots, Phonological Features, Stem Names).  flexicon
   imports are lazy/guarded inside these functions so the pure core stays
   importable without LCM.

3. **HTML rendering + caching service** -- ``to_html`` / ``MergePreviewService``.
   Renders a computed preview using ``WsFontRegistry`` / ``WsFont`` / ``WsRole``
   from ``ws_fonts.py``.  Memoizes on the **4-tuple**
   ``(category, source_guid, target_guid, mode)`` (SC-006, A1).

HARD CONSTRAINTS
----------------
- Qt-free (SC-007): this module MUST NOT import PyQt / PySide at any level.
- py38 target: ``from __future__ import annotations`` + typing generics only.
- Decision-not-mirror (issue #289, superseding the feature-012
  mirror-not-import rule): write outcomes, the empty-value definition,
  and the entry/sense/allomorph GUID lookups come from ``conflict.py`` so
  the pane cannot disagree with the writer.  The interactive
  ``conflict._deterministic_merge`` is still NEVER imported -- it is a
  different (per-field user-resolution) semantic, not a props write mode.
- ``rtl`` is resolved at render time in ``to_html`` from ``WsFontRegistry``
  (A2), NOT stored on ``DiffSegment``.
- Cache key is the 4-tuple ``(category, source_guid, target_guid, mode)`` (A1).
- Coverage: 4 covered / 8 finder-needed / 3 gaps (A3, research.md R4).
"""

from __future__ import annotations

import html
import logging
from collections import Counter
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

# Reused from ws_fonts.py (confirmed Qt-free).
if __package__:
    from .ws_fonts import WsFont, WsFontRegistry, WsRole  # noqa: F401
    from .residue import strip_residue_props
    from .sync_props import read_syncable_props as _read_syncable_props
    from .sync_props import ws_defs as _ws_defs_incl_stored
    from .lcm_unwrap import unwrap as _shared_unwrap
    from .conflict import (
        MergeWriteMode as _MergeWriteMode,
        decide_merge_write as _decide_merge_write,
        find_target_allo_by_guid as _conflict_find_allo,
        find_target_entry_by_guid as _conflict_find_entry,
        find_target_sense_by_guid as _conflict_find_sense,
        is_empty_value as _writer_is_empty,
        unwritable_props_keys as _unwritable_props_keys,
        _obj_guid as _conflict_obj_guid,
    )
else:
    from ws_fonts import WsFont, WsFontRegistry, WsRole  # type: ignore  # noqa: F401
    from residue import strip_residue_props  # type: ignore
    from sync_props import read_syncable_props as _read_syncable_props  # type: ignore
    from sync_props import ws_defs as _ws_defs_incl_stored  # type: ignore
    from lcm_unwrap import unwrap as _shared_unwrap  # type: ignore
    from conflict import (  # type: ignore
        MergeWriteMode as _MergeWriteMode,
        decide_merge_write as _decide_merge_write,
        find_target_allo_by_guid as _conflict_find_allo,
        find_target_entry_by_guid as _conflict_find_entry,
        find_target_sense_by_guid as _conflict_find_sense,
        is_empty_value as _writer_is_empty,
        unwritable_props_keys as _unwritable_props_keys,
        _obj_guid as _conflict_obj_guid,
    )


# ============================================================================
# Segment kind
# ============================================================================


class SegmentKind(str, Enum):
    """Tag for a run of diff text (FR-001)."""

    ADDED = "added"
    UNCHANGED = "unchanged"
    REMOVED = "removed"
    NOTE = "note"


# ============================================================================
# Pure value types  (FR-001)
# ============================================================================


@dataclass(frozen=True)
class DiffSegment:
    """Atom of the diff: one run of text with a kind and optional WS role.

    ``rtl`` is NOT stored here (A2, lex-simplify cycle 1): script direction
    is resolved at render time by ``to_html`` from the ``WsFontRegistry``.
    This keeps ``diff_props`` pure against plain dicts (no registry needed).
    """

    text: str
    kind: SegmentKind
    ws_role: WsRole | None = None


@dataclass(frozen=True)
class FieldDiff:
    """One field's ordered segments plus display hints for nested children.

    ``field_name`` is the machine key (fingerprint-based join key for nested
    children; property name for entry scalars).  It drives dict-keyed diff
    pairing and is never shown directly when ``display_name`` is non-empty.

    ``display_name`` (new, spec-023): human label shown in the pane, e.g.
    ``"Allomorph 1 > Comment"``.  Empty string causes the renderer to fall
    back to ``field_name`` (preserves existing scalar rendering).

    ``sort_key`` (new, spec-023): ``(group_order, field_order)`` ordering
    hint.  Empty tuple -> alphabetical by ``field_name`` (SC-003 for scalars).
    Non-empty on ANY FieldDiff in a list causes the whole list to sort by
    ``sort_key`` (tie-break ``field_name``).

    ``indent`` (existing): nesting depth (0 = entry-level, 1 = child).

    ``group`` (new, spec-023 nesting): the child-group header this field
    belongs under, e.g. ``"Sense 1"`` / ``"Allomorph 2"``.  Empty string means
    the field renders flush-left with no header (entry-level scalars).  The
    renderer emits one bold header row per contiguous run of a non-empty
    ``group`` value, then indents that run's fields beneath it.

    ``multiline`` (new, spec-036 FR-033): the field's source value was a
    sequence (``list``/``tuple``/``set``/``frozenset``), so the renderer puts
    each entry on its own line instead of running them together.  Defaults
    ``False`` and is appended LAST on purpose: this module is on the transfer
    path, and FR-045 requires every pre-existing construction -- and every
    scalar field -- to behave and render byte-identically to before.
    """

    field_name: str
    segments: tuple[DiffSegment, ...]
    indent: int = 0
    display_name: str = ""
    sort_key: tuple = ()
    group: str = ""
    multiline: bool = False


@dataclass(frozen=True)
class MergePreview:
    """Full computed diff for one item.

    ``status`` is an opaque pass-through (011 row-status vocabulary); it is
    stored in the cached *value*, never in the cache *key*.
    ``fields`` is ALWAYS sorted alphabetically by ``field_name`` (SC-003).
    """

    status: str
    fields: tuple[FieldDiff, ...]
    notes: tuple[str, ...] = field(default_factory=tuple)


# ============================================================================
# Conflict modes (FR-002 – FR-004a, R2)
# ============================================================================

NEW = "new"
"""Every value is ``added`` (no target / create-new).  (FR-002)"""

LINK_ONLY = "link_only"
"""Target fields ``unchanged``; source-only fields get a ``note``.  (FR-003)"""

OVERWRITE = "overwrite"
"""Source wins on every differing value.  (FR-004)"""

UPDATE = "update"
"""Real Merge (ConflictMode.UPDATE, #22 Part 1): source wins where diverged
and fills empty target slots; never blanks. Distinct from MERGE_KEEP."""

MERGE_KEEP = "merge_keep"
"""Target-preserving fill-gaps: source fills only empty target slots.  (FR-004a)

This is the SIMILAR-resolution ``fill_gaps`` semantic.  It is NOT the
UPDATE real-Merge semantic (source wins where diverged) -- issue #289
keeps the two named separately in ``conflict.MergeWriteMode``.
"""

#: Pane display mode -> canonical writer mode (issue #289).  This table is
#: the one place the second taxonomy is translated; ``diff_props`` renders
#: ``conflict.decide_merge_write`` for the mapped mode and derives nothing
#: itself.
_PANE_MODE_TO_WRITE_MODE = {
    NEW: _MergeWriteMode.NEW,
    LINK_ONLY: _MergeWriteMode.LINK,
    OVERWRITE: _MergeWriteMode.OVERWRITE,
    MERGE_KEEP: _MergeWriteMode.FILL_GAPS,
    UPDATE: _MergeWriteMode.UPDATE,
}

#: ConflictMode value -> pane display mode for an in-target item (#289).
#: ADD_NEW creates a fresh copy, so it renders as NEW against no target.
_CONFLICT_MODE_TO_PANE_MODE = {
    "add_new": NEW,
    "link": LINK_ONLY,
    "update": UPDATE,
    "overwrite": OVERWRITE,
}


def pane_mode_for_conflict(conflict_mode, *, in_target=True) -> str:
    """Pane mode for a category's ConflictMode (issue #289).

    The wizard pages historically hardcoded OVERWRITE for every in-target
    item while the writer default is UPDATE (LINK for custom fields), so
    the pane promised blankings the write never performs. This is the one
    translation; SIMILAR-resolution explicit actions keep their own
    mapping in the pane widget and never pass through here."""
    if not in_target:
        return NEW
    key = str(getattr(conflict_mode, "value", conflict_mode) or "").lower()
    return _CONFLICT_MODE_TO_PANE_MODE.get(key, LINK_ONLY)


# ============================================================================
# Value-shape taxonomy (rendering shapes only; outcomes are decided in
# conflict.decide_merge_write — issue #289)
# ============================================================================

_NON_MERGEABLE_TYPES = (int, bool, type(None))
_SET_TYPES = (list, tuple, set, frozenset)


def _is_empty_ms_value(v: Any) -> bool:
    """Return True if a multistring alternative is writer-empty.

    Issue #289: this delegates to the writer's one empty definition
    (``conflict.is_empty_value``), so whitespace and the ``"***"``
    sentinel are empty here exactly as they are for the write.  The pane
    formerly recognised only ``None``/``""`` and could promise a fill or
    blanking the write never performs.
    """
    return _writer_is_empty(v)


def _is_sequence_value(v: Any) -> bool:
    """Return True for a list/tuple/set/frozenset value (spec-036 FR-033).

    Drives ``FieldDiff.multiline``.  A ``str`` is deliberately NOT a sequence
    here: a plain string is a scalar field and must keep rendering on one line
    (FR-045).
    """
    return isinstance(v, _SET_TYPES)


#: Note text for a list-valued field that has no entries (spec-036 FR-036).
#: An empty list used to render as a dropped key or a blank value, which an
#: operator cannot distinguish from "not read" -- so say it out loud.
_EMPTY_LIST_NOTE = "(none)"


def _empty_list_segments() -> list[DiffSegment]:
    """The single explicit-empty segment for a list-valued field (FR-036)."""
    return [DiffSegment(text=_EMPTY_LIST_NOTE, kind=SegmentKind.NOTE, ws_role=None)]


def _is_ms_dict(value: Any) -> bool:
    """True for a ``{ws_id: text}`` multistring dict (values str/None)."""
    return isinstance(value, dict) and all(
        v is None or isinstance(v, str) for v in value.values())


def _segments_for_decided_ms(
    src_ms: dict[str, str],
    tgt_ms: dict[str, str],
    mode: str,
    ws_role_of: Callable[[str], WsRole | None],
    *,
    write_delta: dict[str, str] | None = None,
    deletions: tuple = (),
    ws_map: dict[str, str] | None = None,
) -> list[DiffSegment]:
    """Render one multistring field from the writer decision (issue #289).

    ``write_delta`` is the decision's ``{source_ws: text}`` write for this
    field (None when the decision writes nothing here) and ``deletions``
    its OVERWRITE blankings.  This renderer derives no outcome of its
    own: an alternative is ADDED only if the decision writes it, REMOVED
    only if the decision blanks it (or replaces a diverged target
    alternative under OVERWRITE), and a source alternative the decision
    does not apply is shown as a note against the surviving target text.
    """
    write_delta = write_delta or {}
    deleted_ws = {d.ws_id for d in deletions if d.ws_id is not None}
    segs: list[DiffSegment] = []
    handled_tgt: set[str] = set()

    for src_ws in sorted(src_ms):
        src_text = src_ms[src_ws]
        tgt_ws = ws_map.get(src_ws, src_ws) if ws_map else src_ws
        tgt_text = tgt_ms.get(tgt_ws)
        if src_ws in write_delta:
            if (mode in (OVERWRITE, UPDATE) and tgt_ws in tgt_ms
                    and not _writer_is_empty(tgt_text)
                    and tgt_text != src_text):
                segs.append(DiffSegment(
                    text=f"[{tgt_ws}] {tgt_text}",
                    kind=SegmentKind.REMOVED, ws_role=ws_role_of(tgt_ws)))
            handled_tgt.add(tgt_ws)
            segs.append(DiffSegment(
                text=f"[{src_ws}] {write_delta[src_ws]}",
                kind=SegmentKind.ADDED, ws_role=ws_role_of(src_ws)))
            continue
        if tgt_ws in deleted_ws:
            handled_tgt.add(tgt_ws)
            segs.append(DiffSegment(
                text=f"[{tgt_ws}] {tgt_text}",
                kind=SegmentKind.REMOVED, ws_role=ws_role_of(tgt_ws)))
            continue
        if tgt_ws in tgt_ms:
            handled_tgt.add(tgt_ws)
            segs.append(DiffSegment(
                text=f"[{tgt_ws}] {tgt_text}",
                kind=SegmentKind.UNCHANGED, ws_role=ws_role_of(tgt_ws)))
            if src_text != tgt_text:
                # The decision does not apply this source alternative:
                # fill-gaps target wins, an operator-SKIPped/unmapped WS,
                # an empty source, or an interactive keep.  Say so rather
                # than implying a replacement.
                segs.append(DiffSegment(
                    text=f"(source [{src_ws}] not applied: {src_text!r})",
                    kind=SegmentKind.NOTE, ws_role=None))
        elif not _writer_is_empty(src_text):
            segs.append(DiffSegment(
                text=f"(source [{src_ws}] not applied: {src_text!r})",
                kind=SegmentKind.NOTE, ws_role=None))
        else:
            segs.append(DiffSegment(
                text=f"[{src_ws}] {src_text}",
                kind=SegmentKind.UNCHANGED, ws_role=ws_role_of(src_ws)))

    for tgt_ws in sorted(tgt_ms):
        if tgt_ws in handled_tgt:
            continue
        kind = (SegmentKind.REMOVED if tgt_ws in deleted_ws
                else SegmentKind.UNCHANGED)
        segs.append(DiffSegment(
            text=f"[{tgt_ws}] {tgt_ms[tgt_ws]}",
            kind=kind, ws_role=ws_role_of(tgt_ws)))
    return segs


def _segments_for_overwrite_ms(
    src_ms: dict[str, str],
    tgt_ms: dict[str, str],
    ws_role_of: Callable[[str], WsRole | None],
) -> list[DiffSegment]:
    """OVERWRITE multistring rendering, decided by conflict (issue #289)."""
    decision = _decide_merge_write(
        {"_field": src_ms}, {"_field": tgt_ms}, _MergeWriteMode.OVERWRITE)
    return _segments_for_decided_ms(
        src_ms, tgt_ms, OVERWRITE, ws_role_of,
        write_delta=decision.write_for("_field"),
        deletions=decision.deletions_for("_field"))


def _segments_for_merge_keep_ms(
    src_ms: dict[str, str],
    tgt_ms: dict[str, str],
    ws_role_of: Callable[[str], WsRole | None],
) -> list[DiffSegment]:
    """MERGE-KEEP (fill-gaps) multistring rendering, decided in conflict."""
    decision = _decide_merge_write(
        {"_field": src_ms}, {"_field": tgt_ms}, _MergeWriteMode.FILL_GAPS)
    return _segments_for_decided_ms(
        src_ms, tgt_ms, MERGE_KEEP, ws_role_of,
        write_delta=decision.write_for("_field"))


def _segments_for_value(
    src_val: Any,
    tgt_val: Any,
    mode: str,
    ws_role_of: Callable[[str], WsRole | None],
    *,
    write_delta: Any = None,
    has_write: bool = False,
    deletions: tuple = (),
    ws_map: dict[str, str] | None = None,
) -> list[DiffSegment]:
    """Render one field's decided outcome (issue #289).

    Value shapes only choose the rendering; whether anything is written
    or blanked was decided by ``conflict.decide_merge_write`` and arrives
    as ``has_write``/``write_delta``/``deletions``.  Sequences keep their
    member-level union display; a target-only member the decision
    removes (``kind="member"``) renders REMOVED.
    """
    # -- NEW: tgt is None, everything is added ---------------------------------
    if tgt_val is None and mode == NEW:
        return _added_segments(src_val, ws_role_of)

    # -- multistring dict -------------------------------------------------------
    if _is_ms_dict(src_val) or _is_ms_dict(tgt_val):
        return _segments_for_decided_ms(
            src_val if _is_ms_dict(src_val) else {},
            tgt_val if _is_ms_dict(tgt_val) else {},
            mode, ws_role_of,
            write_delta=write_delta if _is_ms_dict(write_delta) else None,
            deletions=deletions, ws_map=ws_map)

    # -- sequence: member-level display from the decision (#289) -----------
    if isinstance(src_val, _SET_TYPES) or isinstance(tgt_val, _SET_TYPES):
        src_seq = list(src_val) if src_val is not None else []
        tgt_seq = list(tgt_val) if tgt_val is not None else []
        removed = {str(getattr(d, "member_guid", "")).lower()
                   for d in deletions
                   if getattr(d, "kind", "") == "member"}
        return _segments_for_sequence(
            src_seq, tgt_seq, mode=mode, has_write=has_write,
            write_delta=write_delta, deletions=deletions,
            removed=removed)

    # -- scalar / plain str / other object --------------------------------------
    if has_write:
        segs: list[DiffSegment] = []
        if mode in (OVERWRITE, UPDATE) and tgt_val is not None and tgt_val != src_val:
            tgt_text = tgt_val if isinstance(tgt_val, str) else repr(tgt_val)
            segs.append(DiffSegment(
                text=tgt_text, kind=SegmentKind.REMOVED, ws_role=None))
            src_text = src_val if isinstance(src_val, str) else repr(src_val)
            segs.append(DiffSegment(
                text=src_text, kind=SegmentKind.ADDED, ws_role=None))
            return segs
        return _added_segments(write_delta, ws_role_of)
    if deletions:
        tgt_text = tgt_val if isinstance(tgt_val, str) else repr(tgt_val)
        return [DiffSegment(
            text=tgt_text, kind=SegmentKind.REMOVED, ws_role=None)]
    if tgt_val is not None:
        tgt_text = tgt_val if isinstance(tgt_val, str) else repr(tgt_val)
        segs = [DiffSegment(
            text=tgt_text, kind=SegmentKind.UNCHANGED, ws_role=None)]
        if src_val != tgt_val:
            src_text = src_val if isinstance(src_val, str) else repr(src_val)
            segs.append(DiffSegment(
                text=f"(source value not applied: {src_text!r})",
                kind=SegmentKind.NOTE, ws_role=None))
        return segs
    # Source-only value the decision does not write (empty source, or a
    # bool under fill-gaps): say so instead of promising an addition.
    src_text = src_val if isinstance(src_val, str) else repr(src_val)
    return [DiffSegment(
        text=f"(source value not applied: {src_text!r})",
        kind=SegmentKind.NOTE, ws_role=None)]


def _ws_dict_to_segments(
    d: dict[str, str],
    kind: SegmentKind,
    ws_role_of: Callable[[str], WsRole | None],
) -> list[DiffSegment]:
    """Convert a ``{ws_id: text}`` multistring dict into segments of the given kind."""
    return [
        DiffSegment(text=f"[{wid}] {d[wid]}", kind=kind, ws_role=ws_role_of(wid))
        for wid in sorted(d)
    ]


def _added_segments(val: Any, ws_role_of: Callable[[str], WsRole | None]) -> list[DiffSegment]:
    """Convert any value into all-added segments (NEW mode, or source-only).

    Sequence members use ``str(item)``, NOT ``repr(item)`` (FR-033/FR-034): a
    member is a language form, and ``repr`` wraps it in quotes it does not own
    and may escape an interior quote.  An apostrophe inside a form is a glottal
    stop, an ejective mark or an orthographic apostrophe -- data, never quoting.
    Non-sequence values keep ``repr`` so scalar fields stay byte-identical
    (FR-045).
    """
    if isinstance(val, dict):
        return _ws_dict_to_segments(val, SegmentKind.ADDED, ws_role_of)
    if isinstance(val, (list, tuple, set, frozenset)):
        if not val:
            return _empty_list_segments()          # FR-036
        return [DiffSegment(text=str(item), kind=SegmentKind.ADDED, ws_role=None) for item in val]
    return [DiffSegment(text=repr(val), kind=SegmentKind.ADDED, ws_role=None)]


def _segments_for_sequence(src_seq: list[Any], tgt_seq: list[Any],
                           mode: str = UPDATE, has_write: bool = False,
                           write_delta: Any = None,
                           deletions: tuple = (),
                           removed: set | None = None) -> list[DiffSegment]:
    """Member-level sequence display, decided by the writer mode
    (#289); a member named in ``removed`` renders REMOVED (issue
    #22 reference-collection reconciliation).

    - NEW / a decided write of the whole sequence (UPDATE/OVERWRITE source
      wins, CONCAT union): common unchanged, source-only added, target-only
      REMOVED under OVERWRITE (the write replaces the sequence) and
      unchanged under UPDATE (Merge never removes) -- under CONCAT the
      write delta IS the union, so target-only members are in it.
    - No decided write (LINK, FILL_GAPS -- flexicon's fill-gaps loop skips
      sequences, unwritable keys): target members unchanged, source-only
      members a not-applied note, never a promised addition.
    - A decided whole-field deletion: every target member REMOVED.
    Empty renders the explicit-empty note (FR-036)."""
    def _member(item, kind):
        return DiffSegment(text=str(item), kind=kind, ws_role=None)

    def _contains(seq, item):
        try:
            return item in set(seq)
        except TypeError:
            return item in seq

    whole_field_deleted = any(
        getattr(d, "kind", "") != "member" for d in deletions)
    if whole_field_deleted and not has_write:
        segs = [_member(item, SegmentKind.REMOVED) for item in tgt_seq]
        return segs or _empty_list_segments()
    if mode == NEW or has_write:
        written = (list(write_delta)
                   if isinstance(write_delta, _SET_TYPES) else src_seq)
        segs = []
        for item in src_seq:
            kind = (SegmentKind.UNCHANGED if _contains(tgt_seq, item)
                    else SegmentKind.ADDED)
            segs.append(_member(item, kind))
        for item in tgt_seq:
            if _contains(src_seq, item):
                continue
            if (removed and str(item).lower() in removed) or (
                    mode == OVERWRITE and not _contains(written, item)):
                segs.append(_member(item, SegmentKind.REMOVED))
            else:
                segs.append(_member(item, SegmentKind.UNCHANGED))
        return segs or _empty_list_segments()
    segs = [_member(item, SegmentKind.REMOVED
                    if removed and str(item).lower() in removed
                    else SegmentKind.UNCHANGED) for item in tgt_seq]
    for item in src_seq:
        if not _contains(tgt_seq, item):
            segs.append(DiffSegment(
                text=f"(source member not applied: {item})",
                kind=SegmentKind.NOTE, ws_role=None))
    return segs or _empty_list_segments()


# ============================================================================
# diff_props — public pure API
# ============================================================================


def diff_props(
    src_props: dict[str, Any],
    tgt_props: dict[str, Any] | None,
    mode: str,
    ws_role_of: Callable[[str], WsRole | None],
    *,
    status: str = "",
    meta: dict[str, Any] | None = None,
    ws_map: dict[str, str] | None = None,
    skipped_ws: tuple = (),
    keep_fields: tuple = (),
    decision: Any = None,
    category: str = "",
) -> MergePreview:
    """Render the writer decision for source vs target properties.

    Pure — no I/O, no Qt, no LCM.  ``ws_role_of`` maps a ws-id string to
    an optional ``WsRole`` (from ``ws_role_map``).

    ``meta`` (spec-023, optional): ``{machine_key: (display_name, sort_key,
    indent, group)}`` produced by ``_entry_scalar_meta`` (entry scalars) and
    ``_gather_entry_nested`` (nested children).  When present, stamps
    ``display_name``/``sort_key``/``indent``/``group`` onto each emitted
    ``FieldDiff`` for that key.  When ``None`` behavior is identical to today (G8).

    Issue #289: OVERWRITE/MERGE_KEEP outcomes are NOT re-derived here.
    ``decision`` may carry a precomputed ``conflict.MergeWriteDecision``;
    otherwise one is computed from the pane mode's mapped writer mode
    (``_PANE_MODE_TO_WRITE_MODE``) with the run's ``ws_map`` /
    ``skipped_ws`` / ``keep_fields`` context, and this function only
    renders it.  In particular an OVERWRITE target-only alternative the
    writer blanks renders REMOVED (it formerly rendered unchanged, which
    stopped being true when true Overwrite landed in #22 Part 2), and
    empty means the writer's empty (whitespace / ``"***"`` included).

    Guarantees (FR-002 – FR-006, as amended by #289):
    - ``tgt_props is None`` -> every field/value ``added`` (SC-001, FR-002).
    - ``LINK_ONLY`` -> target fields ``unchanged``; source-only fields ``note``.
    - ``OVERWRITE`` -> decided writes added/replaced; decided blankings
      removed; everything else unchanged (with a note where a source
      value is not applied).
    - ``MERGE_KEEP`` -> fill-gaps writes added; diverged non-empty target
      unchanged + note; target-only unchanged.
    - When any FieldDiff has non-empty sort_key, list sorted by sort_key
      (tie-break field_name); otherwise alphabetical by field_name (SC-003).
    """
    field_diffs: list[FieldDiff] = []
    notes: list[str] = []

    def _make_fd(key: str, segs: list[DiffSegment]) -> FieldDiff:
        """Build a FieldDiff, stamping meta if present.

        Meta entries are ``(display_name, sort_key, indent, group)``.

        ``multiline`` is derived here, once, from the SOURCE value's shape
        (FR-033): a sequence-valued field renders one entry per line.  Keying
        off ``src_props`` rather than the emitted segments keeps the flag a
        property of the data, not of the diff outcome -- and a target-only key
        (absent from the source) stays single-line, i.e. byte-identical to
        today, which is the conservative side of FR-045.
        """
        ml = _is_sequence_value(src_props.get(key))
        if meta and key in meta:
            dn, sk, ind, grp = meta[key]
            return FieldDiff(
                field_name=key,
                segments=tuple(segs),
                indent=ind,
                display_name=dn,
                sort_key=sk,
                group=grp,
                multiline=ml,
            )
        return FieldDiff(field_name=key, segments=tuple(segs), multiline=ml)

    def _sort_field_diffs(fds: list[FieldDiff]) -> list[FieldDiff]:
        """Sort by sort_key if any non-empty; else alphabetical."""
        if any(fd.sort_key for fd in fds):
            return sorted(fds, key=lambda fd: (fd.sort_key, fd.field_name))
        return sorted(fds, key=lambda fd: fd.field_name)

    if tgt_props is None or mode == NEW:
        # NEW: every source field is added
        for key in sorted(src_props):
            segs = _added_segments(src_props[key], ws_role_of)
            if segs:
                field_diffs.append(_make_fd(key, segs))
        field_diffs = _sort_field_diffs(field_diffs)
        return MergePreview(status=status, fields=tuple(field_diffs), notes=tuple(notes))

    if mode == LINK_ONLY:
        # Target fields unchanged; source-only fields get a note
        for key in sorted(set(tgt_props)):
            tval = tgt_props[key]
            segs = _value_to_unchanged(tval, ws_role_of)
            field_diffs.append(_make_fd(key, segs))
        for key in sorted(set(src_props) - set(tgt_props)):
            note_seg = DiffSegment(
                text=f"{key}: not transferred -- links without field update",
                kind=SegmentKind.NOTE,
                ws_role=None,
            )
            field_diffs.append(_make_fd(key, [note_seg]))
        field_diffs = _sort_field_diffs(field_diffs)
        return MergePreview(status=status, fields=tuple(field_diffs), notes=tuple(notes))

    if mode in (OVERWRITE, MERGE_KEEP, UPDATE):
        # Issue #289: render the one writer decision; derive nothing.
        if decision is None:
            # Issue #289 unwritable-key projection: keys the writer cannot
            # carry for this category (conflict.UNWRITABLE_PROPS_KEYS) are
            # kept out of the decision, so the pane never promises a write
            # Move strips (PhonemeGuids / Questions).
            decision = _decide_merge_write(
                src_props, tgt_props, _PANE_MODE_TO_WRITE_MODE[mode],
                ws_map=ws_map, skipped_ws=skipped_ws,
                keep_fields=tuple(keep_fields)
                + _unwritable_props_keys(category))
        write_map = decision.write_map()
        for key in sorted(set(src_props) | set(tgt_props)):
            src_val = src_props.get(key)
            tgt_val = tgt_props.get(key)
            if (key in src_props and key in tgt_props
                    and src_val == tgt_val
                    and key not in write_map
                    and not decision.deletions_for(key)):
                segs = _value_to_unchanged(tgt_val, ws_role_of)
            elif key not in src_props and not decision.deletions_for(key):
                # Target-only and not blanked: unchanged.  (Under
                # OVERWRITE a decided blanking falls through and renders
                # REMOVED -- the #22 Part 2 truth the pane formerly hid.)
                segs = _value_to_unchanged(tgt_val, ws_role_of)
            else:
                segs = _segments_for_value(
                    src_val, tgt_val, mode, ws_role_of,
                    write_delta=write_map.get(key),
                    has_write=key in write_map,
                    deletions=decision.deletions_for(key),
                    ws_map=ws_map)
            field_diffs.append(_make_fd(key, segs))

        field_diffs = _sort_field_diffs(field_diffs)
        return MergePreview(status=status, fields=tuple(field_diffs), notes=tuple(notes))

    # Unknown mode: fallback — treat all as added
    for key in sorted(src_props):
        segs = _added_segments(src_props[key], ws_role_of)
        field_diffs.append(_make_fd(key, segs))
    field_diffs = _sort_field_diffs(field_diffs)
    return MergePreview(status=status, fields=tuple(field_diffs), notes=tuple(notes))


def _segments_merge_keep_field(
    src_val: Any,
    tgt_val: Any,
    ws_role_of: Callable[[str], WsRole | None],
) -> list[DiffSegment]:
    """Render one MERGE-KEEP field from the fill-gaps decision (#289)."""
    decision = _decide_merge_write(
        {"_field": src_val}, {"_field": tgt_val},
        _MergeWriteMode.FILL_GAPS)
    write_map = decision.write_map()
    return _segments_for_value(
        src_val, tgt_val, MERGE_KEEP, ws_role_of,
        write_delta=write_map.get("_field"),
        has_write="_field" in write_map)


def _value_to_unchanged(val: Any, ws_role_of: Callable[[str], WsRole | None]) -> list[DiffSegment]:
    """Render an existing value as all-unchanged segments.

    The LINK-only / target-only sibling of ``_added_segments``: same
    ``str(item)`` rule for sequence members (FR-033, FR-034) and the same
    explicit-empty note (FR-036); non-sequence values keep ``repr`` (FR-045).
    """
    if isinstance(val, dict):
        return _ws_dict_to_segments(val, SegmentKind.UNCHANGED, ws_role_of)
    if isinstance(val, (list, tuple, set, frozenset)):
        if not val:
            return _empty_list_segments()          # FR-036
        return [
            DiffSegment(text=str(item), kind=SegmentKind.UNCHANGED, ws_role=None) for item in val
        ]
    return [DiffSegment(text=repr(val), kind=SegmentKind.UNCHANGED, ws_role=None)]


# ============================================================================
# HTML rendering  (FR-010, SC-004)
# ============================================================================

# Diff colours + render scale.  MUTABLE ON PURPOSE: the Qt theme layer
# (``Lib/ui/theme.py``) pushes the active scheme in here via
# :func:`set_diff_theme` so the pane's HTML matches the rest of the interface in
# both light and dark mode.  This module stays Qt-free (SC-007) -- it never
# reaches back for a palette, it only accepts one.
#
# Defaults are the LIGHT scheme, chosen for >= 6:1 contrast on white (the old
# fixed values -- #1a7f1a / #cc0000 / #888888 -- were tuned for neither theme,
# and #888888 note text on white sat at 3.5:1, below AA for body copy).
DIFF_PALETTE: dict[str, str] = {
    "added": "#0a6b22",
    "removed": "#a8000f",
    "note": "#4e545b",
    "divider": "#b4bac2",
}
#: Multiplier applied to absolute ``pt`` font sizes and ``px`` indents in the
#: rendered HTML, so the +/- interface text buttons also move the preview pane.
DIFF_SCALE: float = 1.0


def set_diff_theme(colors: dict[str, str] | None = None,
                   scale: float | None = None) -> None:
    """Set the diff colours and/or render scale used by :func:`to_html`.

    Called by the Qt theme layer on every theme / text-size change.  Unknown
    keys in `colors` are ignored so a newer theme cannot break an older
    renderer; `scale` is clamped to a sane range.  Both arguments are optional
    -- pass only what changed.
    """
    if colors:
        for key in DIFF_PALETTE:
            value = colors.get(key)
            if value:
                DIFF_PALETTE[key] = str(value)
    if scale is not None:
        global DIFF_SCALE
        DIFF_SCALE = max(0.5, min(4.0, float(scale)))


def _kind_style(kind: SegmentKind) -> str:
    """Inline CSS for a segment kind, read from the live palette."""
    if kind == SegmentKind.ADDED:
        return f"color:{DIFF_PALETTE['added']};"
    if kind == SegmentKind.REMOVED:
        return f"color:{DIFF_PALETTE['removed']};text-decoration:line-through;"
    if kind == SegmentKind.NOTE:
        return f"color:{DIFF_PALETTE['note']};font-style:italic;"
    return ""


def _scaled_px(base: float) -> int:
    """Scale a layout pixel value by :data:`DIFF_SCALE` (>= 0 preserved)."""
    return int(round(base * DIFF_SCALE))


def _fallback_label(field_name: str) -> str:
    """Human label for a FieldDiff that carries no ``display_name``.

    Nested-child machine keys look like ``"sense\\x1f<token>\\x1fGloss"``; the
    ``\\x1f`` separators render as tofu boxes if shown raw.  Strip to the final
    field segment (``"Gloss"``) so a missing meta entry never leaks a key.
    """
    if "\x1f" in field_name:
        return field_name.split("\x1f")[-1] or field_name
    return field_name


def _fallback_group(field_name: str) -> str:
    """Group header for a machine-keyed FieldDiff lacking a ``group`` (e.g. a
    target-only child with no meta): the kind segment, title-cased."""
    if "\x1f" in field_name:
        kind = field_name.split("\x1f", 1)[0]
        return kind.capitalize() if kind else ""
    return ""


def to_html(preview: MergePreview, registry: WsFontRegistry) -> str:
    """Render a ``MergePreview`` to escaped, colorized, font-aware HTML.

    Guarantees (FR-010, SC-004):
    - 100% of text is HTML-escaped.
    - added green; removed red + strike-through; note gray italic.
    - Each value span uses the registry's font-family + point-size for its role.
    - ``dir="rtl"`` where the role's ``WsFont.rtl`` is True (A2 -- resolved here,
      NOT stored on DiffSegment).
    - Indentation reflects ``FieldDiff.indent``; field names bold.
    - A segment with ``ws_role is None`` renders in the default font (chrome).
    """
    parts: list[str] = ["<div class='merge-preview'>"]

    current_group: str | None = None
    for fd in preview.fields:
        # Emit a bold header row when entering a new non-empty child group.
        # Fields are already sorted by sort_key, so a group's members are
        # contiguous and groups only ever advance (never revisited).
        # Fallbacks fire ONLY when a field carries no meta at all (no
        # display_name): a machine-keyed field with an *explicit* empty group
        # (e.g. the lexeme form's promoted Morph Type) must stay header-less.
        has_meta = bool(fd.display_name)
        group = fd.group if has_meta else (fd.group or _fallback_group(fd.field_name))
        if group != current_group:
            current_group = group
            if group:
                # Divider + bold header visually separates each child section
                # (Sense 1, Allomorph 2, …) so adjacent groups don't blur.
                parts.append(
                    f"<div style='margin-top:{_scaled_px(8)}px;"
                    f"margin-bottom:{_scaled_px(2)}px;padding-top:{_scaled_px(4)}px;"
                    f"border-top:1px solid {DIFF_PALETTE['divider']};'>"
                    f"<b>{html.escape(group)}</b></div>"
                )
        indent_px = _scaled_px(fd.indent * 16)
        label = fd.display_name or _fallback_label(fd.field_name)
        parts.append(
            f"<div style='margin-left:{indent_px}px;margin-bottom:{_scaled_px(4)}px;'>"
            f"<b>{html.escape(label)}</b>: "
        )
        parts.append(_render_field_body(fd.segments, registry, multiline=fd.multiline))
        parts.append("</div>")

    if preview.notes:
        parts.append("<div class='preview-notes'>")
        for note in preview.notes:
            parts.append(
                f"<div style='color:{DIFF_PALETTE['note']};font-style:italic;'>"
                f"{html.escape(note)}</div>"
            )
        parts.append("</div>")

    parts.append("</div>")
    return "".join(parts)


# Writing-system tag rendered as a small grey subscript before its value, e.g.
# "[etu] fém" -> a grey subscript "etu" then "fém".  Shown ONCE per WS run.
# 0.75em (not 0.7) because the tag has to stay legible for readers who have
# already scaled the interface up; it is relative, so it tracks the base size.
def _ws_code_style() -> str:
    return f"color:{DIFF_PALETTE['note']};font-size:0.75em;vertical-align:sub;"


def _arrow_html() -> str:
    """Replacement arrow between a struck-through old value and its new value."""
    return f"<span style='color:{DIFF_PALETTE['note']};'> → </span>"


def _split_ws_prefix(text: str) -> tuple[str, str]:
    """Split a leading ``"[ws] "`` tag off a segment's text.

    Returns ``(ws_id, value)``; ``("", text)`` when there is no tag.  The tag
    is baked into segment text by the multistring builders; the renderer pulls
    it back out so the code can be shown as a subscript (and de-duplicated).
    """
    if text.startswith("[") and "] " in text:
        close = text.index("] ")
        wid = text[1:close]
        if "[" not in wid:  # guard against a value that itself contains "] "
            return wid, text[close + 2:]
    return "", text


def _ws_code_html(wid: str) -> str:
    return f"<sub style='{_ws_code_style()}'>{html.escape(wid)}</sub> "


def _value_span(value: str, kind: SegmentKind, ws_role: "WsRole | None",
                registry: WsFontRegistry) -> str:
    """Render one value (WS tag already stripped) as a colorized, font-aware span."""
    kind_style = _kind_style(kind)
    font: WsFont | None = registry.font_for(ws_role)
    font_style = ""
    dir_attr = ""
    if font is not None:
        # The WS point size is absolute (it comes from FLEx), so the interface
        # text-size setting has to be multiplied in here or the preview pane
        # would be the one pane that ignores the A+/A- buttons.
        size_pt = round(font.size_pt * DIFF_SCALE, 1)
        font_style = f"font-family:'{html.escape(font.font_name)}';font-size:{size_pt}pt;"
        if font.rtl:
            dir_attr = " dir='rtl'"
    style = kind_style + font_style
    escaped = html.escape(value)
    if style or dir_attr:
        return f"<span style='{style}'{dir_attr}>{escaped}</span>"
    return f"<span>{escaped}</span>"


def _render_field_body(segments: tuple, registry: WsFontRegistry,
                       *, multiline: bool = False) -> str:
    """Render a field's segments, showing each WS code once and collapsing a
    removed+added pair into a single ``old → new`` replacement.

    - A ``[ws]`` tag is rendered as a grey subscript, emitted only when the WS
      changes (so a replacement shows one code, not two).
    - A ``REMOVED`` segment immediately followed by an ``ADDED`` segment with the
      same WS renders as ``old`` (struck) → ``new`` (green).
    - ``multiline`` (spec-036 FR-033): the field's value was a sequence, so each
      entry gets its own line -- a slot with a dozen affixes has to be scannable,
      and run-together entries are unreadable when the entries themselves contain
      spaces.  The line is a bare block element: NO bullet, dash, comma or other
      punctuation is introduced, because anything added here would be
      indistinguishable from the language data (FR-034).  A collapsed
      ``old -> new`` replacement stays on ONE line, so a replacement is never
      split in half.

    ``multiline`` is keyword-only and defaults ``False`` so every pre-036 call
    site renders byte-identically (FR-045).
    """
    out: list[str] = []
    last_wid: str | None = None
    i = 0
    n = len(segments)
    lines: list[str] = []      # finished entry lines; used only when multiline

    def _emit_ws(wid: str) -> None:
        nonlocal last_wid
        if wid and wid != last_wid:
            # The double-space spacer separates WS runs sharing ONE line; with
            # one entry per line the line break already does that job.
            if out and not multiline:  # gap between distinct WS runs
                out.append("<span>&#160;&#160;</span>")
            out.append(_ws_code_html(wid))
            last_wid = wid
        elif not wid:
            last_wid = None

    def _end_line() -> None:
        """Close the current entry when one entry per line is in force."""
        if multiline and out:
            lines.append("<div>" + "".join(out) + "</div>")
            out.clear()

    while i < n:
        seg = segments[i]
        wid, val = _split_ws_prefix(seg.text)
        nxt = segments[i + 1] if i + 1 < n else None
        if seg.kind == SegmentKind.REMOVED and nxt is not None and nxt.kind == SegmentKind.ADDED:
            wid2, val2 = _split_ws_prefix(nxt.text)
            if wid2 == wid:
                _emit_ws(wid)
                out.append(_value_span(val, SegmentKind.REMOVED, seg.ws_role, registry))
                out.append(_arrow_html())
                out.append(_value_span(val2, SegmentKind.ADDED, nxt.ws_role, registry))
                i += 2
                _end_line()
                continue
        _emit_ws(wid)
        out.append(_value_span(val, seg.kind, seg.ws_role, registry))
        i += 1
        _end_line()

    if multiline:
        _end_line()          # no-op unless the loop left a partial entry
        return "".join(lines)
    return "".join(out)


# ============================================================================
# WS role classification  (FR-009, R5)
# ============================================================================


def ws_role_map(project: Any) -> dict[str, WsRole]:
    """Classify each ws-id in the project as VERNACULAR / IPA / ANALYSIS.

    Every accessor is guarded; a missing or edge ws does not crash.
    Reuses the ``"fonipa" in wid.split("-")`` heuristic from ``ws_fonts.py``
    (R5).  Returns an empty dict if the project is None or exposes no
    writing-system surface.

    The returned dict is used to build a ``ws_role_of`` callable:
    ``role_map.get`` can be passed directly (returns None for unknown ids).
    """
    result: dict[str, WsRole] = {}
    if project is None:
        return result

    try:
        ws_ops = getattr(project, "WritingSystems", None)
        if ws_ops is None:
            return result

        # Vernacular list
        try:
            vern_ws = _safe_call(ws_ops, "GetVernacular") or []
            vern_ids = set()
            for ws in vern_ws:
                wid = _safe_ws_id(ws)
                if wid:
                    vern_ids.add(wid.lower())
        except Exception:
            vern_ids = set()

        # All writing systems
        try:
            all_ws = _safe_call(ws_ops, "GetAll") or []
        except Exception:
            all_ws = []

        for ws in all_ws:
            try:
                wid = _safe_ws_id(ws)
                if not wid:
                    continue
                wid_lower = wid.lower()
                if "fonipa" in wid_lower.split("-"):
                    result[wid] = WsRole.IPA
                elif wid_lower in vern_ids:
                    result[wid] = WsRole.VERNACULAR
                else:
                    result[wid] = WsRole.ANALYSIS
            except Exception as _exc:
                logging.debug("ws_role_map: skipping unreadable ws %r: %s", ws, _exc)
                continue

    except Exception as _exc:
        logging.debug("ws_role_map: no writing-system surface on project: %s", _exc)

    return result


def _safe_call(obj: Any, method: str, *args: Any) -> Any:
    """Call obj.method(*args) returning None on any failure."""
    fn = getattr(obj, method, None)
    if fn is None:
        return None
    try:
        return fn(*args)
    except Exception:
        return None


def _safe_ws_id(ws: Any) -> str:
    """Extract ws id string from a ws object."""
    if ws is None:
        return ""
    for attr in ("Id", "id"):
        val = getattr(ws, attr, None)
        if val:
            return str(val)
    return ""


# ============================================================================
# Per-category props table  (FR-007, data-model.md)
# ============================================================================
# Coverage: 4 fully covered / 8 finder-needed (net-new) / 3 gaps (direct-read)
# (A3, research.md R4)
#
# Covered finders delegate to conflict.py (4 covered, issue #289):
#   _find_target_pos_by_guid, _find_target_entry_by_guid,
#   _find_target_sense_by_guid, _find_target_allo_by_guid
#
# Net-new finders (8, T023/T024): implemented below.
# Gap categories (3, T026): direct-read fallback paths.


def _unwrap(obj: Any) -> Any:
    """Unwrap flexicon wrapper objects (see lcm_unwrap.unwrap)."""
    return _shared_unwrap(obj)


def _guid_eq(a: str, b: str) -> bool:
    return a.lower() == b.lower()


def _obj_guid(obj: Any) -> str:
    """Extract GUID string from an LCM object; returns '' on failure.

    Issue #289: delegates to ``conflict._obj_guid`` -- one GUID reader
    for the shared entry/sense/allomorph lookups.
    """
    return _conflict_obj_guid(obj)


# ---- Covered finders (reuse conflict._OW_OPS pattern) ----------------------


def _find_target_pos_by_guid(target: Any, guid: str) -> Any:
    """#284: thin delegate to `categories._resolve_target_pos` (identity
    only when called without `src_pos`/`source_handle`).

    T106: `_PROPS_TABLE["pos"]` is called once per SIDE -- source handle
    with `source_guid`, target handle with `target_guid` -- so neither is a
    cross-project lookup. The natural-key kwargs stay omitted on purpose.
    """
    try:
        if __package__:
            from . import categories as _categories
        else:
            import categories as _categories  # type: ignore
    except ImportError:  # pragma: no cover -- categories.py is always present
        return None
    # Explicit None kwargs (T094 pin): per-side GUID, so the natural key
    # must stay inert. Omitting the keywords would look like a pre-T094
    # two-positional call site.
    found = _categories._resolve_target_pos(
        target, guid, src_pos=None, source_handle=None)
    return _unwrap(found) if found is not None else None


def _find_target_entry_by_guid(target: Any, guid: str) -> Any:
    """Locate a LexEntry in target by GUID (shared lookup, issue #289)."""
    return _conflict_find_entry(target, guid)


def _find_target_sense_by_guid(target: Any, guid: str, owner_entry_guid: str = "") -> Any:
    """Locate a Sense by GUID (shared lookup, issue #289).

    Scoped to the owner entry when given; the unscoped whole-lexicon
    scan is preserved for pane rows that carry no owner GUID.  Conflict
    collection's stricter owner-required contract lives in
    ``conflict._find_target_sense_by_guid``.
    """
    return _conflict_find_sense(target, guid, owner_entry_guid)


def _find_target_allo_by_guid(target: Any, guid: str, owner_entry_guid: str = "") -> Any:
    """Locate an Allomorph by GUID (shared lookup, issue #289)."""
    return _conflict_find_allo(target, guid, owner_entry_guid)


# ---- Net-new finders (8 finder-needed categories, T023/T024) ---------------
# NOTE: these finders do NOT yet exist in conflict._OW_OPS; they are net-new.


def _find_target_phoneme_by_guid(target: Any, guid: str) -> Any:
    """T023 — locate a Phoneme in target by GUID."""
    for p in target.Phonemes.GetAll():
        if _guid_eq(_obj_guid(p), guid):
            return _unwrap(p)
    return None


def _find_target_natural_class_by_guid(target: Any, guid: str) -> Any:
    """T023 — locate a NaturalClass in target by GUID."""
    for nc in target.NaturalClasses.GetAll():
        if _guid_eq(_obj_guid(nc), guid):
            return _unwrap(nc)
    return None


def _find_target_environment_by_guid(target: Any, guid: str) -> Any:
    """T023 — locate an Environment in target by GUID.

    Accessor confirmed: ``Environments`` (GrammarCategory.PH_ENVIRONMENT).
    """
    for env in target.Environments.GetAll():
        if _guid_eq(_obj_guid(env), guid):
            return _unwrap(env)
    return None


def _find_target_phon_rule_by_guid(target: Any, guid: str) -> Any:
    """T023 — locate a PhonologicalRule in target by GUID.

    Accessor confirmed: ``PhonRules`` (GrammarCategory.PHONOLOGICAL_RULES).
    """
    for pr in target.PhonRules.GetAll():
        if _guid_eq(_obj_guid(pr), guid):
            return _unwrap(pr)
    return None


def _find_target_stratum_by_guid(target: Any, guid: str) -> Any:
    """T023 — locate a Stratum in target by GUID.

    Accessor confirmed: ``Strata`` (GrammarCategory.STRATA).
    """
    for st in target.Strata.GetAll():
        if _guid_eq(_obj_guid(st), guid):
            return _unwrap(st)
    return None


def _find_target_gram_cat_by_guid(target: Any, guid: str) -> Any:
    """T023 / #284 — GrammaticalCategory is `IPartOfSpeech` under ``POS``.

    Same question as `_find_target_pos_by_guid`, so the same seam answers it
    (`categories._resolve_target_pos`). Accessor is ``POS``, NOT ``GramCat``
    (`IFsFeatStrucType`); the transfer path creates/enumerates
    `IPartOfSpeech`, and a different subsystem would blank every
    GRAM_CATEGORIES edit-copy pane. Identity-only (no natural-key kwargs)
    for the same per-side T106 reason as `"pos"`.
    """
    return _find_target_pos_by_guid(target, guid)


def _find_target_variant_type_by_guid(target: Any, guid: str) -> Any:
    """Locate a variant-entry type in target by GUID.

    MCP-confirmed accessor: ``handle.Cache.LangProject.LexDbOA.VariantEntryTypesOA``
    (ICmPossibilityList).  GramTrans categories.py uses the same path via
    ``_walk_possibilities_via_lexdb(target, "VariantEntryTypesOA")``.
    There is no ``project.VariantTypes`` or ``project.Variants`` accessor;
    the variant-type list lives under LexDbOA, not under a top-level ops attr.
    Reuses ``categories._walk_possibilities_via_lexdb`` (the same defensive
    ``Cache.LangProject.LexDbOA.<accessor>`` resolve + recursive walk GramTrans
    already uses for variant/complex-form types) rather than re-walking here.
    """
    try:
        if __package__:
            from .categories import _walk_possibilities_via_lexdb  # lazy; Qt-free
        else:
            from categories import _walk_possibilities_via_lexdb  # type: ignore
        for node in _walk_possibilities_via_lexdb(target, "VariantEntryTypesOA"):
            if _guid_eq(_obj_guid(node), guid):
                return _unwrap(node)
    except Exception:
        pass
    return None


def _find_target_inflection_feature_by_guid(target: Any, guid: str) -> Any:
    """Locate an IFsClosedFeature (inflection feature) in target by GUID.

    DEFECT FIX (spec 017): previously called InflectionClassGetAll() which
    returns IMoInflClass objects (inflection CLASSES), not IFsClosedFeature
    objects (inflection FEATURES).  The correct accessor is FeatureGetAll(),
    consistent with inflection_features_enumerate_source in categories.py.

    categories.py:inflection_features_enumerate_source uses FeatureGetAll();
    merge-preview must use the same iterator or the GUID lookup always misses.
    """
    try:
        for feat in target.InflectionFeatures.FeatureGetAll():
            if _guid_eq(_obj_guid(feat), guid):
                return _unwrap(feat)
    except Exception:
        pass
    return None


def _find_target_template_by_guid(target: Any, guid: str, owner_pos_guid: str) -> Any:
    # T106: UNREACHABLE TODAY. `_PROPS_TABLE["template"]` carries `is_gap=True`,
    # and `props_for` returns from its gap branch before it ever dispatches to a
    # `finder_fn` -- so this function, and the source-side owner lookup inside
    # it, cannot run. It is left in place rather than swept because a sweep
    # would be unverifiable: no test reaches it except through an injected
    # fake. Recorded here so a later reader does not "fix" a path that never
    # runs, or delete it without noticing the dispatch shape its fake pins.
    """T024 — two-level owner-required finder for affix templates (R4a).

    The ONLY finder requiring a mandatory owner argument.  Locates the
    owner POS by GUID first, then scans its ``AffixTemplatesOS``.
    """
    owner_pos = _find_target_pos_by_guid(target, owner_pos_guid)
    if owner_pos is None:
        return None
    try:
        for tmpl in owner_pos.AffixTemplatesOS:
            if _guid_eq(_obj_guid(tmpl), guid):
                return _unwrap(tmpl)
    except Exception:
        pass
    return None


# ---- Direct-read fallbacks for gap categories (T026) -----------------------


def _lcm_read_errors() -> tuple[type[BaseException], ...]:
    """Exception classes a direct LCM attribute read may legitimately raise.

    pythonnet surfaces .NET/COM failures as ``System.Exception`` subclasses
    (which derive from Python's ``Exception``); ordinary Python read failures
    are ``AttributeError`` / ``TypeError`` / ``ValueError`` / ``LookupError``.
    Programming errors (``NameError``, ``ImportError``, ...) are deliberately
    NOT included so they propagate instead of being masked (issue #7 item 1).
    ``System`` is imported lazily: it is unavailable without a CLR.
    """
    errs: tuple[type[BaseException], ...] = (
        AttributeError, TypeError, ValueError, LookupError,
    )
    try:
        from System import Exception as _NetException  # type: ignore
        errs = errs + (_NetException,)
    except Exception:  # noqa: BLE001 -- no CLR (unit tests / no pythonnet)
        pass
    return errs


def _direct_read_gap(
    obj: Any,
    include_optional_bool: bool = False,
    ws_defs: list[tuple[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Read Name / Abbreviation / Description from a gap-category object.

    Returns ``{field: {ws_id: text}}`` shape (FR-008), or None on hard failure.
    Optional slot bool (``IMoAffixSlot.Optional``) is included when
    ``include_optional_bool=True``.  ``ws_defs`` (from ``_ws_defs(handle)``) is
    forwarded to ``_ms_to_dict`` so multistrings are read via the reliable
    ``get_String(ws_handle)`` path rather than ``GetStringFromIndex`` (which
    returns a ``(tss, ws_handle)`` tuple that the old code mis-parsed).
    """
    if obj is None:
        return None
    result: dict[str, Any] = {}
    try:
        for field_name in ("Name", "Abbreviation", "Description"):
            prop = getattr(obj, field_name, None)
            if prop is None:
                continue
            ws_dict = _ms_to_dict(prop, ws_defs)
            if ws_dict:
                result[field_name] = ws_dict

        if include_optional_bool:
            opt_val = getattr(obj, "Optional", None)
            if opt_val is not None:
                result["Optional"] = bool(opt_val)

    except _lcm_read_errors() as _exc:
        logging.debug("_direct_read_gap: hard failure reading gap object %r: %s", obj, _exc)
        return None

    return result if result else None


def _ws_defs(handle: Any) -> list[tuple[str, Any]]:
    """Return ``[(ws_id, ws_handle), …]`` for the project, or ``[]`` on failure.

    Keys each alternative by ``ws.Id`` using ``ws.Handle``, including
    stored-but-inactive writing systems (issue #305: Preview must show the
    alternative a mapped Move will carry).  Computed once per gather/read
    and threaded into ``_ms_to_dict`` so multistrings resolve correctly.
    """
    out: list[tuple[str, Any]] = []
    try:
        ws_ops = getattr(handle, "WritingSystems", None)
        if ws_ops is None:
            return out
        for ws in _ws_defs_incl_stored(ws_ops, include_stored_inactive=True):
            wid = _safe_ws_id(ws)
            wh = getattr(ws, "Handle", None)
            if wid and wh is not None:
                out.append((wid, wh))
    except Exception as _exc:
        logging.debug("_ws_defs: could not enumerate writing systems: %s", _exc)
    return out


# ---- Per-category ops table (T022, module-level injectable) -----------------

# Each entry: (ops_attr, finder_fn, needs_owner, is_gap)
# ops_attr: attribute name on the project handle (flexicon project accessor).
# finder_fn: callable(target, guid[, owner_guid]) -> obj | None
# needs_owner: True when the finder is owner-scoped. Sense/allomorph take
#   ``owner_entry_guid`` as OPTIONAL (falls back to a global scan, O(N*M) on
#   large projects); template/slot owners are mandatory but those are gap
#   categories read via ``_find_gap_object`` (the finder_fn is not used).
# is_gap: True for Slots / PhonologicalFeatures / StemNames (direct-read fallback).
#
# Accessor names flagged "confirm" in data-model.md are CONFIRMED from the
# GrammarCategory enum in models.py and the prompt's confirmed accessors:
#   Environments -> .Environments  (PH_ENVIRONMENT, confirmed)
#   PhonRules    -> .PhonRules     (PHONOLOGICAL_RULES, confirmed)
#   Strata       -> .Strata        (STRATA, confirmed)
#   GramCat      -> .GramCat       (GRAM_CATEGORIES, confirmed)

_PROPS_TABLE: dict[str, tuple[Any, ...]] = {
    # (ops_attr, finder_fn, needs_owner, is_gap)
    # T106 + #284: identity-only via the one seam (no natural-key kwargs).
    # `props_for` is called once per side -- source handle with `source_guid`,
    # target handle with `target_guid` -- so neither is a cross-project
    # lookup, and the target GUID is one Preview already resolved (including
    # via a T091 natural-key reuse, where `_plan_natural_key_match` records
    # the DESTINATION object's own GUID).
    "pos": ("POS", _find_target_pos_by_guid, False, False),
    "entry": ("LexEntry", _find_target_entry_by_guid, False, False),
    "sense": ("Senses", _find_target_sense_by_guid, True, False),
    "allomorph": ("Allomorphs", _find_target_allo_by_guid, True, False),
    # Finder-needed categories (T023) — net-new finders, NOT in conflict._OW_OPS
    "phoneme": ("Phonemes", _find_target_phoneme_by_guid, False, False),
    "natural_class": ("NaturalClasses", _find_target_natural_class_by_guid, False, False),
    "environment": ("Environments", _find_target_environment_by_guid, False, False),
    "phon_rule": ("PhonRules", _find_target_phon_rule_by_guid, False, False),
    "stratum": ("Strata", _find_target_stratum_by_guid, False, False),
    # T106 + #284: same one-seam identity lookup as "pos" above.
    "gram_cat": ("GramCat", _find_target_gram_cat_by_guid, False, False),
    "inflection_feature": (
        "InflectionFeatures",
        _find_target_inflection_feature_by_guid,
        False,
        False,
    ),
    # Two-level owner-POS-dependent finder (T024) — GAP: no GetSyncableProperties.
    # IMoInflAffixTemplate exposes Name + Description only; direct-read via _find_gap_object.
    "template": (None, _find_target_template_by_guid, True, True),
    # Gap categories — direct-read fallback (T026)
    "slot": (None, None, True, True),
    "phon_feature": (None, None, False, True),
    "stem_name": (None, None, False, True),
    # variant_type: gap direct-read.  ICmPossibility/ILexEntryType exposes
    # Name + Abbreviation + Description (all IMultiUnicode/IMultiString).
    # ReverseName/ReverseAbbr exist only on ILexEntryInflType (subtype);
    # _direct_read_gap reads Name/Abbreviation/Description which covers both.
    # Accessor confirmed via categories.py: LexDbOA.VariantEntryTypesOA walk.
    "variant_type": (None, _find_target_variant_type_by_guid, False, True),
}


# Maps GrammarCategory.value (enum-value form the wizard emits) to the singular
# ops-key form used by _PROPS_TABLE. Values NOT in this map are assumed to already
# BE table keys (pos/entry/sense/allomorph pass through as identity). Values mapped
# to None have no standalone per-item preview (crew-validated: msa is an entry
# sub-object; inflection_classes/exception_features/variant_types/complex_form_types/
# adhoc_compound_rules/semantic_domains/custom_fields/writing_systems_check have no
# per-item diff path). None-mapped values return None gracefully (intended blank pane),
# which is now EXPLICIT rather than an accidental table-miss fallthrough.
_CATEGORY_VALUE_TO_KEY: dict[str, "str | None"] = {
    "affixes": "entry",
    "stems": "entry",
    "phonemes": "phoneme",
    "natural_classes": "natural_class",
    "phonological_rules": "phon_rule",
    "inflection_features": "inflection_feature",
    "slots": "slot",
    "affix_templates": "template",
    "gram_categories": "gram_cat",
    "strata": "stratum",
    "ph_environment": "environment",
    "phonological_features": "phon_feature",
    "stem_names": "stem_name",
    # variant_types: gap direct-read (ICmPossibility / ILexEntryType; Name +
    # Abbreviation + Description are all IMultiUnicode/IMultiString — the gap
    # direct-read path already handles these via _direct_read_gap).
    "variant_types": "variant_type",
    # Feature 032 (US1): four previously-blank categories now resolve to a
    # dedicated reader (see _DEDICATED_READERS). Identity keys — they are their
    # own reader key, dispatched in props_for BEFORE the ops table.
    "texts": "texts",
    "writing_systems_check": "writing_systems_check",
    "complex_form_types": "complex_form_types",
    "adhoc_compound_rules": "adhoc_compound_rules",
    # Feature 032 follow-up: custom fields now render their definition via a
    # dedicated reader (synthetic cf:<owner>:<name> id). Was None (blank pane).
    "custom_fields": "custom_fields",
    # explicit None — no standalone per-item preview:
    "msa": None,
    "inflection_classes": None,
    "exception_features": None,
    "feature_struct_types": None,
    "pos_inflectable_feats": None,
    "phon_feat_types": None,
    "semantic_domains": None,
}


def _resolve_category_key(category: str) -> "str | None":
    """Translate a GrammarCategory.value to its _PROPS_TABLE key.

    - Value present in _CATEGORY_VALUE_TO_KEY -> mapped key (may be None:
      the category has no standalone per-item preview).
    - Value absent from the map -> assumed already a table key (identity);
      pos/entry/sense/allomorph and the singular finder keys pass through.
    """
    if category in _CATEGORY_VALUE_TO_KEY:
        return _CATEGORY_VALUE_TO_KEY[category]
    return category


# ============================================================================
# props_for — LCM props fetch (FR-007, FR-008, T025 injectable seam)
# ============================================================================


#: ``meta_out`` key carrying a props read failure. ``meta_out`` values are
#: normally ``(display_name, sort_key, indent, group)`` tuples keyed by
#: field name; this key cannot collide with a field name, and
#: ``MergePreviewService.preview_for`` lifts it out of the meta map into
#: ``MergePreview.notes`` (rendered by ``to_html``) instead of passing it
#: to ``diff_props``. Without it, a failed read returned ``None`` and the
#: diff rendered as a blind overwrite / all-added preview with the
#: failure only in the log.
_READ_ERROR_META_KEY = "__read_error__"


def _report_props_read_failure(meta_out, what, category, guid, exc):
    """Log + ``meta_out`` note for one ``props_for`` read failure.

    The note is the sink: ``preview_for`` surfaces it in the preview
    pane, so a target that could not be read is never presented as an
    empty target about to be overwritten. Control flow is unchanged --
    the caller still returns ``None`` (or the partial props it has).
    """
    logging.warning(
        "props_for: %s failed for category=%r guid=%r: %s: %s",
        what, category, guid, type(exc).__name__, exc,
    )
    if meta_out is not None:
        meta_out[_READ_ERROR_META_KEY] = (
            f"Could not read {what} for {category} {guid} "
            f"({type(exc).__name__}: {exc}) -- this preview is "
            "incomplete; missing fields must not be treated as empty "
            "or unchanged."
        )


def object_for(handle: Any, category: str, guid: str,
               owner_guid: str = "") -> Any:
    """The object ``props_for`` would read, or None (issue #22).

    Preview's overwrite-blanking rows need the objects themselves for
    the shapes props dicts do not carry (reference collections,
    template slot sequences, custom-field values); this reuses the
    same finder/gap table so the object located is the one whose
    props Preview diffed. Never raises.
    """
    resolved = _resolve_category_key(category)
    if resolved is None:
        return None
    entry = _PROPS_TABLE.get(resolved)
    if entry is None:
        return None
    _ops_attr, finder_fn, needs_owner, is_gap = entry
    try:
        if is_gap:
            return _find_gap_object(handle, resolved, guid, owner_guid)
        if needs_owner and owner_guid:
            found = finder_fn(handle, guid, owner_guid)
            if found is not None:
                return found
            # Owner GUID may be source-side (destination reused under a
            # different identity); the object's own GUID still locates it.
            return finder_fn(handle, guid)
        return finder_fn(handle, guid)
    except Exception:  # noqa: BLE001 -- caller renders a REPORT row
        return None


def props_for(
    handle: Any,
    category: str,
    guid: str,
    *,
    index: dict[str, Any] | None = None,
    owner_guid: str = "",
    ops_table: dict[str, tuple[Any, ...]] | None = None,
    meta_out: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Return a comparable ``{field: value}`` dict for an object of any category.

    ``handle`` is the flexicon project handle for the project containing the
    object.  ``category`` is the category key string (mirrors
    ``GrammarCategory.value`` style, e.g. ``"pos"``, ``"entry"``, ``"slot"``).

    The ``ops_table`` parameter is an injection seam (R6a, B5) for testing
    without LCM: pass a fake table to drive the covered-category path headlessly.
    When ``None``, the module-level ``_PROPS_TABLE`` is used.

    ``meta_out`` (spec-023, optional): if supplied and category resolves to
    ``"entry"``, ordering/label meta ``{key: (display_name, sort_key, indent,
    group)}`` is written into this dict in-place — covering both the entry
    scalars (FieldWorks order, via ``_entry_scalar_meta``) and the nested
    children (via ``_gather_entry_nested``) — so the caller can pass it to
    ``diff_props(meta=...)``. A read failure additionally writes a
    ``_READ_ERROR_META_KEY`` note into it (see
    ``_report_props_read_failure``); callers must surface that note
    rather than diffing the ``None`` return as an empty side.

    Guarantees (FR-007, FR-008, SC-005):
    - Covered category: returns ``GetSyncableProperties(obj)`` dict; builds the
      GUID index once and reuses it.
    - Template category: uses ``owner_guid`` (owning POS GUID) for the two-level finder.
    - Gap category (slot / phon_feature / stem_name / variant_type): direct-read
      ``{field: {ws_id: text}}`` shape; ``None`` + note on hard failure (never raises).
    - Never raises to the caller.
    """
    table = ops_table if ops_table is not None else _PROPS_TABLE
    resolved = _resolve_category_key(category)
    if resolved is None:
        return None

    # -- Dedicated readers (feature 032, US1) ---------------------------------
    # Four previously-blank categories have no GetSyncableProperties path: Text
    # (IStText baseline), Writing System (identity/role), Complex Form Type
    # (ILexEntryType possibility), and Ad hoc/Compound rule (morpheme refs).
    # Each resolves via a dedicated reader returning a plain props dict; the
    # whole read is wrapped so a cast/attribute failure degrades to whatever
    # label-level content the reader already gathered, never a blank pane or a
    # raise (FR-011). Checked BEFORE the ops table so these keys need no
    # (ops_attr, finder, …) tuple.
    reader = _DEDICATED_READERS.get(resolved)
    if reader is not None:
        try:
            raw = reader(handle, guid, owner_guid)
        except Exception as _exc:
            _report_props_read_failure(
                meta_out, "dedicated reader", resolved, guid, _exc)
            return None
        if raw is None:
            return None
        filtered = _filter_props(raw)
        if meta_out is not None:
            meta_out.update(_grammar_scalar_meta(list(filtered.keys())))
        return filtered

    entry = table.get(resolved)
    if entry is None:
        return None

    ops_attr, finder_fn, needs_owner, is_gap = entry

    # -- Inflection features: features + their symbolic values ----------------
    # Dedicated path: the item is an IFsClosedFeature or IFsSymFeatVal, whose
    # Name/Abbreviation/Description (and a feature's Values) GetSyncableProperties
    # does not read (it targets inflection *classes*).
    if resolved == "inflection_feature":
        try:
            obj = _find_inflection_feature_or_value(handle, guid)
            raw = _read_inflection_feature(obj, _ws_defs(handle))
            if raw is None:
                return None
            filtered = _filter_props(raw)
            if meta_out is not None:
                meta_out.update(_grammar_scalar_meta(list(filtered.keys())))
            return filtered
        except Exception as _exc:
            _report_props_read_failure(
                meta_out, "inflection-feature read", resolved, guid, _exc)
            return None

    # -- Gap category: direct-read fallback -----------------------------------
    if is_gap:
        include_bool = resolved == "slot"
        try:
            obj = _find_gap_object(handle, resolved, guid, owner_guid)
            raw = _direct_read_gap(obj, include_optional_bool=include_bool, ws_defs=_ws_defs(handle))
            if raw is None:
                return None
            # Feature 032 (US2): enrich thin gap categories beyond the label
            # fields. Each enricher is graceful (FR-011): a failed cast/read
            # leaves `raw` at label level rather than raising or blanking.
            if resolved == "phon_feature":
                _enrich_phon_feature(obj, raw)
            elif resolved == "slot":
                _enrich_slot(obj, raw)
            # R-b + R-c filtering applied after direct-read; custom fields not
            # applicable to gap categories (no GetAllFields equivalent).
            filtered = _filter_props(raw)
            if meta_out is not None:
                meta_out.update(_grammar_scalar_meta(list(filtered.keys())))
            return filtered
        except Exception as _exc:
            _report_props_read_failure(
                meta_out, "gap direct-read", resolved, guid, _exc)
            return None

    # -- Covered / finder-needed categories via GetSyncableProperties ---------
    try:
        # Template is a gap category (handled above), so only the optional-owner
        # sense/allomorph finders reach here.
        if needs_owner:
            obj = finder_fn(handle, guid, owner_guid) if owner_guid else finder_fn(handle, guid)
        else:
            obj = finder_fn(handle, guid)

        if obj is None:
            return None

        # GetSyncableProperties is on the ops accessor, not the object itself.
        # Resolve the ops wrapper from the handle.
        ops = _get_ops(handle, ops_attr, resolved)
        if ops is None:
            return None

        raw = _read_syncable_props(ops, obj)  # #305: incl. stored-inactive
        if raw is None:
            return None

        # Natural class: GetSyncableProperties returns members as bare-GUID
        # "PhonemeGuids" (dropped by the key filter).  Resolve them (and any
        # feature-based constraints) to human labels the pane can show.
        if resolved == "natural_class":
            _enrich_natural_class(obj, raw)

        # Phoneme: GetSyncableProperties returns "Features" as a list of
        # {"FeatureGuid":…, "ValueGuid":…} specs (feature/value GUIDs that
        # ApplySyncableProperties rewires against the target feature system).
        # "Features" does NOT end in "Guid", so the R-c key filter keeps it and
        # the pane would render raw GUID dicts.  Resolve to human labels.
        if resolved == "phoneme":
            _enrich_phoneme(obj, raw)

        # Phonological rule (feature 032, US2): GetSyncableProperties returns
        # only Name/Description; surface a bounded structural summary
        # (contexts / RHS / direction / order) so same-named rules are
        # distinguishable (FR-006).
        if resolved == "phon_rule":
            _enrich_phon_rule(obj, raw)

        # R-a: append custom fields (never replaces standard fields; exception-safe)
        _append_custom_fields(handle, obj, resolved, raw)

        # R-b + R-c: suppress empty fields and exclude bookkeeping keys.
        # Custom-field keys always pass R-c (_is_excluded_key never matches
        # "CustomField.*" / "Sense.*" / "Allomorph.*" / "Example.*" prefixes).
        filtered = _filter_props(raw)

        # spec-023: nested gather for entry category (affixes + stems).
        # Child machine keys (fingerprint-derived, contain \x1f) never collide
        # with scalar property names.
        if resolved == "entry" and meta_out is not None:
            # Stamp FieldWorks ordering + labels onto the entry-level scalars
            # (standard props + custom fields) already in `filtered`.
            meta_out.update(_entry_scalar_meta(list(filtered.keys())))
            try:
                child_notes: list[str] = []
                child_props, child_meta = _gather_entry_nested(handle, obj, child_notes)
                filtered.update(child_props)
                meta_out.update(child_meta)
                if child_notes:
                    for cn in child_notes:
                        logging.debug("_gather_entry_nested note: %s", cn)
            except Exception as _ne:
                _report_props_read_failure(
                    meta_out, "nested entry gather", resolved, guid, _ne)
        elif meta_out is not None:
            # Non-entry grammar object: Name/Abbreviation/Description-first order.
            meta_out.update(_grammar_scalar_meta(list(filtered.keys())))
        return filtered
    except Exception as _exc:
        _report_props_read_failure(
            meta_out, "GetSyncableProperties", resolved, guid, _exc)
        return None


def _get_ops(handle: Any, ops_attr: str | None, category: str) -> Any:
    """Resolve the operations wrapper from the project handle."""
    if ops_attr is None:
        return None
    return getattr(handle, ops_attr, None)


def _phon_feature_system(handle: Any) -> Any:
    """Resolve the project's phonological feature system (IFsFeatureSystem).

    Owned by ``LangProject.PhFeatureSystemOA``. Cast the LangProject to
    ``ILangProject`` (guarded — absent in headless fakes) so the owned-attribute
    access resolves; returns None on any failure.
    """
    try:
        lp = handle.Cache.LangProject
    except Exception:
        return None
    try:
        from SIL.LCModel import ILangProject  # lazy; absent in headless tests
        lp = ILangProject(lp)
    except Exception:
        pass
    return getattr(lp, "PhFeatureSystemOA", None)


def _find_gap_object(handle: Any, category: str, guid: str, owner_guid: str) -> Any:
    """Attempt to locate a gap-category object by GUID using duck-typed traversal."""
    # For duck-typed fakes in tests, try direct GUID lookup on a dict-like handle
    if hasattr(handle, "get_gap_object"):
        return handle.get_gap_object(category, guid)
    # Template: locate via owner POS then AffixTemplatesOS (T024 gap path)
    if category == "template":
        try:
            # T106: `owner_guid` is the owning category's SOURCE GUID -- it
            # reaches here from `SkeletonPosNode.pos_guid`, which
            # `selection.py` enumerates from the SOURCE project (the same value
            # is TESTED AGAINST the target's GUID set one line away, which is
            # what proves it is not a target GUID). Post-T091 this lookup
            # therefore misses whenever the destination reused the category
            # under a different identity.
            #
            # IT IS NOT ROUTED THROUGH THE NATURAL KEY, deliberately. There is
            # no source handle at this call site -- `props_for(handle, ...)`
            # takes ONE side, and the natural key needs the source handle for
            # its writing-system scope, so passing `src_pos` alone would buy
            # nothing and merely LOOK fixed. Threading a second handle through
            # the public `props_for` signature is not worth it here, because
            # the miss is already harmless: the fallback below scans every
            # category for the template BY ITS OWN GUID, and a template lives
            # under exactly one category, so the object is still found. The
            # cost is a wider scan, not a wrong answer.
            #
            # THE FALLBACK IS LOAD-BEARING, not belt-and-braces. Deleting it as
            # "dead" would convert this into a real blank-pane defect. Pinned by
            # `test_038_t106_target_pos_finder_provenance.py`.
            owner_pos = _find_target_pos_by_guid(handle, owner_guid) if owner_guid else None
            if owner_pos is None:
                # Fallback: scan all POS
                for pos in handle.POS.GetAll(recursive=True):
                    for tmpl in getattr(pos, "AffixTemplatesOS", ()):
                        if _guid_eq(_obj_guid(tmpl), guid):
                            return _unwrap(tmpl)
            else:
                for tmpl in getattr(owner_pos, "AffixTemplatesOS", ()):
                    if _guid_eq(_obj_guid(tmpl), guid):
                        return _unwrap(tmpl)
        except Exception:
            pass
        return None
    # For real LCM: traverse appropriate collection
    if category == "slot":
        # Slots are owned by templates within a POS; owner_guid is template or POS GUID
        try:
            for pos in handle.POS.GetAll(recursive=True):
                for tmpl in getattr(pos, "AffixTemplatesOS", ()):
                    for slot_attr in ("PrefixSlotsRS", "SuffixSlotsRS"):
                        for sl in getattr(tmpl, slot_attr, ()):
                            if _guid_eq(_obj_guid(sl), guid):
                                return _unwrap(sl)
        except Exception:
            pass
        return None
    if category == "phon_feature":
        # PhonologicalFeatures: IFsClosedFeature owned by the phonological
        # feature system, LangProject.PhFeatureSystemOA.FeaturesOC. The older
        # PhonologicalFeatureSystem / FeatureSystem handle attributes do not
        # exist on the flexicon project handle (feature 032: live-verified the
        # GUID enumerated by project.PhonFeatures.GetAll matches
        # PhFeatureSystemOA.FeaturesOC), so resolve the system via the LCM cache
        # with a guarded ILangProject cast; the old attributes stay as fallbacks.
        try:
            fs = getattr(handle, "PhonologicalFeatureSystem", None) or getattr(
                handle, "FeatureSystem", None
            )
            if fs is None:
                fs = _phon_feature_system(handle)
            if fs is None:
                return None
            for feat in getattr(fs, "FeaturesOC", ()):
                if _guid_eq(_obj_guid(feat), guid):
                    return _unwrap(feat)
        except Exception:
            pass
        return None
    if category == "stem_name":
        try:
            for pos in handle.POS.GetAll(recursive=True):
                for sn in getattr(pos, "StemNamesOC", ()):
                    if _guid_eq(_obj_guid(sn), guid):
                        return _unwrap(sn)
        except Exception:
            pass
        return None
    if category == "variant_type":
        # Delegate to the dedicated finder (uses Cache.LangProject.LexDbOA path)
        return _find_target_variant_type_by_guid(handle, guid)
    return None


# ============================================================================
# R-c: User-editable field filter — system/bookkeeping key exclusion
# ============================================================================
# Justification per key (or pattern):
#  - Keys ending "Guid" (FeaturesGuid, PhonemeGuids, StratumGuid, etc.):
#    internal object-reference handles — not user-editable text.
#  - "Hvo", "Guid": raw database identity values — not user-facing.
#  - "DateCreated", "DateModified", and any key containing "DateModified":
#    system timestamps maintained by LCM.
#  - "HomographNumber": auto-assigned homograph disambiguator — not user-edited.
#  - "DoNotPublishInRC", "DoNotShowMainEntryInRC": publishing flags —
#    bookkeeping, not displayable content.
#  - "ImportResidue": raw import artifact string — not user-edited content.
#  - "Direction": for phonological rules this is an internal enum int
#    (0/1/2) with no user-meaningful label in the diff pane; excluded.
#    (If a future category exposes Direction as a user string, revisit here.)

_EXCLUDED_KEYS_EXACT: frozenset[str] = frozenset(
    {
        "Hvo",
        "Guid",
        "DateCreated",
        "DateModified",
        "HomographNumber",
        "DoNotPublishInRC",
        "DoNotShowMainEntryInRC",
        "ImportResidue",
        "Direction",
    }
)


def _is_excluded_key(key: str) -> bool:
    """Return True if the field key is a system/bookkeeping key (R-c)."""
    if key in _EXCLUDED_KEYS_EXACT:
        return True
    # Pattern: any key ending in "Guid" (covers FeaturesGuid, PhonemeGuids,
    # StratumGuid, etc.) — these are internal object-reference handles.
    if key.endswith("Guid") or key.endswith("Guids"):
        return True
    # Pattern: any key containing "DateModified" (timestamp variants)
    if "DateModified" in key:
        return True
    return False


# R-a normalization: custom-field values may arrive as raw COM string carriers.
#
# The installed flexicon build's ``CustomFieldOperations.GetValue`` returns a
# live ``ITsString`` COM object for String-type custom fields (contrary to its
# docstring, which claims a plain ``str``). Storing that object raw makes the
# diff pane render Python's default repr, e.g.
# ``<SIL.LCModel.Core.KernelInterfaces.ITsString object at 0x...>``, instead of
# the field text. Standard fields don't hit this because they flow through
# flexicon's ``GetSyncableProperties`` (already text-normalized).
def _coerce_cf_value(value: Any) -> Any:
    """Normalize a raw ``GetValue`` result to a comparable/displayable value.

    - ``ITsString`` single-string carriers -> ``.Text`` (may be None/empty).
    - Multi-string carriers -> best analysis alternative text.
    - ``str``/``int``/``float``/``bool``/``list``/``tuple``/``dict`` -> unchanged
      (already normalized by flexicon for Integer/Reference/MultiString fields).

    Never raises; unrecognized objects pass through untouched.
    """
    if value is None or isinstance(value, (str, int, float, bool, list, tuple, dict)):
        return value
    try:
        # ITsString exposes .Text directly (empty ITsString -> None/"").
        if hasattr(value, "Text"):
            t = value.Text
            return None if t == "***" else t
        # Multi-string carrier fallback: reduce to the best analysis alternative.
        best = getattr(value, "BestAnalysisAlternative", None)
        if best is not None:
            t = getattr(best, "Text", None)
            # "***" is FLEx's empty-alternative sentinel -> treat as no value so
            # _is_empty_value/_filter_props suppress it instead of displaying it.
            return None if t == "***" else t
    except Exception as _e:
        logging.debug("_coerce_cf_value: could not normalize %r: %s", type(value), _e)
    return value


# R-b: Empty-value suppression helpers
def _is_empty_value(v: Any) -> bool:
    """Return True if ``v`` is writer-empty for display suppression.

    Issue #289: the empty definition itself is the writer's
    (``conflict.is_empty_value`` -- None, whitespace, and the ``"***"``
    sentinel included), so suppression cannot disagree with the write
    decision.  The one display exception is sequences: an empty list
    field must still render its explicit ``(none)`` note (spec-036
    FR-036) instead of being suppressed as writer-empty.
    """
    if isinstance(v, (list, tuple, set, frozenset)):
        return False
    return _writer_is_empty(v)


def _filter_props(props: dict[str, Any]) -> dict[str, Any]:
    """Apply R-b (suppress empty) and R-c (exclude bookkeeping) to a props dict.

    Custom fields always pass R-c; R-b suppression still applies to them.
    """
    return {
        k: v
        for k, v in props.items()
        if not _is_excluded_key(k) and not _is_empty_value(v)
    }


# ============================================================================
# R-a: Custom-field extraction
# ============================================================================
# Namespacing scheme:
#   - Object-level custom fields (e.g. LexEntry): key = "CustomField.<FieldName>"
#     (prefixed to avoid collisions with standard props such as "Name").
#   - Child-object custom fields (an entry's senses / allomorphs / examples) are
#     NOT flattened here; _gather_entry_nested emits them as nested child fields
#     keyed on their owning sense/allomorph token, so each renders last within
#     its own section (FLEx convention).
# Custom fields always pass R-c (user-editable by definition); R-b still applies.

# Maps category key -> owner_class string for GetAllFields
_CUSTOM_FIELD_OWNER_CLASS: dict[str, str] = {
    "entry": "LexEntry",
    "sense": "LexSense",
    "allomorph": "MoForm",
    "phoneme": "PhPhoneme",
    "natural_class": "PhNaturalClass",
    "environment": "PhEnvironment",
    "phon_rule": "PhRegularRule",
    "gram_cat": "FsFeatStrucType",
    "inflection_feature": "FsClosedFeature",
    "pos": "PartOfSpeech",
}


def _read_custom_fields(handle: Any, obj: Any, owner_class: str, prefix: str) -> dict[str, Any]:
    """Read custom fields for one object, returning namespaced dict entries.

    Never raises — all exceptions are caught and logged at DEBUG.
    """
    result: dict[str, Any] = {}
    try:
        if __package__:
            from .custom_values import read_for_display
        else:  # pragma: no cover
            from custom_values import read_for_display  # type: ignore
        cf_ops = getattr(handle, "CustomFields", None)
        if cf_ops is None:
            return result
        fields_iter = cf_ops.GetAllFields(owner_class)
        if fields_iter is None:
            return result
        for item in fields_iter:
            try:
                # GetAllFields may return (flid, field_name) tuples or just names
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    _flid, field_name = item[0], item[1]
                else:
                    _flid, field_name = None, str(item)
                # Issue #306: text by field id -- `GetValue` finds no MoForm
                # field on a concrete allomorph and shows a multistring in one
                # writing system only. It still serves the other types.
                value = (read_for_display(handle, obj, _flid)
                         if _flid else NotImplemented)
                if value is NotImplemented:
                    value = cf_ops.GetValue(obj, field_name)
                value = _coerce_cf_value(value)
                if not _is_empty_value(value):
                    result[prefix + field_name] = value
            except Exception as _e:
                logging.debug("_read_custom_fields: skipping field %r: %s", item, _e)
    except Exception as _exc:
        logging.debug(
            "_read_custom_fields: failed reading custom fields for %r/%r: %s",
            owner_class, obj, _exc
        )
    return result


# ============================================================================
# spec-023: Nested entry gather
# ============================================================================
# KeyMeta = (display_name: str, sort_key: tuple, indent: int, group: str)
# Returned in the meta dict alongside props so diff_props can stamp FieldDiffs.
#
# sort_key = ((kind_rank, ordinal), field_order).  Kind rank orders the whole
# preview top-to-bottom, mirroring FieldWorks' LexEntry "detail/Normal" layout
# (fieldworks/DistFiles/Language Explorer/Configuration/Parts/LexEntry.fwlayout):
#   entry scalars (0) -> Senses (1) -> AlternateForms/allomorphs (2).
# Grammatical info (MSA) is NOT a separate rank: FLEx shows it inside each
# sense (LexSense.fwlayout MsaCombo), so it is emitted as a sense field
# (field_order after Definition) and nests under its own sense.
# ============================================================================

_KIND_RANK: dict[str, int] = {"entry": 0, "sense": 1, "allomorph": 2}


# Entry-level scalar ordering + labels, mirroring the FieldWorks LexEntry
# "detail/Normal" layout part order (LexEntry.fwlayout:5).  Only the fields
# GetSyncableProperties actually emits for a LexEntry are listed; the rest of
# the FLEx layout (dialect labels, complex forms, pronunciations, etymologies)
# is not part of the transfer payload.
_ENTRY_SCALAR_ORDER: dict[str, int] = {
    "LexemeForm": 0,
    "CitationForm": 1,
    "Comment": 2,
    "LiteralMeaning": 3,
    "Bibliography": 4,
}
_ENTRY_SCALAR_LABELS: dict[str, str] = {
    "LexemeForm": "Lexeme Form",
    "CitationForm": "Citation Form",
    "Comment": "Note",  # FLEx labels the entry-level Comment field "Note"
    "LiteralMeaning": "Literal Meaning",
    "Bibliography": "Bibliography",
}
_ENTRY_SCALAR_UNKNOWN_ORDER = 80  # standard-but-unlisted scalar: after known
_CUSTOM_FIELD_ORDER = 90          # object-level custom fields: after standard


def _entry_scalar_meta(keys: list[str]) -> dict[str, Any]:
    """Build ``{key: (display_name, sort_key, indent, group)}`` for entry scalars.

    Covers standard entry properties (ordered per FieldWorks) and object-level
    custom fields.  Custom fields sort last, matching FLEx's placement of the
    custom-field block after the standard entry fields.  Nested-child keys
    (which contain the ``\\x1f`` unit separator) are skipped —
    ``_gather_entry_nested`` owns those, including *child* custom fields, which
    now nest last within their own sense/allomorph section.  All scalars use
    kind_rank 0 so they sort before any nested child group.
    """
    meta: dict[str, Any] = {}
    for key in keys:
        if "\x1f" in key:
            continue  # nested-child machine key — handled by _gather_entry_nested
        # Object-level custom field: CustomField.<f>
        if key.startswith("CustomField."):
            fname = key[len("CustomField."):]
            meta[key] = (fname, ((0, 0), _CUSTOM_FIELD_ORDER), 0, "")
            continue
        # Standard entry scalar
        order = _ENTRY_SCALAR_ORDER.get(key, _ENTRY_SCALAR_UNKNOWN_ORDER)
        label = _ENTRY_SCALAR_LABELS.get(key, key)
        meta[key] = (label, ((0, 0), order), 0, "")
    return meta


# Generic display order for non-entry grammar objects (POS, phonemes, natural
# classes, inflection features, environments, …).  Name -> Abbreviation ->
# Description first (FLEx's own field order for a possibility-like item), then
# derived member/feature/value lists, then everything else alphabetically.
_GRAMMAR_FIELD_ORDER: dict[str, int] = {
    "Name": 0,
    "Abbreviation": 1,
    "Description": 2,
    "Members": 3,
    "Features": 4,
    "Values": 5,
    # Feature 032: new/enriched category fields, kept adjacent to Name so the
    # defining content leads the pane (FLEx-like order). Truncation indicators
    # sort just after the field they qualify.
    "Title": 0,          # Text: title is its Name-equivalent
    "Code": 6,           # Writing System
    "Kind": 7,           # Writing System
    "Rank": 8,           # Writing System
    "MapsTo": 9,         # Writing System
    "Type": 10,          # Phon Feature / Complex Form Type
    "ReverseName": 11,   # Complex Form Type
    "ReverseAbbr": 12,   # Complex Form Type
    "Structure": 13,     # Phonological Rule
    "Affixes": 14,       # Slot
    "ReferencedElements": 15,  # Ad hoc / Compound rule
    "Baseline": 16,      # Text baseline excerpt
    "Truncated": 17,     # bounded-excerpt / bounded-list indicator
    # Custom field definition fields (feature 032 follow-up): Name leads (order
    # 0 above), then Owner class, then Type/WritingSystem/List.
    "Owner": 3,          # Custom field owner class (Entry/Sense/Example/Allomorph)
    "WritingSystem": 11, # Custom field WsSelector label
    "List": 12,          # Custom field possibility-list name
}
_GRAMMAR_FIELD_UNKNOWN_ORDER = 50


def _grammar_scalar_meta(keys: list[str]) -> dict[str, Any]:
    """Ordering meta for a non-entry grammar object's flat fields.

    Name/Abbreviation/Description lead (so a field with an abbreviation or
    description always shows in FLEx order), followed by derived
    Members/Features/Values, custom fields, then any remaining fields
    alphabetically (tie-broken by ``field_name`` in ``diff_props``).
    """
    meta: dict[str, Any] = {}
    for key in keys:
        if "\x1f" in key:
            continue
        if key.startswith("CustomField."):
            fname = key[len("CustomField."):]
            meta[key] = (fname, ((0, 0), _CUSTOM_FIELD_ORDER), 0, "")
            continue
        order = _GRAMMAR_FIELD_ORDER.get(key, _GRAMMAR_FIELD_UNKNOWN_ORDER)
        meta[key] = (key, ((0, 0), order), 0, "")
    return meta


# ============================================================================
# Object enrichment: natural-class members/features, inflection-feature values
# ============================================================================
# These read reference/owning collections that GetSyncableProperties either
# omits (feature-based NC features), returns as bare GUIDs the filter drops
# (segment-based NC PhonemeGuids), or resolves against the wrong object type
# (inflection features vs. inflection classes).  All reads are duck-typed and
# guarded so headless fakes and edge objects never raise.


def _class_name(obj: Any) -> str:
    """ClassName via the ICmObject ladder, "" when unreadable (#947-#979
    ratchet): a live wrapper may hide the static ``ClassName``, and a raw
    read silently rendered the object as the wrong subclass."""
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
            return ""
        if isinstance(name, str) and name:
            return name
    return ""


def _lcm_cast(obj: Any, iface_name: str) -> Any:
    """Best-effort cast of an LCM object to an interface by name.

    Returns ``obj`` unchanged when SIL.LCModel is unavailable (headless tests)
    or the cast fails, so duck-typed fakes keep working.
    """
    if obj is None:
        return obj
    try:
        import SIL.LCModel as _lcm  # lazy; absent in headless test env

        iface = getattr(_lcm, iface_name, None)
        if iface is not None:
            return iface(obj)
    except Exception:
        pass
    return obj


def _short_guid(obj: Any) -> str:
    """Return an 8-char GUID prefix for a last-resort label."""
    g = _obj_guid(obj)
    return g[:8] if g else "?"


def _phoneme_label(ph: Any) -> str:
    """Grapheme label for a phoneme.

    A phoneme's grapheme lives in its (vernacular) ``Name``; the analysis
    alternative is frequently empty, which is why reading only the best
    *analysis* string yields a bare GUID for graphemes like ``bh``/``ny``.
    Order: vernacular Name -> analysis Name -> first code representation ->
    short GUID.
    """
    name = getattr(ph, "Name", None)
    if isinstance(name, dict):  # duck-typed fake
        val = next(iter(name.values()), "")
        if val:
            return str(val)
    for alt in ("BestVernacularAlternative", "BestAnalysisAlternative"):
        try:
            best = getattr(name, alt, None)
            txt = getattr(best, "Text", None) if best is not None else None
            if txt and txt != "***":
                return txt
        except Exception:
            pass
    try:
        for code in getattr(ph, "CodesOS", None) or []:
            rep = getattr(code, "Representation", None)
            for alt in ("BestVernacularAlternative", "BestAnalysisAlternative"):
                best = getattr(rep, alt, None)
                txt = getattr(best, "Text", None) if best is not None else None
                if txt and txt != "***":
                    return txt
    except Exception:
        pass
    return _short_guid(ph)


def _natural_class_members(nc: Any) -> list[str]:
    """Ordered grapheme labels of a segment-based natural class's phonemes."""
    out: list[str] = []
    seg_nc = _lcm_cast(nc, "IPhNCSegments")
    try:
        for ph in getattr(seg_nc, "SegmentsRC", None) or []:
            out.append(_phoneme_label(_lcm_cast(ph, "IPhPhoneme")))
    except Exception as _e:
        logging.debug("_natural_class_members: read failed: %s", _e)
    return out


def _natural_class_features(nc: Any) -> list[str]:
    """Feature-spec labels for a feature-based natural class (IPhNCFeatures).

    Returns ``["feature:value", …]`` (or bare feature names when the value is
    unreadable).  Empty for segment-based classes or on any read failure.
    """
    out: list[str] = []
    feat_nc = _lcm_cast(nc, "IPhNCFeatures")
    fs = getattr(feat_nc, "FeaturesOA", None)
    if fs is None:
        return out
    try:
        for spec in getattr(fs, "FeatureSpecsOC", None) or []:
            label = _closed_value_label(spec)
            if label:
                out.append(label)
    except Exception as _e:
        logging.debug("_natural_class_features: read failed: %s", _e)
    return out


def _enrich_natural_class(nc: Any, raw: dict[str, Any]) -> None:
    """Replace the dropped ``PhonemeGuids`` with resolved Members / Features.

    Mutates ``raw`` in place: removes the raw-GUID key and adds a human
    ``Members`` list (segment-based) and/or ``Features`` list (feature-based).
    """
    raw.pop("PhonemeGuids", None)
    try:
        members = _natural_class_members(nc)
        if members:
            raw["Members"] = members
    except Exception as _e:  # pragma: no cover — defensive
        logging.debug("_enrich_natural_class: members failed: %s", _e)
    try:
        features = _natural_class_features(nc)
        if features:
            raw["Features"] = features
    except Exception as _e:  # pragma: no cover — defensive
        logging.debug("_enrich_natural_class: features failed: %s", _e)


_MAX_FS_LABEL_DEPTH = 8  # guard against pathological / cyclic nesting


def _feature_defn_label(feat: Any) -> str:
    """Abbreviation (else Name) of a feature / symbolic value definition."""
    try:
        return (_best_analysis_text(getattr(feat, "Abbreviation", None))
                or _best_analysis_text(getattr(feat, "Name", None)))
    except Exception:
        return ""


def _is_complex_value(spec: Any) -> bool:
    """True when ``spec`` is an ``FsComplexValue`` (live or duck-typed).

    Live specs come out of ``FeatureSpecsOC`` as base
    ``IFsFeatureSpecification`` proxies, so the derived-only ``ValueOA`` is
    invisible until cast -- discriminate on ``ClassName`` first.  Duck-typed
    fakes without ``ClassName`` are recognised by carrying ``ValueOA`` (an
    owned nested feature structure) rather than ``ValueRA``.
    """
    cls = _class_name(spec)
    if cls:
        return cls == "FsComplexValue"
    try:
        return hasattr(spec, "ValueOA") and not hasattr(spec, "ValueRA")
    except Exception:
        return False


def _complex_value_label(spec: Any, depth: int) -> str:
    """Human ``"feature:[sub:val ...]"`` label for one ``IFsComplexValue``.

    Prefers FieldWorks' own ``LongName`` (e.g. ``"nagr:[BantuSG:3 BantuPl:4]"``)
    once the spec is cast to ``IFsComplexValue``.  Falls back to the
    ``FeatureRA`` abbreviation plus the nested ``ValueOA`` feature structure
    (its own ``LongName``, else its ``FeatureSpecsOC`` labelled recursively and
    sorted -- the collection is unordered).  Returns ``""`` when nothing is
    readable.
    """
    cv = _lcm_cast(spec, "IFsComplexValue")
    try:
        ln = getattr(cv, "LongName", None)
        if isinstance(ln, str) and ln.strip():
            return ln.strip()
    except Exception:
        pass
    fname = _feature_defn_label(getattr(cv, "FeatureRA", None))
    inner = ""
    try:
        fs = _lcm_cast(getattr(cv, "ValueOA", None), "IFsFeatStruc")
        if fs is not None:
            fs_ln = getattr(fs, "LongName", None)
            if isinstance(fs_ln, str) and fs_ln.strip():
                inner = fs_ln.strip()
            elif depth < _MAX_FS_LABEL_DEPTH:
                parts = sorted(
                    lbl for lbl in (
                        _closed_value_label(s, _depth=depth + 1)
                        for s in (getattr(fs, "FeatureSpecsOC", None) or [])
                    ) if lbl
                )
                if parts:
                    inner = "[" + " ".join(parts) + "]"
    except Exception as _e:
        logging.debug("_complex_value_label: nested read failed: %s", _e)
    if fname and inner:
        return f"{fname}:{inner}"
    return fname or inner


def _closed_value_label(spec: Any, _depth: int = 0) -> str:
    """Human label for one feature spec (``IFsClosedValue`` / ``IFsComplexValue``).

    Closed values: prefers FieldWorks' own ``LongName`` (e.g. ``"high:+"``) —
    the exact string FLEx shows for a spec in a phoneme's feature structure.
    Falls back to reconstructing ``<feat-abbr>:<value-abbr>`` (or names) from
    ``FeatureRA``/``ValueRA`` when ``LongName`` is unreadable (headless fakes /
    edge objects).

    Complex values (issue #38): rendered as ``"feature:[sub:val ...]"`` via
    ``_complex_value_label`` -- previously the blind ``IFsClosedValue`` cast
    failed on them and the label degraded to the bare feature name (live) or
    ``""`` (fakes).

    Display-only; never raises.  Returns ``""`` when nothing is readable.
    """
    if spec is None:
        return ""
    try:
        if _is_complex_value(spec):
            return _complex_value_label(spec, _depth)
        cv = _lcm_cast(spec, "IFsClosedValue")
        try:
            ln = getattr(cv, "LongName", None)
            if isinstance(ln, str) and ln.strip():
                return ln.strip()
        except Exception:
            pass
        fname = _feature_defn_label(getattr(cv, "FeatureRA", None))
        vname = _feature_defn_label(getattr(cv, "ValueRA", None))
        if fname and vname:
            return f"{fname}:{vname}"
        return fname or vname
    except Exception as _e:
        logging.debug("_closed_value_label: read failed: %s", _e)
        return ""


def _phoneme_feature_labels(ph: Any) -> list[str]:
    """Sorted ``"feature:value"`` labels for a phoneme's phonological features.

    Reads the phoneme's owned feature structure
    (``FeaturesOA.FeatureSpecsOC``) and renders each closed-value spec via
    ``_closed_value_label``.  The result is **sorted**: ``FeatureSpecsOC`` is an
    *unordered* collection, so two reads (or source vs target) would otherwise
    differ only in spec order and manufacture spurious diff noise.
    """
    out: list[str] = []
    fs = getattr(ph, "FeaturesOA", None)
    if fs is None:
        return out
    try:
        for spec in getattr(fs, "FeatureSpecsOC", None) or []:
            label = _closed_value_label(spec)
            if label:
                out.append(label)
    except Exception as _e:
        logging.debug("_phoneme_feature_labels: read failed: %s", _e)
    return sorted(out)


def _enrich_phoneme(ph: Any, raw: dict[str, Any]) -> None:
    """Replace the raw ``Features`` GUID-spec list with resolved labels.

    ``PhonemeOperations.GetSyncableProperties`` returns ``Features`` as a list
    of ``{"FeatureGuid":…, "ValueGuid":…}`` dicts (the feature/value GUIDs
    ``ApplySyncableProperties`` rewires against the target project's feature
    system).  Since ``"Features"`` doesn't end in ``"Guid"``, the R-c key filter
    keeps it and the pane renders the raw GUID dicts.  Mutates ``raw`` in place:
    drops the backward-compat ``FeaturesGuid`` scalar and rewrites ``Features``
    to a sorted list of ``"feature:value"`` labels (FLEx's own feature-struct
    display).  If no label resolves, the raw list is dropped rather than leaking
    ``{"FeatureGuid":…}`` dicts into the pane.
    """
    raw.pop("FeaturesGuid", None)
    if "Features" not in raw:
        return
    try:
        labels = _phoneme_feature_labels(ph)
    except Exception as _e:  # pragma: no cover — defensive
        logging.debug("_enrich_phoneme: feature read failed: %s", _e)
        labels = []
    if labels:
        raw["Features"] = labels
    else:
        raw.pop("Features", None)


# ============================================================================
# Feature 032: shared bounding (T005), US1 dedicated readers, US2 enrichers
# ============================================================================
# All reads are duck-typed + guarded so headless fakes and edge objects never
# raise; every reader returns a plain props dict (scalar str / {ws_id: text} /
# list[str]) consumable unchanged by diff_props (FR-009), degrades to whatever
# label-level content it gathered on a cast/attribute failure (FR-011), and
# writes nothing (FR-010).

_EXCERPT_CHAR_LIMIT = 280   # Text baseline excerpt cap (FR-018)
_LIST_ITEM_LIMIT = 25       # Slot affix / ad-hoc reference / NC member cap (FR-018)
# Unchanged at 25 by spec-036 FR-037 -- the cap is fine, it is the DISCLOSURE
# that had to improve.  BOTH capped lists now state the cap and the true total
# instead of a bare "truncated": the slot-affix note in ``_enrich_slot`` and the
# referenced-element note in ``_read_adhoc_compound_rule``.  FR-037 names only
# the slot-affix case, but it is stated as a rule about a capped list, and a
# second capped list disclosing less than the first is a difference the operator
# cannot account for.  The baseline EXCERPT note is deliberately left alone: it
# caps characters, not entries, and "how many characters are missing" is not a
# number anyone acts on.


def _bounded_excerpt(text: Any, limit: int = _EXCERPT_CHAR_LIMIT) -> tuple[str, bool]:
    """Return ``(excerpt, truncated)`` for a possibly-long string (FR-018).

    Shared by the Text baseline reader; the truncation flag drives an explicit
    ``Truncated`` companion field so a cut is always visible, never silent.
    """
    if not text:
        return "", False
    s = str(text)
    if len(s) <= limit:
        return s, False
    return s[:limit].rstrip() + "…", True


def _bounded_list(items: Any, limit: int = _LIST_ITEM_LIMIT) -> tuple[list, bool]:
    """Return ``(bounded_list, truncated)`` for a possibly-long list (FR-018).

    Shared by the Slot affix list and the Ad hoc/Compound rule referenced-element
    list so neither dumps an unbounded collection into the pane.
    """
    try:
        lst = list(items)
    except Exception:
        return [], False
    if len(lst) <= limit:
        return lst, False
    return lst[:limit], True


def _default_vern_handle_for(handle: Any) -> Any:
    """Best-effort default vernacular WS handle for a project handle, or None."""
    try:
        return handle.GetDefaultVernacularWSHandle()
    except Exception:
        return None


# ---- US1: Text (IText/IStText) baseline reader -----------------------------


def _find_text_by_guid(handle: Any, guid: str) -> Any:
    """Locate an IText in the project by GUID (via ``Texts.GetAll``)."""
    text_ops = getattr(handle, "Texts", None)
    if text_ops is None:
        return None
    try:
        for t in (text_ops.GetAll() or []):
            if _guid_eq(_obj_guid(t), guid):
                return _unwrap(t)
    except Exception as _e:
        logging.debug("_find_text_by_guid: enumeration failed: %s", _e)
    return None


def _text_baseline_excerpt(handle: Any, text: Any) -> str:
    """Concatenate a text's vernacular baseline (segment text preferred).

    Reuses the same read surface as ``Lib/texts.py`` (``Texts.GetParagraphs`` →
    ``Segments.GetBaselineText`` → paragraph ``GetText``). Stops early once the
    excerpt cap is reached so a large text never walks unbounded.
    """
    text_ops = getattr(handle, "Texts", None)
    para_ops = getattr(handle, "Paragraphs", None)
    seg_ops = getattr(handle, "Segments", None)
    if text_ops is None:
        return ""
    try:
        paragraphs = list(text_ops.GetParagraphs(text) or [])
    except Exception:
        paragraphs = []
    parts: list[str] = []
    vern_handle = _default_vern_handle_for(handle)
    for para in paragraphs:
        segs = []
        if seg_ops is not None:
            try:
                segs = list(seg_ops.GetAll(para) or [])
            except Exception:
                segs = []
        for seg in segs:
            try:
                bt = seg_ops.GetBaselineText(seg)
            except Exception:
                bt = None
            if bt and bt != "***":
                parts.append(str(bt))
        if not segs and para_ops is not None:
            try:
                pt = para_ops.GetText(para, vern_handle)
            except Exception:
                pt = None
            if pt and pt != "***":
                parts.append(str(pt))
        if sum(len(p) for p in parts) > _EXCERPT_CHAR_LIMIT:
            break
    return " ".join(parts).strip()


def _read_text(handle: Any, guid: str, owner_guid: str = "") -> dict[str, Any] | None:
    """Text preview: ``{Title, Baseline (bounded), Truncated?}`` (FR-004, FR-018)."""
    text = _find_text_by_guid(handle, guid)
    if text is None:
        return None
    text_ops = getattr(handle, "Texts", None)
    result: dict[str, Any] = {}
    title = None
    try:
        title = text_ops.GetName(text) if text_ops is not None else None
    except Exception:
        title = None
    if title and title != "***":
        result["Title"] = str(title)
    baseline = _text_baseline_excerpt(handle, text)
    if baseline:
        excerpt, truncated = _bounded_excerpt(baseline)
        result["Baseline"] = excerpt
        if truncated:
            result["Truncated"] = "baseline excerpt truncated"
    return result or None


# ---- US1: Writing System identity/role reader ------------------------------


def _ws_display_name(ws: Any) -> str:
    """Best-effort display name for a writing-system object."""
    for attr in ("DisplayLabel", "LanguageName", "Name"):
        v = getattr(ws, attr, None)
        if isinstance(v, str) and v.strip():
            return v.strip()
    lang = getattr(ws, "Language", None)
    nm = getattr(lang, "Name", None) if lang is not None else None
    if isinstance(nm, str) and nm.strip():
        return nm.strip()
    return ""


def _read_writing_system(handle: Any, guid: str, owner_guid: str = "") -> dict[str, Any] | None:
    """Writing System preview: ``{Name, Code, Kind, Rank, MapsTo}`` (FR-001).

    A WS is identified by its language tag (``Id``), not an ICmObject GUID, so
    the lookup keys on ``Id`` first (GUID fallback is defensive). ``MapsTo`` is
    the US4 concern (P2) and renders ``"unresolved"`` here.
    """
    ws_ops = getattr(handle, "WritingSystems", None)
    if ws_ops is None:
        return None
    try:
        all_ws = _ws_defs_incl_stored(ws_ops, include_stored_inactive=True)
    except Exception:
        all_ws = []
    key = str(guid).lower()
    target = None
    for ws in all_ws:
        if str(getattr(ws, "Id", "")).lower() == key:
            target = ws
            break
    if target is None:
        for ws in all_ws:
            if _obj_guid(ws) == key:
                target = ws
                break
    if target is None:
        return None
    # Vernacular membership by Id (kind).
    vern_ids: set = set()
    try:
        vern_ids = {str(getattr(w, "Id", "")).lower()
                    for w in (ws_ops.GetVernacular() or [])}
    except Exception:
        vern_ids = set()
    tid = str(getattr(target, "Id", "")).lower()
    result: dict[str, Any] = {}
    name = _ws_display_name(target)
    if name:
        result["Name"] = name
    code = getattr(target, "Id", None)
    if code:
        result["Code"] = str(code)
    result["Kind"] = "vernacular" if tid in vern_ids else "analysis"
    # Rank: a tag with no "-" variant subtag is the base/primary; a variant
    # (e.g. eja-fonipa) is a sub writing system.
    result["Rank"] = "sub" if "-" in tid else "primary"
    result["MapsTo"] = "unresolved"  # US4 (P2) — not resolved in P1
    return result


# ---- US1: Complex Form Type (ILexEntryType) reader -------------------------


def _find_complex_form_type_by_guid(handle: Any, guid: str) -> Any:
    """Locate an ILexEntryType under ``LexDbOA.ComplexEntryTypesOA`` by GUID."""
    try:
        if __package__:
            from .categories import _walk_possibilities_via_lexdb  # Qt-free
        else:
            from categories import _walk_possibilities_via_lexdb  # type: ignore
        for node in _walk_possibilities_via_lexdb(handle, "ComplexEntryTypesOA"):
            if _guid_eq(_obj_guid(node), guid):
                return _unwrap(node)
    except Exception as _e:
        logging.debug("_find_complex_form_type_by_guid: walk failed: %s", _e)
    return None


def _read_complex_form_type(handle: Any, guid: str, owner_guid: str = "") -> dict[str, Any] | None:
    """Complex Form Type preview: Name/Abbreviation/Description + Reverse*
    pattern detail (FR-002). Diff-compatible with a matching target type."""
    node = _find_complex_form_type_by_guid(handle, guid)
    if node is None:
        return None
    ws_defs = _ws_defs(handle)
    raw = _direct_read_gap(node, include_optional_bool=False, ws_defs=ws_defs) or {}
    for fld in ("ReverseName", "ReverseAbbr"):
        prop = getattr(node, fld, None)
        if prop is None:
            continue
        try:
            d = _ms_to_dict(prop, ws_defs)
        except Exception:
            d = {}
        if d:
            raw[fld] = d
    return raw or None


# ---- US1: Ad hoc / Compound rule reader ------------------------------------


def _morpheme_ref_label(obj: Any) -> str:
    """Best-effort human label for a referenced morpheme / allomorph / MSA."""
    if obj is None:
        return ""
    for attr in ("LongName", "ShortName"):
        v = getattr(obj, attr, None)
        if isinstance(v, str) and v.strip():
            return v.strip()
    form = getattr(obj, "Form", None)
    if form is not None:
        t = _best_analysis_text(form)
        if t:
            return t
    owner = getattr(obj, "Owner", None)
    hw = getattr(owner, "HeadWord", None) if owner is not None else None
    t = getattr(hw, "Text", None) if hw is not None else None
    if isinstance(t, str) and t.strip():
        return t.strip()
    return _short_guid(obj)


def _adhoc_referenced_labels(rule: Any) -> list[str]:
    """Resolve a rule's referenced morphemes/allomorphs/MSAs to labels.

    Covers the ad-hoc prohibition slots (``FirstMorphemeRA`` + ``MorphemesRS`` +
    ``RestOfMorphsRS`` + ``AllomorphsRS``) and the compound-rule MSA slots
    (``Left/Right/To/OverridingMsaOA``). Missing slots are skipped, never fatal.
    """
    out: list[str] = []
    for attr in ("FirstMorphemeRA", "LeftMsaOA", "RightMsaOA", "ToMsaOA",
                 "OverridingMsaOA"):
        obj = getattr(rule, attr, None)
        if obj is not None:
            lbl = _morpheme_ref_label(obj)
            if lbl:
                out.append(lbl)
    for attr in ("MorphemesRS", "RestOfMorphsRS", "AllomorphsRS"):
        coll = getattr(rule, attr, None)
        if coll is None:
            continue
        try:
            for m in coll:
                lbl = _morpheme_ref_label(m)
                if lbl:
                    out.append(lbl)
        except Exception as _e:
            logging.debug("_adhoc_referenced_labels: %s read failed: %s", attr, _e)
    return out


def _find_adhoc_rule_by_guid(handle: Any, guid: str) -> Any:
    """Locate an ad-hoc prohibition / compound rule by GUID.

    Reuses ``categories._rules_enumerate_all`` (which recurses
    ``AdhocCoProhibitionsOC`` + ``CompoundRulesOS`` and casts each element to its
    concrete subclass, so subclass-only reference slots are visible).
    """
    try:
        if __package__:
            from .categories import _rules_enumerate_all  # Qt-free
        else:
            from categories import _rules_enumerate_all  # type: ignore
        for r in _rules_enumerate_all(handle):
            if _guid_eq(_obj_guid(r), guid):
                return r  # already concrete-cast + unwrapped by the enumerator
    except Exception as _e:
        logging.debug("_find_adhoc_rule_by_guid: enumeration failed: %s", _e)
    return None


def _read_adhoc_compound_rule(handle: Any, guid: str, owner_guid: str = "") -> dict[str, Any] | None:
    """Ad hoc / Compound rule preview: identity + bounded ReferencedElements
    (FR-003, FR-011, FR-018). Referenced targets outside the closure are still
    described by whatever label resolves; they never crash the reader."""
    rule = _find_adhoc_rule_by_guid(handle, guid)
    if rule is None:
        return None
    result: dict[str, Any] = {}
    nm = getattr(rule, "Name", None)
    if nm is not None:
        try:
            d = _ms_to_dict(nm, _ws_defs(handle))
        except Exception:
            d = {}
        if d:
            result["Name"] = d
    refs = _adhoc_referenced_labels(rule)
    if refs:
        bounded, truncated = _bounded_list(refs)
        result["ReferencedElements"] = bounded
        if truncated:
            # FR-037, same reasoning as the slot-affix note below: a capped list
            # states the cap AND the true total. "truncated" on its own tells the
            # operator a cut happened but not how much is behind it, which is the
            # one thing they need in order to decide whether to go and look.
            result["Truncated"] = (
                f"showing {len(bounded)} of {len(refs)} referenced elements"
            )
    if not result:
        cls = _class_name(rule)
        if cls:
            result["Type"] = cls  # last-resort identity so the pane is never blank
    return result or None


# -- Custom-field preview (feature 032 follow-up) ----------------------------
# Custom fields have no LCM Guid / GetSyncableProperties path: the wizard keys
# each row on a synthetic ``cf:<owner_class>:<name>`` id (see
# categories._CustomFieldRecord).  The reader resolves that id back to the record
# via the SAME enumerator the wizard tab uses, so the source and target sides
# diff on the identical (owner_class, name) identity the wizard classifies on
# (NEW vs IN_TARGET, FR-009).  All reads are guarded (FR-011).
_CF_OWNER_LABELS = {
    "LexEntry": "Entry",
    "LexSense": "Sense",
    "LexExampleSentence": "Example",
    "MoForm": "Allomorph",
}
# FLEx WritingSystemServices magic WsSelector constants (negative) -> label.
_CF_WS_SELECTOR_LABELS = {
    -1: "Analysis (first)",
    -2: "Vernacular (first)",
    -3: "Analysis (all)",
    -4: "Vernacular (all)",
    -5: "Analysis / Vernacular",
    -6: "Vernacular / Analysis",
}
# CellarPropertyType ints whose value is writing-system-bearing (Text /
# MultiString / MultiUnicode) -- only these carry a meaningful WsSelector.
_CF_STRING_TYPES = frozenset({13, 14, 16})


def _cf_ws_selector_label(handle: Any, ws_selector: int) -> str:
    """Human label for a custom field's WsSelector; '' when not meaningful."""
    if not ws_selector:
        return ""
    if ws_selector in _CF_WS_SELECTOR_LABELS:
        return _CF_WS_SELECTOR_LABELS[ws_selector]
    if ws_selector > 0:  # a specific WS handle -> resolve to its Id
        try:
            for wid, wh in _ws_defs(handle):
                if wh == ws_selector:
                    return wid
        except Exception:  # noqa: BLE001
            pass
        return f"WS {ws_selector}"
    return ""


def _cf_list_label(handle: Any, list_root_guid: str) -> str:
    """Best-effort possibility-list name for a list-type custom field's root
    GUID; falls back to '' (the Type label already says 'List item')."""
    if not list_root_guid:
        return ""
    try:
        import System  # noqa: PLC0415
        from SIL.LCModel import ICmObjectRepository, ICmMajorObject  # noqa: PLC0415
        repo = handle.Cache.ServiceLocator.GetInstance(ICmObjectRepository)
        obj = repo.GetObject(System.Guid(str(list_root_guid)))
        txt = ICmMajorObject(obj).Name.BestAnalysisAlternative.Text
        if txt and txt != "***":
            return txt
    except Exception:  # noqa: BLE001 -- no live LCM / unresolvable root
        pass
    return ""


def _read_custom_field(handle: Any, guid: str, owner_guid: str = "") -> dict[str, Any] | None:
    """Custom field preview: the field's definition -- owner class, name, value
    type, writing system (for string types), and possibility list (for list
    types).  ``guid`` is the synthetic ``cf:<owner>:<name>`` id."""
    if not guid or not str(guid).startswith("cf:"):
        return None
    try:
        if __package__:
            from .categories import _enumerate_custom_fields, custom_field_type_label
        else:
            from categories import _enumerate_custom_fields, custom_field_type_label  # type: ignore
    except Exception:  # noqa: BLE001
        return None
    rec = None
    try:
        for r in _enumerate_custom_fields(handle):
            if r.guid == guid:
                rec = r
                break
    except Exception:  # noqa: BLE001
        return None
    if rec is None:
        return None
    result: dict[str, Any] = {
        "Name": rec.name,
        "Owner": _CF_OWNER_LABELS.get(rec.owner_class, rec.owner_class),
        "Type": custom_field_type_label(rec.field_type),
    }
    if rec.field_type in _CF_STRING_TYPES:
        ws_label = _cf_ws_selector_label(handle, getattr(rec, "ws_selector", 0))
        if ws_label:
            result["WritingSystem"] = ws_label
    list_label = _cf_list_label(handle, getattr(rec, "list_root_guid", "") or "")
    if list_label:
        result["List"] = list_label
    return result


# Dedicated-reader dispatch (feature 032, US1). Keyed by the resolved category
# key; consulted in props_for before the ops table.
_DEDICATED_READERS: dict[str, Any] = {
    "texts": _read_text,
    "writing_systems_check": _read_writing_system,
    "complex_form_types": _read_complex_form_type,
    "adhoc_compound_rules": _read_adhoc_compound_rule,
    "custom_fields": _read_custom_field,
}


# ---- US2: thin-category enrichers ------------------------------------------


def _enrich_phon_feature(obj: Any, raw: dict[str, Any]) -> None:
    """Add ``{Type, Values}`` to a phonological feature's props (FR-005).

    Reads the closed feature's permissible symbolic values (``ValuesOC``) on top
    of the gap Name/Abbreviation/Description already in ``raw``.
    """
    closed = _lcm_cast(obj, "IFsClosedFeature")
    values: list[str] = []
    try:
        for val in getattr(closed, "ValuesOC", None) or []:
            sv = _lcm_cast(val, "IFsSymFeatVal")
            label = (_best_analysis_text(getattr(sv, "Abbreviation", None))
                     or _best_analysis_text(getattr(sv, "Name", None)))
            if label:
                values.append(label)
    except Exception as _e:
        logging.debug("_enrich_phon_feature: values read failed: %s", _e)
    if values:
        raw["Values"] = values
        raw.setdefault("Type", "closed")


#: Separator between an affix's form and its gloss (spec-036 FR-035).
#: Whitespace, never punctuation: the label used to read ``-i2 'PST'``, and
#: those quotes are indistinguishable from the apostrophes that ARE part of a
#: form (glottal stops, ejectives, orthographic apostrophes -- FR-034).  A run
#: of spaces reads as a column gap in the pane and collapses harmlessly to a
#: single space wherever the label is re-rendered as HTML.
_AFFIX_LABEL_GAP = "    "


def _affix_msa_label(msa: Any) -> str:
    """Label an occupying-slot affix by its owning entry's lexeme form,
    homograph number, and gloss -- e.g. ``-i2    PST`` -- rather than the MSA's
    generic ``LongName`` ('Affix in <slot> slot ...').

    Navigates the affix MSA -> owning ``ILexEntry`` (lexeme form + homograph
    number) and the sense that references this MSA (gloss). Falls back to the
    generic morpheme label whenever the owning entry/sense cannot be resolved
    (graceful degradation, FR-011)."""
    owner = getattr(msa, "Owner", None)
    entry = _lcm_cast(owner, "ILexEntry") if owner is not None else None
    if entry is None:
        return _morpheme_ref_label(msa)
    # Lexeme form (vernacular), falling back to the entry headword.
    form = ""
    lf = getattr(entry, "LexemeFormOA", None)
    if lf is not None:
        form = _best_analysis_text(getattr(lf, "Form", None))
    if not form:
        hw = getattr(entry, "HeadWord", None)
        form = getattr(hw, "Text", None) or ""
    form = (form or "").strip()
    if not form:
        return _morpheme_ref_label(msa)
    # Homograph number (0 => none; FLEx renders it directly after the form).
    try:
        hn = int(getattr(entry, "HomographNumber", 0) or 0)
    except (TypeError, ValueError):
        hn = 0
    # Gloss: prefer the sense that references THIS MSA, else the first sense.
    gloss = ""
    try:
        senses = list(getattr(entry, "SensesOS", None) or [])
    except Exception:
        senses = []
    chosen = None
    for s in senses:
        ref = getattr(s, "MorphoSyntaxAnalysisRA", None)
        if ref is not None and _guid_eq(_obj_guid(ref), _obj_guid(msa)):
            chosen = s
            break
    if chosen is None and senses:
        chosen = senses[0]
    if chosen is not None:
        gloss = _best_analysis_text(getattr(chosen, "Gloss", None)).strip()
    label = f"{form}{hn}" if hn else form
    if gloss:
        # FR-035: whitespace, not quotes -- see _AFFIX_LABEL_GAP.
        label += _AFFIX_LABEL_GAP + gloss
    return label


def _enrich_slot(obj: Any, raw: dict[str, Any]) -> None:
    """Add a bounded ``Affixes`` list (occupying affix MSAs) to a slot (FR-007).

    Each affix is labelled by lexeme form + homograph number + gloss
    (``_affix_msa_label``) so the pane identifies the actual affix entries."""
    slot = _lcm_cast(obj, "IMoInflAffixSlot")
    labels: list[str] = []
    try:
        for msa in getattr(slot, "Affixes", None) or []:
            lbl = _affix_msa_label(msa)
            if lbl:
                labels.append(lbl)
    except Exception as _e:
        logging.debug("_enrich_slot: affix read failed: %s", _e)
    if labels:
        bounded, truncated = _bounded_list(labels)
        raw["Affixes"] = bounded
        if truncated:
            # FR-037: one-entry-per-line buys legibility with vertical space, so
            # the cap has to be disclosed WITH the true total.  A bare
            # "truncated" leaves the operator unable to tell 26 affixes from 260
            # -- it says a cut happened but not how much is missing.
            raw["Truncated"] = f"showing {len(bounded)} of {len(labels)} affixes"


def _phon_seg_symbol(tu: Any) -> str:
    """Grapheme/symbol for a terminal unit (phoneme or boundary marker).

    Prefers the first code's Representation (the actual grapheme, stored
    vernacular), then the Name. Empty on failure."""
    if tu is None:
        return "?"
    try:
        codes = getattr(tu, "CodesOS", None)
        if codes is not None and getattr(codes, "Count", 0) > 0:
            rep = getattr(codes.ToArray()[0], "Representation", None)
            t = _best_analysis_text(rep)
            if t:
                return t
    except Exception:
        pass
    return _best_analysis_text(getattr(tu, "Name", None)) or "?"


def _render_feature_struct(fs: Any) -> str:
    """Render an IFsFeatStruc as a "[+nas, -voice, back:2]" feature bundle."""
    specs_out: list[str] = []
    try:
        for spec in getattr(fs, "FeatureSpecsOC", None) or []:
            if _class_name(spec) == "FsClosedValue":
                cv = _lcm_cast(spec, "IFsClosedValue")
                f = (_best_analysis_text(getattr(getattr(cv, "FeatureRA", None), "Abbreviation", None))
                     or _best_analysis_text(getattr(getattr(cv, "FeatureRA", None), "Name", None)))
                v = (_best_analysis_text(getattr(getattr(cv, "ValueRA", None), "Abbreviation", None))
                     or _best_analysis_text(getattr(getattr(cv, "ValueRA", None), "Name", None)))
                if f and v in ("+", "-"):
                    specs_out.append(f"{v}{f}")
                elif f:
                    specs_out.append(f"{f}:{v}" if v else f)
    except Exception as _e:
        logging.debug("_render_feature_struct failed: %s", _e)
    return "[" + ", ".join(specs_out) + "]" if specs_out else "[]"


_GREEK_VARS = "αβγδεζηθικλμνξοπρστυφχψω"


def _feat_abbr(fc: Any) -> str:
    """Feature abbreviation/name for a PhFeatureConstraint's FeatureRA."""
    feat = getattr(fc, "FeatureRA", None)
    if feat is None:
        return "?"
    return (_best_analysis_text(getattr(feat, "Abbreviation", None))
            or _best_analysis_text(getattr(feat, "Name", None)) or "?")


def _constraint_var(fc: Any, var_map: dict | None) -> str:
    """Assign (and reuse) a Greek variable letter for a feature constraint.

    The SAME PhFeatureConstraint object (by GUID) referenced from both the
    change and the environment gets the SAME letter, so agreement reads
    correctly (e.g. `αplace` in the target matches `αplace` in the trigger).
    """
    letter = "α"
    if var_map is not None:
        key = _obj_guid(fc) or id(fc)
        if key not in var_map:
            var_map[key] = _GREEK_VARS[len(var_map) % len(_GREEK_VARS)]
        letter = var_map[key]
    return f"{letter}{_feat_abbr(fc)}"


def _render_nc_context(sc: Any, nc: Any, var_map: dict | None) -> str:
    """Render a natural-class context: fixed feature specs plus any α-variable
    feature constraints (PlusConstrRS / MinusConstrRS on the context)."""
    parts: list[str] = []
    # Fixed features from a feature-based NC.
    if _class_name(nc) == "PhNCFeatures":
        fs = getattr(_lcm_cast(nc, "IPhNCFeatures"), "FeaturesOA", None)
        if fs is not None:
            inner = _render_feature_struct(fs)
            if inner not in ("[]", ""):
                parts.append(inner.strip("[]"))
    # Variable feature constraints (agreement / assimilation) live on the context.
    try:
        for fc in getattr(sc, "PlusConstrRS", None) or []:
            parts.append(_constraint_var(fc, var_map))
        for fc in getattr(sc, "MinusConstrRS", None) or []:
            parts.append("-" + _constraint_var(fc, var_map))
    except Exception as _e:
        logging.debug("_render_nc_context constraints failed: %s", _e)
    if parts:
        return "[" + ", ".join(p for p in parts if p) + "]"
    return ""


def _render_phon_ctx(ctx: Any, depth: int = 0, var_map: dict | None = None) -> str:
    """Render one phonological rule context (segment / NC / boundary / sequence)
    as FLEx-style text. Recurses into sequence contexts (bounded depth).

    ``var_map`` (constraint-GUID -> Greek letter) is shared across the whole
    rule render so α-variables match between the change and its environment."""
    if ctx is None or depth > 6:
        return ""
    cls = _class_name(ctx)
    try:
        if cls == "PhSimpleContextSeg":
            tu = getattr(_lcm_cast(ctx, "IPhSimpleContextSeg"), "FeatureStructureRA", None)
            return _phon_seg_symbol(tu)
        if cls == "PhSimpleContextBdry":
            b = getattr(_lcm_cast(ctx, "IPhSimpleContextBdry"), "FeatureStructureRA", None)
            return _phon_seg_symbol(b)
        if cls == "PhSimpleContextNC":
            sc = _lcm_cast(ctx, "IPhSimpleContextNC")
            nc = getattr(sc, "FeatureStructureRA", None)
            if nc is None:
                return "[NC?]"
            # Fixed features + α-variable constraints (handles assimilation).
            rendered = _render_nc_context(sc, nc, var_map)
            if rendered:
                return rendered
            # Prefer a meaningful abbreviation/name; skip FLEx's auto-generated
            # "Created automatically for rule ..." placeholder (uninformative).
            abbr = (_best_analysis_text(getattr(nc, "Abbreviation", None))
                    or _best_analysis_text(getattr(nc, "Name", None)))
            meaningful = abbr if (abbr and not abbr.startswith("Created automatically")) else None
            if meaningful:
                return f"[{meaningful}]"
            # Segment-based NC with no useful name: list its member segments.
            if _class_name(nc) == "PhNCSegments":
                try:
                    segs = list(getattr(_lcm_cast(nc, "IPhNCSegments"), "SegmentsRC", None) or [])
                    syms = [_phon_seg_symbol(s) for s in segs[:8]]
                    if syms:
                        more = " …" if len(segs) > 8 else ""
                        return "{" + " ".join(syms) + more + "}"
                except Exception:
                    pass
            return "[NC]"
        if cls == "PhSequenceContext":
            members = getattr(_lcm_cast(ctx, "IPhSequenceContext"), "MembersRS", None) or []
            return " ".join(_render_phon_ctx(m, depth + 1, var_map) for m in members).strip()
        if cls == "PhIterationContext":
            it = _lcm_cast(ctx, "IPhIterationContext")
            inner = _render_phon_ctx(getattr(it, "MemberRA", None), depth + 1, var_map)
            return f"({inner})*" if inner else "(...)*"
        if cls == "PhVariable":
            return "α"  # bare alpha variable
    except Exception as _e:
        logging.debug("_render_phon_ctx(%s) failed: %s", cls, _e)
    return f"<{cls}>" if cls else ""


def _render_rule_structure(seg: Any, reg: Any) -> list[str]:
    """Render a phonological rule as FLEx-style "LHS -> RHS / env" line(s).

    One line per right-hand side (usually one). Empty output renders as the
    deletion sentinel; a rule with no matched context degrades gracefully.
    """
    # Shared across the whole rule so an α-variable in the change matches the
    # same constraint in the environment (agreement / assimilation).
    var_map: dict = {}
    try:
        lhs = " ".join(
            _render_phon_ctx(c, var_map=var_map)
            for c in (getattr(seg, "StrucDescOS", None) or [])
        ).strip() or "∅"
    except Exception:
        return []
    lines: list[str] = []
    try:
        rhss = list(getattr(reg, "RightHandSidesOS", None) or [])
    except Exception:
        rhss = []
    if not rhss:
        return [f"{lhs} → {lhs}"]  # no RHS: structural-description-only rule
    for rhs in rhss:
        rhs = _lcm_cast(rhs, "IPhSegRuleRHS")
        try:
            out = " ".join(
                _render_phon_ctx(c, var_map=var_map)
                for c in (getattr(rhs, "StrucChangeOS", None) or [])
            ).strip() or "∅"  # empty output = deletion
        except Exception:
            out = "?"
        left = _render_phon_ctx(getattr(rhs, "LeftContextOA", None), var_map=var_map)
        right = _render_phon_ctx(getattr(rhs, "RightContextOA", None), var_map=var_map)
        env = f"{left} __ {right}".strip()
        line = f"{lhs} → {out}"
        if env and env != "__":
            line += f" / {env}"
        lines.append(line)
    return lines


def _enrich_phon_rule(obj: Any, raw: dict[str, Any]) -> None:
    """Render a phonological rule's actual structural content (FR-006).

    Produces a FLEx-style ``Rule`` line (e.g. ``a → ∅ / __ a #``) so the
    pane shows what the rule *does*, not merely counts. Falls back to a bounded
    count summary (contexts / RHS / direction / order) only when the structural
    render yields nothing, so same-named rules stay distinguishable and the
    pane is never blank.
    """
    seg = _lcm_cast(obj, "IPhSegmentRule")
    reg = _lcm_cast(obj, "IPhRegularRule")

    rule_lines = _render_rule_structure(seg, reg)
    if rule_lines:
        raw["Rule"] = rule_lines if len(rule_lines) > 1 else rule_lines[0]

    # Compact metadata summary (kept alongside the readable rule).
    parts: list[str] = []
    for attr, label in (("Direction", "direction"), ("OrderNumber", "order")):
        try:
            v = getattr(seg, attr, None)
            if v is not None:
                parts.append(f"{label}={int(v)}")
        except Exception:
            pass
    if not rule_lines:
        # Structural render failed -> keep the old count summary so the pane
        # still distinguishes same-named rules rather than showing nothing.
        try:
            struc = list(getattr(seg, "StrucDescOS", None) or [])
            if struc:
                parts.insert(0, f"{len(struc)} context(s)")
        except Exception:
            pass
        try:
            rhs = list(getattr(reg, "RightHandSidesOS", None) or [])
            if rhs:
                parts.insert(1, f"{len(rhs)} RHS")
        except Exception:
            pass
    if parts:
        raw["Structure"] = parts


def _find_inflection_feature_or_value(handle: Any, guid: str) -> Any:
    """Locate an inflection feature (IFsClosedFeature) OR one of its symbolic
    values (IFsSymFeatVal) by GUID.

    The picker tree lists both features (depth 0) and their values (depth 1),
    so a preview lookup must search both.  ``InflectionFeatures.FeatureGetAll``
    returns only the feature definitions; values live in ``ValuesOC`` (the
    ``FeatureGetValues`` wrapper returns nothing on the installed build, so we
    read ``ValuesOC`` directly via a guarded cast).
    """
    try:
        feats = handle.InflectionFeatures.FeatureGetAll()
    except Exception:
        return None
    for feat in feats or []:
        if _guid_eq(_obj_guid(feat), guid):
            return _unwrap(feat)
        closed = _lcm_cast(feat, "IFsClosedFeature")
        try:
            for val in getattr(closed, "ValuesOC", None) or []:
                if _guid_eq(_obj_guid(val), guid):
                    return _unwrap(val)
        except Exception:
            continue
    return None


def _read_inflection_feature(
    obj: Any, ws_defs: list[tuple[str, Any]] | None = None
) -> dict[str, Any] | None:
    """Read Name / Abbreviation / Description of a feature or value, plus (for a
    closed feature) the list of its symbolic value labels.

    GetSyncableProperties on InflectionFeatureOperations targets inflection
    *classes* (IMoInflClass), not IFsClosedFeature/IFsSymFeatVal, so it returns
    nothing for these objects — hence the empty preview this replaces.
    """
    if obj is None:
        return None
    result: dict[str, Any] = {}
    for field_name in ("Name", "Abbreviation", "Description"):
        prop = getattr(obj, field_name, None)
        if prop is None:
            continue
        d = _ms_to_dict(prop, ws_defs)
        if d:
            result[field_name] = d
    # Values (present only on closed features, not on individual values)
    closed = _lcm_cast(obj, "IFsClosedFeature")
    labels: list[str] = []
    try:
        for val in getattr(closed, "ValuesOC", None) or []:
            sv = _lcm_cast(val, "IFsSymFeatVal")
            label = (_best_analysis_text(getattr(sv, "Abbreviation", None))
                     or _best_analysis_text(getattr(sv, "Name", None)))
            if label:
                labels.append(label)
    except Exception as _e:
        logging.debug("_read_inflection_feature: ValuesOC read failed: %s", _e)
    if labels:
        result["Values"] = labels
    return result if result else None


def _ms_to_dict(prop: Any, ws_defs: list[tuple[str, Any]] | None = None) -> dict[str, str]:
    """Coerce an IMultiUnicode / IMultiString prop to a ``{ws_id: text}`` dict.

    Returns ``{}`` on any failure.  ``ws_defs`` is ``[(ws_id, ws_handle), …]``
    from ``_ws_defs(handle)``.

    Reading strategy (in order):
    1. duck-typed dict (test fakes);
    2. **WS enumeration** — ``prop.get_String(ws_handle)`` for each ws in
       ``ws_defs``.  This is the reliable path and mirrors flexicon's own
       ``GetSyncableProperties``;
    3. ``StringCount`` / ``GetStringFromIndex`` fallback.  Note that on the
       installed build ``GetStringFromIndex(i)`` returns a ``(tss, ws_handle)``
       **tuple**, not the string — the previous code mis-read that tuple and
       silently produced ``{}`` (the cause of empty affix/stem previews).
    """
    ws_dict: dict[str, str] = {}
    if prop is None:
        return ws_dict
    # 1. Duck-typed dict (test fakes)
    if isinstance(prop, dict):
        return {str(k): str(v) for k, v in prop.items() if v}

    # 2. WS enumeration via get_String(ws_handle) — the reliable path.
    if ws_defs:
        try:
            from SIL.LCModel.Core.KernelInterfaces import ITsString  # lazy
        except Exception:
            ITsString = None  # type: ignore[assignment]
        for wid, wh in ws_defs:
            try:
                tss = prop.get_String(wh)
                text = ITsString(tss).Text if ITsString is not None else getattr(tss, "Text", None)
                if text and text != "***":
                    ws_dict[wid] = text
            except Exception:
                continue
        if ws_dict:
            return ws_dict

    # 3. StringCount / GetStringFromIndex fallback (handles the tuple return).
    try:
        count = getattr(prop, "StringCount", None)
        if count is not None:
            for i in range(count):
                try:
                    res = prop.GetStringFromIndex(i)
                    tss = res[0] if isinstance(res, tuple) else res
                    ws_obj = (
                        getattr(tss, "WritingSystem", None)
                        or getattr(tss, "get_WritingSystem", lambda: None)()
                    )
                    wid = _safe_ws_id(ws_obj) if ws_obj is not None else ""
                    if wid:
                        text = str(getattr(tss, "Text", "") or "")
                        if text and text != "***":
                            ws_dict[wid] = text
                except Exception:
                    continue
        elif hasattr(prop, "items"):
            for k, v in prop.items():
                if v:
                    ws_dict[str(k)] = str(v)
    except Exception:
        if hasattr(prop, "items"):
            try:
                for k, v in prop.items():
                    if v:
                        ws_dict[str(k)] = str(v)
            except Exception:
                pass
    return ws_dict


def _best_analysis_text(prop: Any) -> str:
    """Extract single best-analysis text from IMultiUnicode/IMultiString."""
    if prop is None:
        return ""
    if isinstance(prop, str):
        return prop
    if isinstance(prop, dict):
        return next(iter(prop.values()), "") if prop else ""
    # FLEx returns the sentinel "***" from a Best*Alternative when that WS class
    # has no content (e.g. a vernacular-only affix lexeme form has no analysis
    # alternative). Treat "***" as empty so the analysis->vernacular fallthrough
    # actually fires; otherwise vernacular-only forms render as "***".
    for alt in ("BestAnalysisAlternative", "BestVernacularAlternative"):
        try:
            best = getattr(prop, alt, None)
            if best is not None:
                t = getattr(best, "Text", None)
                if t and t != "***":
                    return t
        except Exception:
            continue
    return ""


def _default_vern_ws(handle: Any) -> Any:
    """Return DefaultVernWs handle from project Cache, or None."""
    try:
        return handle.Cache.DefaultVernWs
    except Exception:
        return None


def _morph_type_label(allo: Any) -> str:
    """Morph type abbreviation for an allomorph (e.g. 'prefix')."""
    try:
        mt = getattr(allo, "MorphTypeRA", None)
        if mt is None:
            return ""
        abbr = getattr(mt, "Abbreviation", None) or getattr(mt, "Name", None)
        if abbr is None:
            return ""
        return _best_analysis_text(abbr)
    except Exception:
        return ""


def _env_labels(allo: Any) -> list[str]:
    """Collect environment strings from EnvironmentsRC as list[str]."""
    out: list[str] = []
    try:
        envs = getattr(allo, "EnvironmentsRC", None)
        if envs is None:
            return out
        for env in envs:
            try:
                str_rep = getattr(env, "StringRepresentation", None)
                if str_rep is not None:
                    text = _best_analysis_text(str_rep)
                    if not text:
                        text = str(str_rep)
                    if text:
                        out.append(text)
            except Exception:
                continue
    except Exception:
        pass
    return out


def _msa_label_for_gather(msa: Any) -> str:
    """POS abbrev + slot names label for a sense's MSA (e.g. 'n:NC').

    Uses the same logic as fingerprints.msa_label_from_obj without importing
    that module here (to keep the import chain simple).
    """
    if __package__:
        from .fingerprints import msa_label_from_obj  # lazy; Qt-free
    else:
        from fingerprints import msa_label_from_obj  # type: ignore
    return msa_label_from_obj(msa)


def _gather_entry_nested(
    handle: Any,
    obj: Any,
    notes_out: list[str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Gather nested entry fields (senses, allomorphs, MSAs) into flat dicts.

    Returns
    -------
    props:
        Flat ``{machine_key: value}`` dict of child fields to MERGE with the
        entry-scalar props already gathered by GetSyncableProperties.
    meta:
        ``{machine_key: (display_name, sort_key, indent, group)}`` — consumed
        by ``diff_props`` to stamp FieldDiff ordering/labeling.

    Guarantees:
    - G1: non-empty sense, allomorph, MSA fields are included.
    - G2: join keys are fingerprint-derived (content-only) so source/target
      counterparts land on the same key.
    - G4: empty fields and empty child groups contribute nothing.
    - G6: single-field/child read failures are contained; notes_out receives a
      visible notice; the rest of the entry still gathers.
    - G7: no live LCM objects in the returned dicts.
    """
    if __package__:
        from .fingerprints import (  # lazy; Qt-free
            allomorph_token_from_obj,
            sense_token,
            machine_key,
        )
    else:
        from fingerprints import (  # type: ignore
            allomorph_token_from_obj,
            sense_token,
            machine_key,
        )

    props: dict[str, Any] = {}
    meta: dict[str, Any] = {}
    ws_handle = _default_vern_ws(handle)
    # Enumerated once; forwarded to every multistring read so Gloss/Definition/
    # Form/Comment resolve via get_String(ws_handle) rather than the broken
    # GetStringFromIndex tuple path.
    ws_defs = _ws_defs(handle)

    # ------------------------------------------------------------------
    # Helper: register one child field
    # ------------------------------------------------------------------
    def _add_child(
        kind: str,
        tok: tuple,
        field_label: str,
        value: Any,
        kind_rank: int,
        ordinal: int,
        field_order: float,
        group_label: str,
        indent: int = 1,
    ) -> None:
        """Register one non-empty child field.

        ``field_label`` is BOTH the machine-key component and the display
        label (e.g. ``"Gloss"``); ``group_label`` is the header the field
        nests under (e.g. ``"Sense 1"``); ``indent`` is 0 for entry-level
        fields promoted out of a child (e.g. the lexeme form's morph type).
        Source and target run identical code, so matched children share a
        machine key and join per-field.
        """
        if _is_empty_value(value):
            return
        mk = machine_key(kind, tok, field_label)
        props[mk] = value
        sk = ((kind_rank, ordinal), field_order)
        meta[mk] = (field_label, sk, indent, group_label)

    # ------------------------------------------------------------------
    # Senses
    # ------------------------------------------------------------------
    senses = []
    try:
        senses = list(getattr(obj, "SensesOS", []) or [])
    except Exception as _e:
        notes_out.append(f"Senses: could not read sense list ({type(_e).__name__})")

    # Collect gloss texts first to detect collisions
    sense_gloss_raw: list[str] = []
    for sense in senses:
        try:
            gloss_prop = getattr(sense, "Gloss", None)
            sense_gloss_raw.append(_best_analysis_text(gloss_prop) if gloss_prop is not None else "")
        except Exception:
            sense_gloss_raw.append("")

    # Assign ordinal suffixes for colliding glosses (single pass; a suffix is
    # only needed when a gloss appears more than once across the sense list).
    gloss_counts = Counter(sense_gloss_raw)
    gloss_seen: dict[str, int] = {}
    gloss_ordinals: list[str] = []
    for g in sense_gloss_raw:
        gloss_seen[g] = gloss_seen.get(g, 0) + 1
        gloss_ordinals.append(f"#{gloss_seen[g]}" if gloss_counts[g] > 1 else "")

    for s_idx, sense in enumerate(senses):
        ordinal = s_idx + 1
        gloss_text = sense_gloss_raw[s_idx]
        tok = sense_token(gloss_text, gloss_ordinals[s_idx])
        group_label = f"Sense {ordinal}"

        # Field order mirrors LexSense.fwlayout detail/Normal:
        #   Gloss -> Definition -> Grammatical Info (MsaCombo).

        # Gloss
        try:
            gloss_prop = getattr(sense, "Gloss", None)
            if gloss_prop is not None:
                _add_child("sense", tok, "Gloss", _ms_to_dict(gloss_prop, ws_defs), 1, ordinal, 0, group_label)
        except Exception as _e:
            notes_out.append(f"Sense {ordinal} Gloss: could not read ({type(_e).__name__})")

        # Definition
        try:
            def_prop = getattr(sense, "Definition", None)
            if def_prop is not None:
                _add_child("sense", tok, "Definition", _ms_to_dict(def_prop, ws_defs), 1, ordinal, 1, group_label)
        except Exception as _e:
            notes_out.append(f"Sense {ordinal} Definition: could not read ({type(_e).__name__})")

        # Grammatical Info (MSA) — FLEx shows this inside the sense (MsaCombo),
        # so it is a sense field keyed on the sense token, not a separate group.
        try:
            msa_obj = getattr(sense, "MorphoSyntaxAnalysisRA", None)
            if msa_obj is not None:
                label = _msa_label_for_gather(msa_obj)
                if label:
                    _add_child("sense", tok, "Grammatical Info", label, 1, ordinal, 2, group_label)
        except Exception as _e:
            notes_out.append(f"Sense {ordinal} Grammatical Info: could not read ({type(_e).__name__})")

        # Sense custom fields — last within the sense (FLEx convention).
        try:
            cf = _read_custom_fields(handle, sense, "LexSense", "")
            for i, fname in enumerate(sorted(cf)):
                _add_child("sense", tok, fname, cf[fname], 1, ordinal, 10 + i, group_label)
        except Exception as _e:
            notes_out.append(f"Sense {ordinal} custom fields: could not read ({type(_e).__name__})")

        # Example custom fields — deeper still; shown after the sense's own
        # custom fields, prefixed so their origin is clear.
        try:
            ex_cf: dict[str, Any] = {}
            for ex in getattr(sense, "ExamplesOS", None) or []:
                ex_cf.update(_read_custom_fields(handle, ex, "LexExampleSentence", ""))
            for i, fname in enumerate(sorted(ex_cf)):
                _add_child("sense", tok, f"Example: {fname}", ex_cf[fname], 1, ordinal, 30 + i, group_label)
        except Exception as _e:
            notes_out.append(f"Sense {ordinal} example custom fields: could not read ({type(_e).__name__})")

    # ------------------------------------------------------------------
    # Lexeme form — NOT an allomorph.  Its form is already the entry-level
    # "Lexeme Form" scalar (from GetSyncableProperties), so repeating it as
    # "Allomorph 1 > Form" is redundant AND causes source/target to split into
    # two unmatched allomorphs when the form changes (dragging the unchanged
    # Morph Type along as a duplicate).  Instead, surface just its morph type
    # as an entry-level field, mirroring FLEx (the morph type sits beside the
    # headword).  A fixed join token makes source/target always pair up.
    # ------------------------------------------------------------------
    try:
        lf = getattr(obj, "LexemeFormOA", None)
        if lf is not None:
            mt_label = _morph_type_label(lf)
            if mt_label:
                _add_child("lexeme", ("lexeme_form",), "Morph Type", mt_label,
                           0, 0, 0.5, "", indent=0)
    except Exception as _e:
        notes_out.append(f"LexemeForm morph type: could not read ({type(_e).__name__})")

    # ------------------------------------------------------------------
    # Allomorphs = AlternateForms only (FLEx's "Allomorphs" section).
    # ------------------------------------------------------------------
    try:
        allos = list(getattr(obj, "AlternateFormsOS", []) or [])
    except Exception as _e:
        allos = []
        notes_out.append(f"AlternateForms: could not read list ({type(_e).__name__})")

    for a_idx, allo in enumerate(allos):
        ordinal = a_idx + 1
        group_label = f"Allomorph {ordinal}"
        try:
            tok = allomorph_token_from_obj(allo, ws_handle)
        except Exception:
            tok = ("allomorph", "", "")

        # Field order mirrors MoStemAllomorph / MoAffixAllomorph detail/Normal
        # (Morphology.fwlayout): Form -> Morph Type -> Environments (PhoneEnv);
        # Comment is appended last (not in the FLEx allomorph detail layout).

        # Form (multi-WS dict)
        try:
            form_prop = getattr(allo, "Form", None)
            if form_prop is not None:
                _add_child("allomorph", tok, "Form", _ms_to_dict(form_prop, ws_defs), 2, ordinal, 0, group_label)
        except Exception as _e:
            notes_out.append(f"Allomorph {ordinal} Form: could not read ({type(_e).__name__})")

        # Morph type
        try:
            mt_label = _morph_type_label(allo)
            if mt_label:
                _add_child("allomorph", tok, "Morph Type", mt_label, 2, ordinal, 1, group_label)
        except Exception as _e:
            notes_out.append(f"Allomorph {ordinal} Morph Type: could not read ({type(_e).__name__})")

        # Environments
        try:
            envs = _env_labels(allo)
            if envs:
                _add_child("allomorph", tok, "Environments", envs, 2, ordinal, 2, group_label)
        except Exception as _e:
            notes_out.append(f"Allomorph {ordinal} Environments: could not read ({type(_e).__name__})")

        # Comment (IMultiString)
        try:
            comment_prop = getattr(allo, "Comment", None)
            if comment_prop is not None:
                _add_child("allomorph", tok, "Comment", _ms_to_dict(comment_prop, ws_defs), 2, ordinal, 3, group_label)
        except Exception as _e:
            notes_out.append(f"Allomorph {ordinal} Comment: could not read ({type(_e).__name__})")

        # Allomorph custom fields — last within the allomorph (FLEx convention).
        try:
            cf = _read_custom_fields(handle, allo, "MoForm", "")
            for i, fname in enumerate(sorted(cf)):
                _add_child("allomorph", tok, fname, cf[fname], 2, ordinal, 10 + i, group_label)
        except Exception as _e:
            notes_out.append(f"Allomorph {ordinal} custom fields: could not read ({type(_e).__name__})")

    return props, meta


def _append_custom_fields(handle: Any, obj: Any, category: str, props: dict[str, Any]) -> None:
    """Append an object's OWN custom fields to ``props`` in-place (prefix
    ``CustomField.``).

    Child custom fields (of an entry's senses/allomorphs/examples) are NOT
    added here: they are gathered by ``_gather_entry_nested`` so each nests
    last within its own sense/allomorph section (FLEx convention).  Never
    raises; silently skips a category with no known owner_class.
    """
    try:
        owner_class = _CUSTOM_FIELD_OWNER_CLASS.get(category)
        if owner_class is None:
            return
        props.update(_read_custom_fields(handle, obj, owner_class, "CustomField."))
    except Exception as _exc:
        logging.debug("_append_custom_fields: outer failure: %s", _exc)


# ============================================================================
# MergePreviewService  (FR-011, FR-012)
# ============================================================================


class MergePreviewService:
    """Qt-free cache/orchestrator for merge previews.

    Holds source/target project handles, the ws-role classifier (from
    ``ws_role_map``), a lazy target-GUID index, a props-dict cache, and a
    preview cache keyed by the **4-tuple** ``(category, source_guid,
    target_guid, mode)`` (A1, SC-006, FR-011).

    All cached values are plain Python dicts or ``MergePreview`` instances;
    no live LCM objects are retained (FR-012, constitution I).
    """

    def __init__(
        self,
        source_handle: Any,
        target_handle: Any,
        ws_role_of: Callable[[str], WsRole | None] | None = None,
        *,
        ops_table: dict[str, tuple[Any, ...]] | None = None,
        ws_map: dict[str, str] | None = None,
        skipped_ws: tuple = (),
        keep_fields: tuple = (),
        conflict_modes: dict | None = None,
    ) -> None:
        """Initialise the service.

        ``ws_role_of`` is a callable ``ws_id -> Optional[WsRole]`` built from
        ``ws_role_map(source_project).get`` or equivalent.  Defaults to a
        no-role function when omitted.

        ``ops_table`` is the injectable seam (R6a/B5) for testing without LCM.

        ``ws_map`` / ``skipped_ws`` / ``keep_fields`` are the run's
        decision context (issue #289), fixed for the life of the service
        so the 4-tuple preview cache key stays sound: the pane renders
        ``conflict.decide_merge_write`` under the same writing-system
        mapping and SKIP set the writer will use.  Callers that do not
        supply them get the identity mapping (the historical pane
        behaviour). The wizard pages wire their live WS choices plus
        ``conflict_modes`` (category value -> ConflictMode) through
        ``merge_preview_pane.preview_service_for_page`` (#289); no
        conflict-mode control is added to any page (SC-008 preserved --
        the mode is read, never offered).
        """
        self._source = source_handle
        self._target = target_handle
        self._ws_role_of: Callable[[str], WsRole | None] = (
            ws_role_of if ws_role_of is not None else lambda _wid: None
        )
        self._ops_table = ops_table  # None -> module default
        self._ws_map = dict(ws_map) if ws_map else None
        self._skipped_ws = tuple(skipped_ws or ())
        self._keep_fields = tuple(keep_fields or ())
        self._conflict_modes = {
            str(getattr(k, "value", k)): v
            for k, v in (conflict_modes or {}).items()}
        # Preview cache: (category, source_guid, target_guid, mode) -> MergePreview
        self._preview_cache: dict[tuple[str, str, str, str], MergePreview] = {}
        # Props-dict cache: (side, category, guid, owner_guid) -> Optional[dict]
        self._props_cache: dict[tuple[str, str, str, str], dict[str, Any] | None] = {}
        # Meta cache (spec-023): same key -> Optional[dict] of nested-child meta
        self._meta_cache: dict[tuple[str, str, str, str], dict[str, Any] | None] = {}

    # -- Public API -----------------------------------------------------------

    def preview_for(
        self,
        category: str,
        source_guid: str,
        target_guid: str,
        status: str,
        mode: str,
        owner_guid: str = "",
        explicit_mode: bool = False,
    ) -> MergePreview:
        """Compute or return cached preview for the given 4-tuple key (A1).

        Re-link (different ``target_guid``) and a resolution change (different
        ``mode``) are each distinct cache keys so both produce one new entry.
        ``status`` is part of the **value**, not the key (FR-011).

        Caches property dicts, never LCM objects (FR-012).
        """
        # Issue #289: a page's generic in-target OVERWRITE is translated
        # through the category's live ConflictMode (UPDATE/LINK/...),
        # unless the mode is an explicit user resolution (SIMILAR pane).
        if not explicit_mode and mode == OVERWRITE and target_guid:
            conflict_mode = self._conflict_modes.get(category)
            if conflict_mode is not None:
                mode = pane_mode_for_conflict(conflict_mode)
        key: tuple[str, str, str, str] = (category, source_guid, target_guid, mode)
        if key in self._preview_cache:
            return self._preview_cache[key]

        src_props = self._fetch_props("source", category, source_guid, owner_guid)
        tgt_props: dict[str, Any] | None
        if mode == NEW or not target_guid:
            tgt_props = None
        else:
            tgt_props = self._fetch_props("target", category, target_guid, owner_guid)

        # spec-023: pass nested-child ordering/labels meta to diff_props.
        # Merge target meta UNDER source meta: matched/source keys keep their
        # source labels, while target-ONLY keys (e.g. a target sense whose gloss
        # differs from every source sense, so it joins on a different token) get
        # their target label instead of leaking a raw machine key into the pane.
        src_meta = self._meta_cache.get(("source", category, source_guid, owner_guid)) or {}
        combined_meta: dict[str, Any] = {}
        # Target meta is read even when tgt_props is None: a failed
        # target read is exactly the case whose note must surface,
        # instead of diffing None as an empty target (blind overwrite).
        tgt_meta: dict[str, Any] = {}
        if mode != NEW and target_guid:
            tgt_meta = self._meta_cache.get(("target", category, target_guid, owner_guid)) or {}
            combined_meta.update(tgt_meta)
        combined_meta.update(src_meta)  # source wins on shared keys
        combined_meta.pop(_READ_ERROR_META_KEY, None)
        read_notes = tuple(
            f"{side}: {meta[_READ_ERROR_META_KEY]}"
            for side, meta in (("Source", src_meta), ("Target", tgt_meta))
            if _READ_ERROR_META_KEY in meta
        )

        preview = diff_props(
            src_props or {},
            tgt_props,
            mode,
            self._ws_role_of,
            status=status,
            meta=combined_meta if combined_meta else None,
            ws_map=self._ws_map,
            skipped_ws=self._skipped_ws,
            keep_fields=self._keep_fields,
            category=category,
        )
        if read_notes:
            preview = MergePreview(
                status=preview.status, fields=preview.fields,
                notes=read_notes + preview.notes)
        self._preview_cache[key] = preview
        return preview

    def invalidate(self) -> None:
        """Clear all caches for wizard page re-entry (SC-006, US4)."""
        self._preview_cache.clear()
        self._props_cache.clear()
        self._meta_cache.clear()

    # -- Internal helpers -----------------------------------------------------

    def _fetch_props(
        self, side: str, category: str, guid: str, owner_guid: str
    ) -> dict[str, Any] | None:
        """Fetch and cache a property dict (dicts only, never LCM objects).

        Also populates ``_meta_cache`` with the ordering/label meta: entry
        scalars + nested children for entries, and Name/Abbreviation/Description
        ordering for every other category (spec-023, G3).
        """
        cache_key: tuple[str, str, str, str] = (side, category, guid, owner_guid)
        if cache_key in self._props_cache:
            return self._props_cache[cache_key]

        handle = self._source if side == "source" else self._target
        # Collect ordering meta for all categories (entry adds nested meta too).
        meta_buf: dict[str, Any] = {}
        result = props_for(
            handle,
            category,
            guid,
            owner_guid=owner_guid,
            ops_table=self._ops_table,
            meta_out=meta_buf,
        )
        # Issue #87: the TARGET's own `[GT-Tag]` residue line is not user
        # content; leaving it in made a re-run preview show a Description
        # "change" on objects the run would not touch.
        if side != "source":
            result = strip_residue_props(result)
        # Cache dicts only; never retain LCM handles (FR-012)
        self._props_cache[cache_key] = result
        self._meta_cache[cache_key] = meta_buf if meta_buf else None
        return result
