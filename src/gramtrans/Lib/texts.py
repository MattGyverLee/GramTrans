"""Text container + structure walk (Feature 026, US1 + genre + tags).

Reproduces the interlinear text container and structure: title / abbreviation /
source / translation-complete flag, paragraph/segment structure, baseline
vernacular content, free/literal translations, segment notes, genre
assignments (FR-002..005), and per-segment text-markup tags (US5, FR-017).

Plan-aware (Principle III): `plan_texts` is a pure decision pass that writes
nothing; `apply_texts` executes the plan in Move mode. Reuses feature 024's
`references.decide_reference`/`apply_reference` resolver (genres + tags),
`ws_mapping` gate for every string-bearing field (FR-020), and the
`DroppedItemRecord` never-silent channel (FR-023). Delegates each segment's
human-evaluated analyses and `AnalysesRS` alignment to `Lib/wordforms.py` (see
contracts/analysis-human-eval-walk.md and contracts/segment-alignment.md).

flexicon Operations are imported lazily INSIDE the functions so this module
stays import-safe without a live LCM host (unit tests exercise the pure plan
shape with fakes; the offline suite runs without flexicon on the path).

flexicon accessors (grounded live via FLExTools MCP static surface, 2026-07-12):
`source.Texts` (TextOperations: `GetAll`, `GetName`, `GetAbbreviation`,
`GetGenres`, `GetIsTranslated`, `GetContents`, `GetParagraphs`, `Create`,
`Find`, `SetName`, `SetAbbreviation`, `SetIsTranslated`),
`source.Paragraphs` (ParagraphOperations: `GetAll`, `GetText`, `Create`),
`source.Segments` (SegmentOperations: `GetAll`, `GetBaselineText`,
`GetFreeTranslation`, `GetLiteralTranslation`, `GetNotes`, `AppendSentence`,
`SetFreeTranslation`, `SetLiteralTranslation`).
"""
from __future__ import annotations

import dataclasses
import hashlib
import logging
from typing import List, Optional

if __package__:
    from .models import (
        DroppedItemRecord,
        GrammarCategory,
        ParagraphPlan,
        ReferenceAction,
        ReferenceCardinality,
        ReferenceFieldSpec,
        SegmentPlan,
        Skip,
        SkipReason,
        TextTransferPlan,
    )
    from . import categories as _categories_mod
    from . import references as _references
    from .sync_props import active_ws_ids as _active_ws_ids
    from .sync_props import inactive_not_carried as _inactive_not_carried
    from . import owned as _owned
    from . import verified_write as _verified_write
else:  # pragma: no cover - executed only when run as a bare script
    from models import (  # type: ignore
        DroppedItemRecord,
        GrammarCategory,
        ParagraphPlan,
        ReferenceAction,
        ReferenceCardinality,
        ReferenceFieldSpec,
        SegmentPlan,
        Skip,
        SkipReason,
        TextTransferPlan,
    )
    import categories as _categories_mod  # type: ignore
    import references as _references  # type: ignore
    from sync_props import active_ws_ids as _active_ws_ids  # type: ignore
    from sync_props import inactive_not_carried as _inactive_not_carried  # type: ignore
    import owned as _owned  # type: ignore
    import verified_write as _verified_write  # type: ignore

_log = logging.getLogger("gramtrans.Lib.texts")


# ===========================================================================
# Shared WS / GUID helpers (also imported by Lib/wordforms.py)
# ===========================================================================
#
# Kept here (not in ws_mapping.py, a frozen 024 reuse seam) so the 026 walk is
# self-contained. `wordforms.py` imports these by name — a single definition of
# the WS gate + GUID reader across both 026 modules.

def _is_dotnet_object(obj) -> bool:
    """True iff `obj` is a live .NET/LCM object (a pythonnet `System.Object`).

    Why this exists. Several helpers branch between the LIVE LCM surface (cast
    through an `SIL.LCModel` interface) and a duck-typed offline fake. Writing
    that branch as ``try: from SIL.LCModel import X / except: <fake path>``
    keys it on whether the ASSEMBLIES ARE LOADABLE in this process -- not on
    what kind of object is actually in hand. That is wrong whenever both are
    true at once: in a unit-test process where anything has already imported
    flexicon (which loads pythonnet + the LCM assemblies), the import succeeds,
    the fake path becomes unreachable, and every duck-typed fake falls off the
    end of the LCM path as "not an analysis" / "no evaluation".

    Branch on the OBJECT instead. Returns False when pythonnet/`System` is not
    importable at all (host-free offline) and for any pure-Python object.
    Never raises."""
    try:
        import System  # noqa: PLC0415 -- lazy; absent host-free
    except Exception:  # noqa: BLE001
        return False
    try:
        return isinstance(obj, System.Object)
    except Exception:  # noqa: BLE001
        return False


def _guid_str(obj) -> str:
    """Lower-cased GUID string for a source/target object, or "".

    Mirrors `categories._guid_str_from`: raw LCM object → cast via ICmObject;
    flexicon wrapper → cast its `._obj`; duck-typed test fake → `.guid`/`.Guid`
    attribute. Never raises.
    """
    if obj is None:
        return ""
    try:
        from SIL.LCModel import ICmObject  # lazy — absent in unit tests
    except Exception:
        ICmObject = None
    if ICmObject is not None:
        try:
            return str(ICmObject(obj).Guid).lower()
        except Exception:
            pass
        inner = getattr(obj, "_obj", None)
        if inner is not None:
            try:
                return str(ICmObject(inner).Guid).lower()
            except Exception:
                pass
    for attr in ("guid", "Guid"):
        val = getattr(obj, attr, None)
        if val:
            return str(val).lower()
    return ""


def _report_drop(dropped, ctx, owner_kind, owner_guid, field_name, reason,
                 item_name="", item_guid="", owner_label="") -> None:
    """One never-silent loss record (non-safe surface: failure/absent ops
    with work pending must reach dropped/exec_skips, never a bare return)."""
    _categories_mod._append_dropped_once_or_exec_skip(
        dropped, DroppedItemRecord(
            owner_kind=owner_kind, owner_guid=owner_guid or "?",
            owner_label=owner_label, field_name=field_name,
            item_name=item_name, item_guid=item_guid, reason=reason),
        ctx, category=GrammarCategory.TEXTS)


def _report_inventory_drop_once(dropped, ctx, key, reason,
                                owner_kind="WritingSystems", owner_guid="?",
                                field_name="WritingSystems",
                                item_name="", owner_label="") -> None:
    """Inventory/helper failure, once per run: the helpers are called
    per segment/field/text, and the exec_skips sink does not dedup -- one
    record per run carries the loss; per-item losses report at their own
    sites. Without a ctx there is no run state to dedup on, so the record
    is reported on every call rather than lost."""
    if ctx is not None:
        seen = getattr(ctx, "_ws_inventory_reported", None)
        if seen is None:
            seen = set()
            try:
                object.__setattr__(ctx, "_ws_inventory_reported", seen)
            except Exception:
                seen = None  # frozen ctx: report each time rather than lose it
        if seen is not None:
            if key in seen:
                return
            seen.add(key)
    _report_drop(dropped, ctx, owner_kind, owner_guid, field_name, reason,
                 item_name=item_name, owner_label=owner_label)


def source_handle_to_id(source) -> dict:
    """Best-effort ``{ws_handle: ws_id}`` for the source project.

    Reuses references._project_handle_to_id (the codebase's one WS-resolver
    reader). Returns {} on any failure — callers then key strings by raw
    handle, which still round-trips for identity WS maps.
    """
    return _references._project_handle_to_id(source, include_stored_inactive=True)


def target_ws_ids(target, dropped=None, ctx=None) -> frozenset:
    """Set of writing-system Id strings registered in the target project.

    Empty frozenset on any failure — callers treat an empty set as "cannot
    prove unmapped" and keep the string (fail-open on the gate is safe; the
    live target's own ApplySyncableProperties silently skips a truly absent WS,
    and the offline census is the backstop). A NON-empty set enables the strict
    FR-020 gate (an id not in the set is dropped + reported).
    """
    ws_ops = getattr(target, "WritingSystems", None)
    if ws_ops is None:
        # No inventory surface at all: fail-open by design (see docstring)
        # -- not a failure. A present-but-broken inventory reports below.
        return frozenset()
    try:
        return frozenset(str(ws.Id) for ws in (ws_ops.GetAll() or []) if getattr(ws, "Id", None))
    except Exception as exc:  # noqa: BLE001 -- reported, gate fail-open
        _report_inventory_drop_once(
            dropped, ctx, "target_ws_ids_failed",
            "target writing-system inventory could not be read, so the "
            "writing-system gate cannot prove mapped strings will land: "
            f"{type(exc).__name__}: {exc}")
        return frozenset()


def gate_ws_id(src_id: str, ws_map: dict, tgt_ws_ids: frozenset):
    """Return the target WS Id a source WS Id maps to, or None when unmapped.

    `ws_map` is the ``{source_ws_id: target_ws_id}`` dict
    (`ws_mapping.to_ws_map_dict`); identity when a source id is absent. A mapped
    id absent from a NON-empty `tgt_ws_ids` is unmapped (None) — this is the
    exact case `ApplySyncableProperties`/the setter would silently skip
    (FR-020). When `tgt_ws_ids` is empty (target WS inventory unavailable), the
    gate is a no-op and the mapped id is returned as-is.
    """
    tgt_id = ws_map.get(src_id, src_id) if ws_map else src_id
    if tgt_ws_ids and tgt_id not in tgt_ws_ids:
        return None
    return tgt_id


def _report_ws_not_mapped(dropped, *, owner_kind, owner_guid, owner_label,
                          field_name, text, ctx=None):
    record = DroppedItemRecord(
        owner_kind=owner_kind,
        owner_guid=owner_guid or "?",
        owner_label=owner_label,
        field_name=field_name,
        item_name=str(text)[:60],
        item_guid="",
        reason="writing system not mapped",
    )
    _categories_mod._append_dropped_once_or_exec_skip(
        dropped, record, context=ctx, category=GrammarCategory.TEXTS)


def capture_per_ws(getter, obj, source, ws_map, tgt_ws_ids, *,
                   owner_kind, owner_guid, owner_label, field_name, dropped,
                   ctx=None):
    """WS-gated capture of a per-writing-system string field into
    ``{source_ws_id: text}`` (source-truthful keying; apply translates via
    ws_map).

    `getter(obj, ws_handle) -> str|None` is a flexicon per-WS getter
    (e.g. `Segments.GetFreeTranslation`). Iterates the source project's writing
    systems; for each non-empty slot, gates the (mapped) WS Id against the
    target inventory. An unmappable WS yields exactly one `DroppedItemRecord`
    (reason "writing system not mapped", FR-020) and that slot alone is skipped.
    Never raises — but a failure is reported, not treated as an empty
    slot: a thrown getter / WS inventory means the field could not be
    read, which reaches dropped/exec_skips once per field.
    """
    out: dict = {}
    ws_ops = getattr(source, "WritingSystems", None)
    if ws_ops is None:
        # No source inventory surface: nothing to iterate (partial/stub
        # surface). A present-but-broken inventory reports below.
        return out

    def _report_read_failed(exc):
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped,
            DroppedItemRecord(
                owner_kind=owner_kind, owner_guid=owner_guid or "?",
                owner_label=owner_label, field_name=field_name,
                item_name="", item_guid="",
                reason=(f"{field_name} could not be read from the source: "
                        f"{type(exc).__name__}: {exc}")),
            ctx, category=GrammarCategory.TEXTS)

    # Issue #305: include stored-but-inactive source WSs; an unmapped/
    # SKIPped inactive slot is reported once per WS (ws_usage_losses),
    # not once per segment field. A broken inventory still reports here
    # (the sync_props fallback would degrade silently to active-only).
    try:
        _getter = getattr(ws_ops, "GetAllInStore", None)
        ws_list = list((_getter() if callable(_getter)
                        else ws_ops.GetAll()) or [])
    except Exception as exc:
        _report_read_failed(exc)
        return out
    src_active_ids = _active_ws_ids(source)
    for ws in ws_list:
        src_id = getattr(ws, "Id", None)
        handle = getattr(ws, "Handle", None)
        if not src_id:
            continue
        if _inactive_not_carried(str(src_id), src_active_ids, ws_map):
            continue
        try:
            text = getter(obj, handle)
        except Exception as exc:
            _report_read_failed(exc)
            text = None
        if not text or text in ("***",):
            continue
        if gate_ws_id(str(src_id), ws_map, tgt_ws_ids) is None:
            _report_ws_not_mapped(
                dropped, owner_kind=owner_kind, owner_guid=owner_guid,
                owner_label=owner_label, field_name=field_name, text=text,
                ctx=ctx)
            continue
        out[str(src_id)] = text
    return out


def capture_vernacular(text, source, ws_map, tgt_ws_ids, *,
                       owner_kind, owner_guid, owner_label, field_name, dropped,
                       ctx=None):
    """WS-gated capture of a single default-vernacular string into
    ``{source_ws_id: text}`` (for getters like `Segments.GetBaselineText` that
    return one vernacular string and take no WS handle).

    Keys the string under the source's default vernacular WS Id and gates it
    (FR-020). An unmappable vernacular WS yields one DroppedItemRecord."""
    if not text or text in ("***",):
        return {}
    failures: list = []
    src_id = _default_vern_id(source, _failure_out=failures)
    if not src_id:
        # Text present but no vernacular WS to key it under: the string is
        # lost -- report it (with the read failure, when there was one).
        detail = f": {failures[0]}" if failures else ""
        _report_drop(
            dropped, ctx, owner_kind, owner_guid, field_name,
            f"{field_name} could not be captured: source default "
            f"vernacular writing system is unavailable{detail}",
            item_name=str(text)[:60], owner_label=owner_label)
        return {}
    if gate_ws_id(str(src_id), ws_map, tgt_ws_ids) is None:
        _report_ws_not_mapped(
            dropped, owner_kind=owner_kind, owner_guid=owner_guid,
            owner_label=owner_label, field_name=field_name, text=text, ctx=ctx)
        return {}
    return {str(src_id): text}


def _default_vern_id(project, *, _failure_out=None) -> str:
    """Source default vernacular WS Id ("" on failure).

    Read failures are appended to `_failure_out` (when supplied) so the
    caller can carry them into its dropped/exec_skips record -- a failure
    recovered by the inventory fallback is not reported."""
    read_err = None
    try:
        tag_name = project.GetDefaultVernacularWS()
        # flexicon returns (language-tag, name); the tag is the Id.
        if isinstance(tag_name, (tuple, list)) and tag_name:
            return str(tag_name[0])
        if tag_name:
            return str(tag_name)
    except Exception as exc:  # noqa: BLE001 -- fallback below
        read_err = exc
    # Fallback: first vernacular WS in the inventory.
    ws_ops = getattr(project, "WritingSystems", None)
    if ws_ops is not None:
        try:
            for ws in (ws_ops.GetAll() or []):
                if getattr(ws, "IsVernacular", True) and getattr(ws, "Id", None):
                    return str(ws.Id)
        except Exception as exc:  # noqa: BLE001
            read_err = read_err or exc
    if _failure_out is not None and read_err is not None:
        _failure_out.append(f"{type(read_err).__name__}: {read_err}")
    return ""


def id_to_handle(project, dropped=None, ctx=None) -> dict:
    """``{ws_id: ws_handle}`` for a project (apply-time WS-handle lookup)."""
    ws_ops = getattr(project, "WritingSystems", None)
    if ws_ops is None:
        return {}  # no inventory surface: fail-open, as target_ws_ids
    try:
        return {str(ws.Id): ws.Handle for ws in (ws_ops.GetAll() or []) if getattr(ws, "Id", None)}
    except Exception as exc:  # noqa: BLE001 -- reported once per run
        _report_inventory_drop_once(
            dropped, ctx, "id_to_handle_failed",
            "target writing-system handles could not be read, so "
            "per-writing-system strings cannot be written to their "
            f"writing systems: {type(exc).__name__}: {exc}")
        return {}


# ===========================================================================
# Genre reference field spec (IText.GenresRC -> LangProject.GenreListOA)
# ===========================================================================
#
# Not in references.REFERENCE_FIELD_MAP (that table is the 024 lexical closure).
# Built here as a standalone spec threaded through the shared resolver so genre
# creation reuses the SAME create-time concept<->GUID discipline (R6, FR-005).
# [PROBE] the exact list accessor (GenreListOA) on the live surface — research
# R6 target-list-accessor probe (T039).

def _genre_spec() -> ReferenceFieldSpec:
    return ReferenceFieldSpec(
        owner_class="Text",
        field_name="GenresRC",
        cardinality=ReferenceCardinality.COLLECTION,
        target_list_path=lambda target: target.Cache.LangProject.GenreListOA,
        hierarchical=True,
    )


# ===========================================================================
# Text-markup tag reference field spec (ITextTag.TagRA -> LangProject.
# TextMarkupTagsOA) — US5, FR-017, R6
# ===========================================================================
#
# Like the genre spec, a standalone ReferenceFieldSpec threaded through the
# shared 024 resolver so tag creation reuses the SAME create-time concept<->GUID
# discipline (create-allowed, GUID-preserving). Target-list accessor
# `LangProject.TextMarkupTagsOA` confirmed on the live LCM surface via FLExTools
# MCP (2026-07-12); the per-segment ITextTag write path itself has no flexicon
# wrapper and is reached raw (R6 [PROBE] carried to T039).

def _tag_spec() -> ReferenceFieldSpec:
    return ReferenceFieldSpec(
        owner_class="TextTag",
        field_name="TagRA",
        cardinality=ReferenceCardinality.ATOMIC,
        target_list_path=lambda target: target.Cache.LangProject.TextMarkupTagsOA,
        hierarchical=True,
    )


def _source_text_tags(source, text, *, dropped=None, ctx=None,
                      text_guid="?", text_label="") -> list:
    """Return the source text's `ITextTag` objects (US5), or [].

    Prefers a duck-typed `text.tags` (the offline fake shape). Production reaches
    the raw LCM surface: `TextOperations.GetContents(text)` -> `IStText.TagsOC`
    (no flexicon wrapper exists for text-markup tags). Never raises. On read
    failure, reports once via `dropped` or `ctx._exec_skips` when wired."""
    tags = getattr(text, "tags", None)
    if tags is not None:
        try:
            return list(tags)
        except Exception as e:
            _log.warning(
                "texts.plan: tags of text %s could not be read: %s: %s",
                text_guid, type(e).__name__, e)
            _categories_mod._append_dropped_once_or_exec_skip(
                dropped,
                DroppedItemRecord(
                    owner_kind="Text", owner_guid=text_guid or "?",
                    owner_label=text_label,
                    field_name="TagsOC",
                    item_name=text_label or "", item_guid="",
                    reason=("text-markup tags could not be read from the "
                            f"source: {type(e).__name__}: {e}"),
                ),
                ctx,
                category=GrammarCategory.TEXTS,
            )
            return []
    text_ops = getattr(source, "Texts", None)
    get_contents = (
        getattr(text_ops, "GetContents", None) if text_ops is not None else None)
    if not callable(get_contents):
        _report_drop(
            dropped, ctx, "Text", text_guid, "TagsOC",
            "text-markup tags could not be read from the source: no "
            "Texts.GetContents operations surface",
            item_name=text_label or "", owner_label=text_label)
        return []
    try:
        contents = get_contents(text)
    except Exception as e:
        _log.warning(
            "texts.plan: text contents of %s could not be read for tags: %s: %s",
            text_guid, type(e).__name__, e)
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped,
            DroppedItemRecord(
                owner_kind="Text", owner_guid=text_guid or "?",
                owner_label=text_label,
                field_name="TagsOC",
                item_name=text_label or "", item_guid="",
                reason=("text contents could not be read for markup tags: "
                        f"{type(e).__name__}: {e}"),
            ),
            ctx,
            category=GrammarCategory.TEXTS,
        )
        return []
    tags_oc = getattr(contents, "TagsOC", None) if contents is not None else None
    if tags_oc is None:
        _report_drop(
            dropped, ctx, "Text", text_guid, "TagsOC",
            "text-markup tags could not be read from the source: text "
            "contents carry no TagsOC collection",
            item_name=text_label or "", owner_label=text_label)
        return []
    try:
        return list(tags_oc)
    except Exception as e:
        _log.warning(
            "texts.plan: TagsOC of text %s could not be read: %s: %s",
            text_guid, type(e).__name__, e)
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped,
            DroppedItemRecord(
                owner_kind="Text", owner_guid=text_guid or "?",
                owner_label=text_label,
                field_name="TagsOC",
                item_name=text_label or "", item_guid="",
                reason=("text-markup tag collection could not be read: "
                        f"{type(e).__name__}: {e}"),
            ),
            ctx,
            category=GrammarCategory.TEXTS,
        )
        return []


def _tag_ra(tag, attr):
    """Read `ITextTag.<attr>` (`TagRA`/`BeginSegmentRA`) -> `(value, exc)`.

    Both properties are defined on `ITextTag` only; a proxy typed as a base
    interface hides them, so a None/absent read on a live .NET object falls
    back to an explicit `ITextTag` cast (the GenresRC idiom). A genuinely
    unset reference reads back None with `exc=None` — nothing to reproduce.
    A read that RAISES (directly or through the cast) returns the exception
    so the caller reports it instead of silently skipping the tag."""
    try:
        val = getattr(tag, attr, None)
    except Exception as e:  # noqa: BLE001 -- cast fallback / report below
        val, read_err = None, e
    else:
        if val is not None:
            return val, None
        read_err = None
    if not _is_dotnet_object(tag):
        return val, read_err
    try:
        from SIL.LCModel import ITextTag  # lazy -- absent offline
        return getattr(ITextTag(tag), attr, None), None
    except Exception as e:  # noqa: BLE001 -- reported by the caller
        return None, read_err or e


def _report_tag_ra_failure(dropped, ctx, tag, attr, exc, text_label=""):
    _report_drop(
        dropped, ctx, "TextTag", _guid_str(tag), attr,
        f"segment text-markup tag {attr} could not be read from the "
        f"source, so the tag was not reproduced: "
        f"{type(exc).__name__}: {exc}",
        item_name=text_label or "", owner_label=text_label)


def _tags_by_begin_segment(source, text, *, dropped=None, ctx=None,
                           text_guid="?", text_label="") -> dict:
    """Group the text's tags by their begin-segment source GUID (US5).

    A tag with no `TagRA` (no referenced possibility) is skipped — nothing
    to reproduce. A tag whose `TagRA`/`BeginSegmentRA` cannot be READ is
    reported (dropped/exec_skips), never silently skipped as if unset."""
    out: dict = {}
    for tag in _source_text_tags(
            source, text, dropped=dropped, ctx=ctx,
            text_guid=text_guid, text_label=text_label):
        tag_ra, exc = _tag_ra(tag, "TagRA")
        if exc is not None:
            _report_tag_ra_failure(dropped, ctx, tag, "TagRA", exc, text_label)
            continue
        if tag_ra is None:
            continue
        begin, exc = _tag_ra(tag, "BeginSegmentRA")
        if exc is not None:
            _report_tag_ra_failure(
                dropped, ctx, tag, "BeginSegmentRA", exc, text_label)
            continue
        out.setdefault(_guid_str(begin), []).append(tag)
    return out


def _decide_segment_tags(tags, source, target, resolver_cache, dropped, ctx=None):
    """Resolve each tag's `TagRA` possibility via the shared resolver →
    tuple[ReferenceDecision] (US5, FR-017).

    Create-allowed (a tag absent from the target list is CREATEd, GUID-
    preserving); an unresolvable tag (target list absent) is a REPORT_DROPPED
    decision carrying its own DroppedItemRecord. Never raises. Never silent:
    a tag whose possibility cannot be decided appends a DroppedItemRecord (or
    an exec_skip when `dropped` is absent but `ctx._exec_skips` is wired).

    Returns `(decisions, source_tag_guids)` — the second tuple is positionally
    parallel to the first and carries each owning source `ITextTag`'s OWN GUID
    (033), which the decision itself does not (it identifies the referenced
    possibility).
    """
    if not tags:
        return (), ()
    spec = _tag_spec()
    decisions = []
    src_guids = []
    for tag in tags:
        # Same cast fallback as _tags_by_begin_segment: a TagRA hidden by a
        # base-interface proxy must not read as unset here and silently
        # drop a tag the grouping step already accepted.
        poss, exc = _tag_ra(tag, "TagRA")
        if exc is not None:
            _report_tag_ra_failure(dropped, ctx, tag, "TagRA", exc)
            continue
        if poss is None:
            continue
        tag_guid = _guid_str(tag)
        try:
            decision = _references.decide_reference(
                poss, target, spec, resolver_cache, source=source,
                owner_guid=tag_guid, owner_label="", dropped=dropped,
                context=ctx)  # #286: ws_map for relocation prediction
        except Exception as e:
            _log.warning(
                "texts.plan: segment tag %s could not be decided: %s: %s",
                tag_guid, type(e).__name__, e)
            _categories_mod._append_dropped_once_or_exec_skip(
                dropped,
                DroppedItemRecord(
                    owner_kind="TextTag", owner_guid=tag_guid or "?", owner_label="",
                    field_name=spec.field_name,
                    item_name=_references._item_label(poss),
                    item_guid=_guid_str(poss),
                    reason=("segment text-markup tag could not be resolved against "
                            f"the target: {type(e).__name__}: {e}"),
                ),
                ctx,
                category=GrammarCategory.TEXTS,
            )
            continue
        if decision is None:
            continue
        decisions.append(decision)
        src_guids.append(tag_guid)
    return tuple(decisions), tuple(src_guids)


def _text_disposition(target, src_guid: str, title: str, source=None, source_text=None,
                      *, all_targets=None, dropped=None, ctx=None,
                      text_guid: str = "", text_label: str = ""):
    """ADD / UPDATE-shaped disposition for one source text (FR-021).

    GUID match against the target's texts first, else a title match
    (`Texts.Find(title)`) when the text has a title. Untitled texts (empty
    title — the common shape for glossed/interlinear practice texts) can
    never match by title, so a titled-only fallback silently re-CREATEs them
    on every Move (non-idempotent). For an empty title, fall back to a
    STRUCTURAL FINGERPRINT match instead: (paragraph count, hash of the
    text's first non-empty baseline string) against each existing target
    text's own fingerprint (`_text_fingerprint`). A match → UPDATE
    (non-destructive re-run, never a duplicate); no match → ADD (modeled as
    CREATE). Returns (action, target_guid_or_None).

    When `all_targets` is supplied (plan_texts pre-load), target `GetAll` is
    not called again. Inventory read failures are reported once in
    `plan_texts`; per-text `Find` failures are reported here.
    """
    text_ops = getattr(target, "Texts", None)
    if text_ops is None:
        _report_drop(
            dropped, ctx, "Text", text_guid or src_guid, "TextsOC",
            "target text inventory is unavailable (no Texts operations), "
            "so an already-reproduced text cannot be recognised and may "
            "be duplicated",
            item_name=text_label or title or "",
            owner_label=text_label or title or "")
        return ReferenceAction.CREATE, None
    if all_targets is None:
        try:
            all_targets = list(text_ops.GetAll() or [])
        except Exception as e:
            _log.warning(
                "texts.plan: target text inventory could not be read: %s: %s",
                type(e).__name__, e)
            _categories_mod._append_dropped_once_or_exec_skip(
                dropped,
                DroppedItemRecord(
                    owner_kind="Text", owner_guid=text_guid or src_guid or "?",
                    owner_label=text_label or title or "",
                    field_name="TextsOC",
                    item_name=text_label or title or "", item_guid="",
                    reason=("target text inventory could not be read: "
                            f"{type(e).__name__}: {e}"),
                ),
                ctx,
                category=GrammarCategory.TEXTS,
            )
            all_targets = []
    # GUID-first identity.
    for t in all_targets:
        if _guid_str(t) == src_guid:
            return ReferenceAction.UPDATE, src_guid
    if title:
        # Title fallback (GUID not preserved by a prior run).
        find = getattr(text_ops, "Find", None)
        if find is not None:
            try:
                match = find(title)
            except Exception as e:
                _log.warning(
                    "texts.plan: target Find(%r) failed for text %s: %s: %s",
                    title, src_guid, type(e).__name__, e)
                _categories_mod._append_dropped_once_or_exec_skip(
                    dropped,
                    DroppedItemRecord(
                        owner_kind="Text",
                        owner_guid=text_guid or src_guid or "?",
                        owner_label=text_label or title or "",
                        field_name="Find",
                        item_name=title or "", item_guid="",
                        reason=("target text lookup by title failed: "
                                f"{type(e).__name__}: {e}"),
                    ),
                    ctx,
                    category=GrammarCategory.TEXTS,
                )
                match = None
            if match is not None:
                return ReferenceAction.UPDATE, _guid_str(match)
    else:
        # Empty title: no name to match on. Fall back to a structural
        # fingerprint so an untitled source text still matches the target
        # text a prior Move already reproduced (idempotency).
        src_fp = (_text_fingerprint(
            source, source_text, dropped=dropped, ctx=ctx, side="source",
            text_guid=text_guid or src_guid, text_label=text_label)
            if source is not None else None)
        if src_fp is not None:
            for t in all_targets:
                if _text_fingerprint(
                        target, t, dropped=dropped, ctx=ctx, side="target",
                        text_guid=_guid_str(t),
                        text_label=text_label) == src_fp:
                    return ReferenceAction.UPDATE, _guid_str(t)
    return ReferenceAction.CREATE, None


def _text_fingerprint(project, text, *, dropped=None, ctx=None, side="",
                      text_guid="", text_label="") -> Optional[tuple]:
    """Structural fingerprint for one text: (paragraph count, sha1 of its
    first non-empty baseline string), or None when there is nothing to
    fingerprint (no baseline text found anywhere in the text).

    Used by `_text_disposition`'s empty-title fallback to recognize a target
    text a prior Move already reproduced, when the source text carries no
    title to match on (empty/blank-titled glossed/interlinear practice
    texts — finding #2's non-idempotency). Prefers a segment's baseline text
    (`Segments.GetBaselineText`, the live content for interlinear texts);
    falls back to the paragraph's own `Contents` (`Paragraphs.GetText`) when
    the text has no segments yet. Never raises.

    A read FAILURE is not a blank text: it is reported once per run per
    (side, field) via dropped/exec_skips — a fingerprint that could not be
    read cannot recognise an already-reproduced untitled text, so the
    disposition may duplicate it. The search still continues past a failed
    segment/paragraph, and a genuinely blank text still returns None
    unreported. An absent Paragraphs/Segments surface is not a failed read
    (partial/stub surface, as in `target_ws_ids`/`id_to_handle`)."""
    if project is None or text is None:
        return None
    para_ops = getattr(project, "Paragraphs", None)
    if para_ops is None:
        return None
    owner_guid = text_guid or _guid_str(text)
    reported: set = set()

    def _report(field_name, exc):
        if field_name in reported:
            return
        reported.add(field_name)
        _log.warning(
            "texts.plan: %s fingerprint %s of text %s could not be read: "
            "%s: %s", side or "text", field_name, owner_guid,
            type(exc).__name__, exc)
        _report_inventory_drop_once(
            dropped, ctx, f"text_fingerprint_{side}_{field_name}_failed",
            f"{side + ' ' if side else ''}text fingerprint could not be "
            f"read ({field_name}), so an already-reproduced untitled text "
            f"cannot be recognised and may be duplicated: "
            f"{type(exc).__name__}: {exc}",
            owner_kind="Text", owner_guid=owner_guid or "?",
            field_name=field_name,
            item_name=text_label or "", owner_label=text_label or "")

    try:
        paras = list(para_ops.GetAll(text) or [])
    except Exception as e:  # noqa: BLE001 -- reported; no fingerprint
        _report("Paragraphs", e)
        return None
    seg_ops = getattr(project, "Segments", None)
    first_text = ""
    for para in paras:
        if seg_ops is not None:
            try:
                segs = list(seg_ops.GetAll(para) or [])
            except Exception as e:  # noqa: BLE001 -- reported; para fallback
                _report("Segments", e)
                segs = []
            for seg in segs:
                baseline = _safe(
                    lambda s=seg: seg_ops.GetBaselineText(s),
                    on_error=lambda e: _report("BaselineText", e))
                if baseline and baseline.strip():
                    first_text = baseline.strip()
                    break
        if first_text:
            break
        para_text = _safe(
            lambda p=para: para_ops.GetText(p),
            on_error=lambda e: _report("Contents", e))
        if para_text and para_text.strip():
            first_text = para_text.strip()
            break
    if not first_text:
        # No baseline text anywhere -- nothing distinctive to fingerprint;
        # matching on paragraph count alone would risk merging unrelated
        # blank texts, so decline to fingerprint-match at all.
        return None
    return (len(paras), hashlib.sha1(first_text.encode("utf-8")).hexdigest())


def _source_genres(source, source_text) -> list:
    """Every genre on a source text's `GenresRC`, as a list. Raises on failure.

    Issue #161: uses flexicon `Texts.GetGenres` (4.9.0+), which reads the whole
    reference collection. `Texts.GetGenre` must NOT be used: it calls the LINQ
    extension `FirstOrDefault()`, which pythonnet does not expose, so it raises
    `AttributeError` live on every text that has a genre (and it returned only
    the first genre anyway). On a flexicon older than 4.9.0, where `GetGenres`
    is absent, the raw `IText.GenresRC` collection is read instead -- the same
    data `GetGenres` returns."""
    text_ops = getattr(source, "Texts", None)
    get_genres = getattr(text_ops, "GetGenres", None)
    if callable(get_genres):
        return list(get_genres(source_text) or [])
    coll = getattr(source_text, "GenresRC", None)
    if coll is None:
        from SIL.LCModel import IText  # lazy -- absent offline
        coll = IText(source_text).GenresRC
    return list(coll)


def _decide_genres(source_text, source, target, resolver_cache, dropped, ctx=None):
    """Resolve `GenresRC` via the shared resolver → tuple[ReferenceDecision].

    Each source genre possibility is decided (LINK/CREATE/UPDATE/REPORT_DROPPED)
    against `LangProject.GenreListOA`; a shared cache dedups genres reused across
    texts (FR-005). Never raises. Never silent (issue #161): a text whose genres
    cannot be read, or a genre the resolver cannot decide, appends a
    DroppedItemRecord; a genre that cannot resolve is a REPORT_DROPPED decision
    carrying its own DroppedItemRecord.
    """
    spec = _genre_spec()
    decisions = []
    text_guid = _guid_str(source_text) or "?"
    try:
        genres = _source_genres(source, source_text)
    except Exception as e:
        _log.warning("texts.plan: genres of text %s could not be read: %s: %s",
                     text_guid, type(e).__name__, e)
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped,
            DroppedItemRecord(
                owner_kind="Text", owner_guid=text_guid, owner_label="",
                field_name=spec.field_name, item_name="", item_guid="",
                reason=f"text genres could not be read from the source: "
                       f"{type(e).__name__}: {e}",
            ),
            ctx,
            category=GrammarCategory.TEXTS,
        )
        return ()
    for g in genres:
        try:
            decision = _references.decide_reference(
                g, target, spec, resolver_cache, source=source,
                owner_guid=text_guid, owner_label="", dropped=dropped,
                context=ctx)  # #286: ws_map for relocation prediction
        except Exception as e:
            _log.warning("texts.plan: genre %s of text %s could not be decided: %s: %s",
                         _guid_str(g), text_guid, type(e).__name__, e)
            _categories_mod._append_dropped_once_or_exec_skip(
                dropped,
                DroppedItemRecord(
                    owner_kind="Text", owner_guid=text_guid, owner_label="",
                    field_name=spec.field_name, item_name=_references._item_label(g),
                    item_guid=_guid_str(g),
                    reason=("text genre could not be resolved against the target: "
                            f"{type(e).__name__}: {e}"),
                ),
                ctx,
                category=GrammarCategory.TEXTS,
            )
            continue
        if decision is None:
            continue
        decisions.append(decision)
    return tuple(decisions)


def _walk_paragraphs(source_text, source, target, ctx, ws_map, tgt_ws_ids,
                     resolver_cache, dropped, text_guid, text_label,
                     tags_by_seg=None):
    """Walk the text's paragraphs → tuple[ParagraphPlan] with WS-gated content.

    For each paragraph: capture its baseline text (per-WS) and walk its segments
    (`Segments.GetAll`), building `SegmentPlan`s with WS-gated baseline /
    free+literal translation / notes (FR-002/003/004/020). Each segment's
    human-evaluated analyses + `AnalysesRS` alignment are delegated to
    `Lib/wordforms.py` (US2, T025). Per-segment text-markup tag references
    (US5, FR-017) are resolved via `_decide_segment_tags` against the tags that
    begin at that segment (`tags_by_seg`)."""
    if __package__:
        from . import wordforms as _wordforms
    else:  # pragma: no cover
        import wordforms as _wordforms  # type: ignore

    tags_by_seg = tags_by_seg or {}
    para_plans: List[ParagraphPlan] = []
    seg_ops = getattr(source, "Segments", None)
    para_ops = getattr(source, "Paragraphs", None)
    paragraphs: List = []
    para_read_err = None
    get_paras = getattr(getattr(source, "Texts", None), "GetParagraphs", None)
    if callable(get_paras):
        try:
            paragraphs = list(get_paras(source_text) or [])
        except Exception as e:
            para_read_err = e
    if para_read_err is not None:
        if para_ops is not None:
            get_all = getattr(para_ops, "GetAll", None)
            if callable(get_all):
                try:
                    paragraphs = list(get_all(source_text) or [])
                    para_read_err = None
                except Exception as e:
                    para_read_err = e
        if para_read_err is not None:
            _log.warning(
                "texts.plan: paragraphs of text %s could not be read: %s: %s",
                text_guid, type(para_read_err).__name__, para_read_err)
            _categories_mod._append_dropped_once_or_exec_skip(
                dropped,
                DroppedItemRecord(
                    owner_kind="Text", owner_guid=text_guid or "?", owner_label=text_label,
                    field_name="Paragraphs",
                    item_name=text_label or "", item_guid="",
                    reason=("text paragraphs could not be read from the source: "
                            f"{type(para_read_err).__name__}: {para_read_err}"),
                ),
                ctx,
                category=GrammarCategory.TEXTS,
            )
            return tuple(para_plans)

    for para in paragraphs:
        para_guid = _guid_str(para)
        para_baseline = capture_per_ws(
            lambda o, h: para_ops.GetText(o, h), para, source, ws_map, tgt_ws_ids,
            owner_kind="StTxtPara", owner_guid=para_guid, owner_label=text_label,
            field_name="Contents", dropped=dropped, ctx=ctx,
        ) if para_ops else {}

        seg_plans: List[SegmentPlan] = []
        segments: List = []
        if seg_ops is not None:
            get_all = getattr(seg_ops, "GetAll", None)
            if callable(get_all):
                try:
                    segments = list(get_all(para) or [])
                except Exception as e:
                    _log.warning(
                        "texts.plan: segments of paragraph %s could not be read: %s: %s",
                        para_guid, type(e).__name__, e)
                    _categories_mod._append_dropped_once_or_exec_skip(
                        dropped,
                        DroppedItemRecord(
                            owner_kind="StTxtPara", owner_guid=para_guid or "?",
                            owner_label=text_label,
                            field_name="Segments",
                            item_name=text_label or "", item_guid="",
                            reason=("paragraph segments could not be read from the "
                                    f"source: {type(e).__name__}: {e}"),
                        ),
                        ctx,
                        category=GrammarCategory.TEXTS,
                    )
                    segments = []
        for seg in segments:
            seg_guid = _guid_str(seg)
            def _baseline_failed(exc, _guid=seg_guid):
                _categories_mod._append_dropped_once_or_exec_skip(
                    dropped,
                    DroppedItemRecord(
                        owner_kind="Segment", owner_guid=_guid or "?",
                        owner_label=text_label, field_name="BaselineText",
                        item_name=text_label or "", item_guid="",
                        reason=("segment baseline could not be read from "
                                f"the source: {type(exc).__name__}: {exc}")),
                    ctx, category=GrammarCategory.TEXTS)
            baseline_text = (_safe(lambda: seg_ops.GetBaselineText(seg),
                                   on_error=_baseline_failed)
                             if seg_ops else None)
            baseline = capture_vernacular(
                baseline_text, source, ws_map, tgt_ws_ids,
                owner_kind="Segment", owner_guid=seg_guid, owner_label=text_label,
                field_name="BaselineText", dropped=dropped, ctx=ctx,
            )
            free_tr = capture_per_ws(
                lambda o, h: seg_ops.GetFreeTranslation(o, h), seg, source, ws_map, tgt_ws_ids,
                owner_kind="Segment", owner_guid=seg_guid, owner_label=text_label,
                field_name="FreeTranslation", dropped=dropped, ctx=ctx,
            )
            lit_tr = capture_per_ws(
                lambda o, h: seg_ops.GetLiteralTranslation(o, h), seg, source, ws_map, tgt_ws_ids,
                owner_kind="Segment", owner_guid=seg_guid, owner_label=text_label,
                field_name="LiteralTranslation", dropped=dropped, ctx=ctx,
            )
            notes = _capture_notes(seg, seg_ops, source, ws_map, tgt_ws_ids,
                                   seg_guid, text_label, dropped, ctx=ctx)

            # US2 delegation (T025): human-evaluated analyses + alignment.
            analyses = tuple(_wordforms.plan_analyses(
                seg, source, target, ctx, resolver_cache, dropped))
            alignment = tuple(_wordforms.plan_alignment(seg, ctx, dropped))

            # US5 (T034): per-segment text-markup tag references.
            tag_decisions, tag_source_guids = _decide_segment_tags(
                tags_by_seg.get(seg_guid, ()), source, target,
                resolver_cache, dropped, ctx=ctx)

            seg_plans.append(SegmentPlan(
                source_guid=seg_guid,
                baseline=baseline,
                free_translation=free_tr,
                literal_translation=lit_tr,
                notes=notes,
                analyses=analyses,
                alignment=alignment,
                tag_decisions=tag_decisions,
                tag_source_guids=tag_source_guids,
                # Issue #287: flat tag records (owner = ITextTag GUID, as
                # _decide_segment_tags stamped the decide) for Move to apply.
                reference_decisions=tuple(
                    _references.reference_decision_record(
                        "TextTag", tag_guid, _tag_spec(), decision)
                    for decision, tag_guid in zip(
                        tag_decisions, tag_source_guids)),
            ))
        para_plans.append(ParagraphPlan(
            source_guid=para_guid,
            segments=tuple(seg_plans),
            baseline=para_baseline,
        ))
    return tuple(para_plans)


def _capture_notes(seg, seg_ops, source, ws_map, tgt_ws_ids, seg_guid, text_label,
                   dropped, ctx=None):
    """WS-gated capture of a segment's notes → tuple[str] (best-alt per note).

    `Segments.GetNotes` yields note objects; each note's content is a
    multistring. We capture each note's non-empty WS slots, gating each WS
    (FR-020). A note with no mappable slot contributes nothing (its drops are
    already reported)."""
    out = []
    if seg_ops is None:
        return tuple(out)
    try:
        note_objs = list(seg_ops.GetNotes(seg) or [])
    except Exception as e:
        _log.warning(
            "texts.plan: notes of segment %s could not be read: %s: %s",
            seg_guid, type(e).__name__, e)
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped,
            DroppedItemRecord(
                owner_kind="Segment", owner_guid=seg_guid or "?",
                owner_label=text_label,
                field_name="Notes",
                item_name=text_label or "", item_guid="",
                reason=("segment notes could not be read from the "
                        f"source: {type(e).__name__}: {e}"),
            ),
            ctx,
            category=GrammarCategory.TEXTS,
        )
        return tuple(out)
    for note in note_objs:
        content = getattr(note, "Content", None) or note
        slots = _references._multistring_dict(content)
        if not slots:
            # A plain string note.
            text = note if isinstance(note, str) else None
            if text:
                out.append(text)
            continue
        s2i = source_handle_to_id(source)
        for handle, text in slots.items():
            if not text:
                continue
            src_id = s2i.get(handle, str(handle))
            if gate_ws_id(str(src_id), ws_map, tgt_ws_ids) is None:
                _report_ws_not_mapped(
                    dropped, owner_kind="Segment", owner_guid=seg_guid,
                    owner_label=text_label, field_name="Notes", text=text,
                    ctx=ctx)
                continue
            out.append(text)
    return tuple(out)


# ===========================================================================
# plan_texts (T012) / apply_texts (T013)
# ===========================================================================

def plan_texts(selection, source, target, ctx, resolver_cache, dropped) -> List:
    """US1 pure/decision pass — build one TextTransferPlan per selected text.

    See module docstring + contracts/text-structure-walk.md. MUST NOT mutate the
    target. A text with zero human-evaluated analyses still yields a full plan
    (structure + translations + notes) — the analysis layer is simply empty.
    Returns a list of `models.TextTransferPlan`.
    """
    text_ops = getattr(source, "Texts", None)
    if text_ops is None:
        _log.warning("texts.plan: source has no Texts operations surface")
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped,
            DroppedItemRecord(
                owner_kind="Text", owner_guid="?", owner_label="",
                field_name="Texts",
                item_name="", item_guid="",
                reason="source text inventory is unavailable (no Texts operations)",
            ),
            ctx,
            category=GrammarCategory.TEXTS,
        )
        return []
    picks = set(getattr(selection, "text_picks", None) or ())
    ws_map = dict(getattr(ctx, "_ws_map", None) or {})
    tgt_ws_ids = target_ws_ids(target, dropped=dropped, ctx=ctx)

    try:
        all_texts = list(text_ops.GetAll() or [])
    except Exception as e:
        _log.warning(
            "texts.plan: source text inventory could not be read: %s: %s",
            type(e).__name__, e)
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped,
            DroppedItemRecord(
                owner_kind="Text", owner_guid="?", owner_label="",
                field_name="TextsOC",
                item_name="", item_guid="",
                reason=("source text inventory could not be read: "
                        f"{type(e).__name__}: {e}"),
            ),
            ctx,
            category=GrammarCategory.TEXTS,
        )
        return []

    target_texts: Optional[list] = None
    target_text_ops = getattr(target, "Texts", None)
    if target_text_ops is not None:
        try:
            target_texts = list(target_text_ops.GetAll() or [])
        except Exception as e:
            _log.warning(
                "texts.plan: target text inventory could not be read: %s: %s",
                type(e).__name__, e)
            _categories_mod._append_dropped_once_or_exec_skip(
                dropped,
                DroppedItemRecord(
                    owner_kind="Text", owner_guid="?", owner_label="",
                    field_name="TextsOC",
                    item_name="", item_guid="",
                    reason=("target text inventory could not be read for "
                            f"disposition: {type(e).__name__}: {e}"),
                ),
                ctx,
                category=GrammarCategory.TEXTS,
            )
            target_texts = []

    plans: List[TextTransferPlan] = []
    for text in all_texts:
        src_guid = _guid_str(text)
        if picks and src_guid not in picks:
            continue

        # Feature 033: capture the owned IStText contents GUID so the target's
        # contents object is created under the SAME identity (read-only here).
        src_contents_guid = ""
        try:
            _contents = text.ContentsOA
        except AttributeError:
            _contents = None  # duck fake without the attribute: not a loss
        except Exception as e:  # noqa: BLE001 -- unreadable contents (#516)
            _contents = None
            _log.warning(
                "texts.plan: ContentsOA of text %s could not be read: %s: %s",
                src_guid, type(e).__name__, e)
            _report_plan_scalar_failure(
                field_name="ContentsOA", text_guid=src_guid, text_label="",
                reason=("text contents GUID could not be read from the source: "
                        f"{type(e).__name__}: {e}"),
                dropped=dropped, ctx=ctx)
        if _contents is not None:
            try:
                src_contents_guid = _guid_str(_contents)
            except Exception as e:  # noqa: BLE001 -- unreadable contents (#516)
                _log.warning(
                    "texts.plan: ContentsOA of text %s could not be read: %s: %s",
                    src_guid, type(e).__name__, e)
                _report_plan_scalar_failure(
                    field_name="ContentsOA", text_guid=src_guid, text_label="",
                    reason=("text contents GUID could not be read from the source: "
                            f"{type(e).__name__}: {e}"),
                    dropped=dropped, ctx=ctx)

        title = _plan_best_str(
            text_ops, text, "GetName", field_name="Name",
            text_guid=src_guid, text_label="", dropped=dropped, ctx=ctx)
        abbrev = _plan_best_str(
            text_ops, text, "GetAbbreviation", field_name="Abbreviation",
            text_guid=src_guid, text_label=title, dropped=dropped, ctx=ctx)
        is_translated = _plan_is_translated(
            text_ops, text, text_guid=src_guid, text_label=title,
            dropped=dropped, ctx=ctx)
        source_text_str = (
            _plan_best_str(
                text_ops, text, "GetSource", field_name="Source",
                text_guid=src_guid, text_label=title, dropped=dropped, ctx=ctx)
            or "")

        _n_drops_before = len(dropped) if dropped is not None else 0
        action, target_guid = _text_disposition(
            target, src_guid, title, source=source, source_text=text,
            all_targets=target_texts, dropped=dropped, ctx=ctx,
            text_guid=src_guid, text_label=title)
        genre_decisions = _decide_genres(
            text, source, target, resolver_cache, dropped, ctx=ctx)
        tags_by_seg = _tags_by_begin_segment(
            source, text, dropped=dropped, ctx=ctx,
            text_guid=src_guid, text_label=title,
        )
        paragraphs = _walk_paragraphs(
            text, source, target, ctx, ws_map, tgt_ws_ids,
            resolver_cache, dropped, src_guid, title,
            tags_by_seg=tags_by_seg,
        )
        # Issue #192: stamp this text's drops with its GUID so Move can leave
        # out the planned drops of a text it skips whole.
        if src_guid and dropped is not None:
            dropped[_n_drops_before:] = [
                dataclasses.replace(d, text_guid=src_guid)
                if dataclasses.is_dataclass(d) else d
                for d in dropped[_n_drops_before:]
            ]

        plans.append(TextTransferPlan(
            source_guid=src_guid,
            contents_guid=src_contents_guid,
            title=title,
            disposition=action,
            genre_decisions=genre_decisions,
            paragraphs=paragraphs,
            target_guid=target_guid,
            abbreviation=abbrev,
            source_text=source_text_str,
            is_translated=is_translated,
            # Issue #287: flat genre records (owner = text GUID, as
            # _decide_genres stamped the decide) for Move to apply.
            reference_decisions=tuple(
                _references.reference_decision_record(
                    "Text", src_guid or "?", _genre_spec(), decision)
                for decision in genre_decisions),
        ))
    _log.debug("plan_texts: built %d text plan(s) (picks=%d)", len(plans), len(picks))
    return plans


def _report_plan_scalar_failure(*, field_name, text_guid, text_label, reason,
                                dropped, ctx):
    """Never-silent plan-time scalar read failure (issue #516, FR-023)."""
    _categories_mod._append_dropped_once_or_exec_skip(
        dropped,
        DroppedItemRecord(
            owner_kind="Text",
            owner_guid=text_guid or "?",
            owner_label=text_label or "",
            field_name=field_name,
            item_name=text_label or "",
            item_guid="",
            reason=reason,
        ),
        ctx,
        category=GrammarCategory.TEXTS,
    )


def _plan_best_str(text_ops, text, method, *, field_name, text_guid, text_label,
                   dropped, ctx):
    """Plan-phase best-alt getter; reports read failures (never silent)."""
    fn = getattr(text_ops, method, None)
    if fn is None:
        # Absent getter is not a failed read (e.g. GetSource has no
        # flexicon wrapper live; _copy_text_source compensates at apply).
        return ""
    try:
        val = fn(text)
    except Exception as e:
        _log.warning(
            "texts.plan: %s of text %s could not be read: %s: %s",
            field_name, text_guid, type(e).__name__, e)
        _report_plan_scalar_failure(
            field_name=field_name, text_guid=text_guid, text_label=text_label,
            reason=(f"text {field_name} could not be read from the source: "
                    f"{type(e).__name__}: {e}"),
            dropped=dropped, ctx=ctx)
        return ""
    if not val or val in ("***",):
        return ""
    return str(val)


def _plan_is_translated(text_ops, text, *, text_guid, text_label, dropped, ctx):
    """Plan-phase `GetIsTranslated`; reports read failures (never silent)."""
    fn = getattr(text_ops, "GetIsTranslated", None)
    if fn is None:
        return None  # absent getter != failed read, as _plan_best_str
    try:
        return fn(text)
    except Exception as e:
        _log.warning(
            "texts.plan: IsTranslated of text %s could not be read: %s: %s",
            text_guid, type(e).__name__, e)
        _report_plan_scalar_failure(
            field_name="IsTranslated", text_guid=text_guid, text_label=text_label,
            reason=("text translation-complete flag could not be read from "
                    f"the source: {type(e).__name__}: {e}"),
            dropped=dropped, ctx=ctx)
        return None


def apply_texts(plans, source, target, ctx, tag, report_sink,
                resolver_cache, dropped) -> dict:
    """US1 Move-mode apply — execute the TextTransferPlans.

    See contracts/text-structure-walk.md. Creates/updates each text, its
    paragraphs and segments, writes baseline / free+literal translations
    non-destructively (FR-021), applies genre and (US5) text-markup tag
    ReferenceDecisions, wires the human-evaluated analyses + alignment via
    `Lib/wordforms.py`, and residue-tags the created objects (Carrier B, R8).
    Segment notes are captured in the plan but currently reported rather than
    reproduced — no confirmed note write path (see `_apply_segment_notes`,
    deferred to the R5-class live probe, T039).

    Returns ``{"added": int, "updated": int, "already": int, "skips": [Skip]}``
    (issue #45): `execute` folds it into `RunReport.per_category[TEXTS]` so
    text adds and skips are visible in the report. `added` counts only real
    creates; `updated` counts texts resolved to an existing target text; one
    `Skip` is returned per source text that could be neither created nor
    resolved.
    """
    _empty = {"added": 0, "updated": 0, "already": 0, "skips": []}
    if not plans:
        return _empty
    if __package__:
        from . import wordforms as _wordforms
        from .residue import apply_residue
    else:  # pragma: no cover
        import wordforms as _wordforms  # type: ignore
        from residue import apply_residue  # type: ignore

    text_ops = getattr(target, "Texts", None)
    para_ops = getattr(target, "Paragraphs", None)
    seg_ops = getattr(target, "Segments", None)
    if text_ops is None:
        for plan in plans:
            _report_drop(
                dropped, ctx, "Text", plan.source_guid, "Create",
                "text could not be created or resolved: target has no "
                "Texts operations surface",
                item_name=plan.title or UNTITLED_LABEL,
                owner_label=plan.title or UNTITLED_LABEL)
            _empty["skips"].append(Skip(
                category=GrammarCategory.TEXTS,
                source_guid=plan.source_guid or "?",
                reason=SkipReason.DEPENDENCY_UNRESOLVED,
                detail=("text %r could not be created or resolved in the "
                        "target: no Texts operations surface"
                        % (plan.title or UNTITLED_LABEL)),
            ))
        return _empty

    ws_map = dict(getattr(ctx, "_ws_map", None) or {})
    tgt_id2h = id_to_handle(target, dropped=dropped, ctx=ctx)
    default_vern_handle = _default_vern_handle(target, dropped=dropped, ctx=ctx)

    # Provision the one human agent up-front (US2, FR-009); cached on ctx so
    # every evaluation this run reuses it.
    agent_decision = _wordforms.plan_agent(target, ctx, dropped=dropped)
    _wordforms.apply_agent(agent_decision, target, ctx, dropped=dropped)

    _added = _updated = _already = 0
    _skips: list = []
    for plan in plans:
        target_text, _created = _resolve_or_create_text_ex(
            plan, text_ops, ws_map, tgt_id2h, dropped, ctx)
        if target_text is None:
            _skips.append(Skip(
                category=GrammarCategory.TEXTS,
                source_guid=plan.source_guid or "?",
                reason=SkipReason.DEPENDENCY_UNRESOLVED,
                detail=("text %r could not be created or resolved in the "
                        "target (see dropped items)"
                        % (plan.title or UNTITLED_LABEL)),
            ))
            continue
        if _created:
            _added += 1
        else:
            _updated += 1
        # Non-string container props (FR-002).
        _set_if(
            text_ops, "SetAbbreviation", target_text, plan.abbreviation,
            dropped=dropped, ctx=ctx,
            owner_guid=plan.source_guid or "?",
            owner_label=plan.title or UNTITLED_LABEL,
            field_name="Abbreviation",
        )
        if _created:
            _copy_text_source(plan, source, target, target_text, ws_map, dropped,
                              ctx)
        if plan.is_translated is not None:
            _apply_text_container_field(
                lambda: text_ops.SetIsTranslated(target_text, plan.is_translated),
                field_name="IsTranslated",
                plan=plan, dropped=dropped, ctx=ctx)
        # Genres (FR-005) via the shared resolver.
        _apply_genres(plan, target, target_text, resolver_cache, tag, source,
                      ws_map, dropped, ctx)
        already, _paras_created = _apply_paragraphs(
            plan, target, target_text, para_ops, seg_ops,
            ctx, tag, ws_map, tgt_id2h, default_vern_handle,
            _wordforms, apply_residue, resolver_cache, source, dropped)
        # Residue-tag the container (R8) -- only when THIS run created it or
        # actually created >= 1 paragraph in it (a previously empty text). A
        # text matched to an existing target text whose structure is left
        # as-is (`already`) is a no-op and must not be re-stamped: that
        # appended a fresh run-id line on every re-run (issue #87).
        if _created or _paras_created > 0:
            _apply_residue_or_report(
                target_text, default_vern_handle, tag, "Text",
                dropped=dropped, ctx=ctx,
                owner_guid=plan.source_guid or "?", owner_label=plan.title,
                apply_residue_fn=apply_residue)
        if already:
            _already += 1
    if report_sink is not None and hasattr(report_sink, "Info"):
        _safe(lambda: report_sink.Info(
            f"[Move] Texts: {_added} added, {_updated} updated, "
            f"{_already} already reproduced (structure left as-is) "
            f"(dropped items so far: {len(dropped)})."))
    return {"added": _added, "updated": _updated, "already": _already,
            "skips": _skips}


def _copy_text_source(plan, source, target, target_text, ws_map, dropped,
                       ctx=None):
    """Issue #135: IText.Source (IMultiString) -- flexicon's TextOperations has
    no Get/SetSource, so `plan.source_text` was always empty. Copied only onto
    a text THIS run created (an existing target text is never overwritten).
    Never raises. A source text that cannot be resolved is reported as a
    dropped Source field, never a debug-log-only skip; a source with no
    `ObjectRepository` surface at all is a partial/stub surface, not a
    failed read (as in `id_to_handle`)."""
    if getattr(source, "ObjectRepository", None) is None:
        _log.debug("texts: Source copy skipped, no ObjectRepository surface")
        return
    try:
        from SIL.LCModel import ICmObjectRepository
        from System import Guid
        repo = source.ObjectRepository(ICmObjectRepository)
        src_text = repo.GetObject(Guid.Parse(plan.source_guid))
    except Exception as exc:  # noqa: BLE001 -- reported; Source not copied
        _log.warning(
            "texts: Source of text %s could not be copied, source text "
            "unresolved: %s: %s", plan.source_guid, type(exc).__name__, exc)
        _report_drop(
            dropped, ctx, "Text", plan.source_guid, "Source",
            "text Source could not be copied: the source text could not "
            f"be resolved: {type(exc).__name__}: {exc}",
            item_name=plan.title or UNTITLED_LABEL,
            owner_label=plan.title or UNTITLED_LABEL)
        return
    if __package__:
        from .scalar_fields import copy_supplemental_fields
    else:  # pragma: no cover
        from scalar_fields import copy_supplemental_fields  # type: ignore
    copy_supplemental_fields(
        "Text", src_text, target_text, source=source, target=target,
        ws_map=ws_map, dropped=dropped, owner_guid=plan.source_guid or "",
        owner_label=plan.title or UNTITLED_LABEL, ctx=ctx)


def _default_vern_handle(project, dropped=None, ctx=None):
    """Target default-vernacular WS handle, or None.

    A present-but-broken getter is reported once per run (the
    `id_to_handle` inventory precedent): a None handle silently degrades
    every vernacular write/residue stamp that keys off it. An absent
    getter is a partial/stub surface, not a failed read."""
    fn = getattr(project, "GetDefaultVernacularWSHandle", None)
    if fn is None:
        return None
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 -- reported once; handle absent
        _log.warning(
            "texts.apply: default vernacular WS handle could not be read: "
            "%s: %s", type(exc).__name__, exc)
        _report_inventory_drop_once(
            dropped, ctx, "default_vern_handle_failed",
            "target default vernacular writing-system handle could not be "
            "read, so vernacular paragraph contents and residue stamps "
            f"keyed to it may not land: {type(exc).__name__}: {exc}",
            owner_kind="WritingSystems", owner_guid="?",
            field_name="DefaultVernacularWSHandle")
        return None


# Display wording for a source text that has no name in its default analysis
# WS. Matches the selection inventory label (Lib/selection.py `_text_title`).
# NEVER a lookup key: a nameless text has no name-based identity.
UNTITLED_LABEL = "(untitled text)"


def _untitled_create_name(plan):
    """Unique, non-empty Create() name for a nameless source text.

    `TextOperations.Create` requires a unique, non-empty name (it raises
    FP_ParameterError on a duplicate -- verified against flexicon
    TextsWords/TextOperations.py), so an untitled text needs *some* distinct
    string. The first 8 hex digits of the source GUID keep every untitled
    text distinct while staying readable in the FLEx Texts list (issue #45;
    the full 36-character GUID was user-visible noise). Identity is the
    GUID, not this string. The result is only ever passed to Create -- never
    to Exists/Find.
    """
    short = (plan.source_guid or "").replace("-", "").replace("{", "")[:8]
    return f"{UNTITLED_LABEL} {short}".rstrip()


def _resolve_or_create_text(plan, text_ops, ws_map, tgt_id2h, dropped, ctx=None):
    """UPDATE (by GUID/title) or ADD a target text; returns the target object."""
    return _resolve_or_create_text_ex(plan, text_ops, ws_map, tgt_id2h, dropped, ctx)[0]


def _resolve_or_create_text_ex(plan, text_ops, ws_map, tgt_id2h, dropped, ctx=None):
    """As `_resolve_or_create_text` but returns `(text, created)`.

    `created` is True only when a new target text was really created, so the
    caller counts `_added` once per source text and only on a real create.
    """
    if plan.disposition == ReferenceAction.UPDATE and plan.target_guid:
        try:
            for t in (text_ops.GetAll() or []):
                if _guid_str(t) == plan.target_guid:
                    return t, False
        except Exception as e:  # noqa: BLE001 -- reported; fall through
            # The UPDATE target may already exist: falling through to
            # Find/Create can duplicate it, so the failed inventory read
            # must reach dropped/exec_skips, not pass as "not found".
            _log.warning(
                "texts.apply: target text inventory could not be read "
                "resolving text %s: %s: %s",
                plan.source_guid, type(e).__name__, e)
            _report_drop(
                dropped, ctx, "Text", plan.source_guid, "TextsOC",
                "target text inventory could not be read, so the "
                "already-reproduced text cannot be recognised and may "
                f"be duplicated: {type(e).__name__}: {e}",
                item_name=plan.title or UNTITLED_LABEL,
                owner_label=plan.title or UNTITLED_LABEL)
    if not plan.title:
        # Untitled ADD (issue #45): identity was already decided by
        # `_text_disposition` (GUID / fingerprint). Skip the name path
        # entirely -- no Exists/Find -- and create under the source GUID.
        name = _untitled_create_name(plan)
    else:
        name = plan.title
        # Site-1 duplicate-name collision (finding #1): reuse an existing
        # same-named text instead of letting Create raise. The guard and the
        # write use ONE key function: `Find(name)` (target DefaultAnalWs).
        # `Exists` is deliberately NOT used -- it reads BestAnalysisAlternative
        # and can say True for a text `Find` cannot see (name only in a
        # non-default analysis WS), which defeated the guard (issue #45).
        find = getattr(text_ops, "Find", None)
        if find is not None:
            try:
                existing = find(name)
            except Exception as e:  # noqa: BLE001 -- reported; Create below
                # A failed lookup is not "no such text": Create can now
                # duplicate (or collide with) the existing same-named
                # text, so report before falling through.
                _log.warning(
                    "texts.apply: target Find(%r) failed for text %s: "
                    "%s: %s", name, plan.source_guid, type(e).__name__, e)
                _report_drop(
                    dropped, ctx, "Text", plan.source_guid, "Find",
                    "target text lookup by title failed, so an existing "
                    "same-named text cannot be recognised and may be "
                    f"duplicated: {type(e).__name__}: {e}",
                    item_name=name, owner_label=plan.title or name)
                existing = None
            if existing is not None:
                return existing, False
    try:
        # GUID-preserved (033): the Text and its owned StText contents both
        # carry their source identity, so a re-run resolves them instead of
        # minting a second copy.
        return text_ops.Create(name, None,
                               guid=plan.source_guid or None,
                               contents_guid=getattr(plan, "contents_guid", None) or None), True
    except Exception as e:  # never silent
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped,
            DroppedItemRecord(
                owner_kind="Text", owner_guid=plan.source_guid or "?",
                owner_label=plan.title, field_name="Create",
                item_name=plan.title, item_guid="",
                reason=f"text create failed: {type(e).__name__}",
            ),
            ctx,
            category=GrammarCategory.TEXTS,
        )
        return None, False


def _rebind_or_drop(decision, target, spec, resolver_cache, source, dropped,
                    owner_kind, owner_guid, field_name, ctx=None):
    """Issue #287: apply Preview's planned record for this decision when
    the run context carries one (`decide_or_planned` -- refusals verbatim,
    planned LINK/UPDATE rebound by GUID, absent target = stale-plan
    REPORT_DROPPED, never re-decided into CREATE). With no record
    (hand-built plan / planner fail-soft) fall back to the stored
    decision's issue-#146 rebind. Returns the decision to apply, or None
    after appending a DroppedItemRecord when resolution raises or yields
    nothing -- never a silent fall-back to the target-less placeholder."""
    src_item = getattr(decision, "source_item", None)
    try:
        if _references.planned_record_for(
                ctx, owner_guid or "", spec.field_name, src_item) is not None:
            rebound = _references.decide_or_planned(
                src_item, target, spec, resolver_cache, source=source,
                owner_guid=owner_guid or "", owner_label="",
                dropped=dropped, context=ctx)
        else:
            rebound = _references.rebind_planned_link(
                decision, target, spec, resolver_cache, source,
                owner_guid=owner_guid or "", owner_label="", dropped=dropped)
    except Exception as e:
        _log.warning("texts.apply: rebind of planned %s link failed: %s: %s",
                     field_name, type(e).__name__, e)
        rebound = None
    if rebound is None:
        src = getattr(decision, "source_item", None)
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped,
            DroppedItemRecord(
                owner_kind=owner_kind,
                owner_guid=owner_guid or "?",
                owner_label="",
                field_name=field_name,
                item_name=_references._item_label(src) if src is not None else "",
                item_guid=_guid_str(src) if src is not None else "",
                reason="planned reference could not be rebound against the target",
            ),
            ctx,
            category=GrammarCategory.TEXTS,
        )
    return rebound


def _text_genres_rc(target_text):
    """The target text's `GenresRC` reference collection. Raises on failure.

    `GenresRC` is defined on `IText` only; a proxy typed as a base interface
    hides it, so fall back to an explicit `IText` cast (lazy import)."""
    coll = getattr(target_text, "GenresRC", None)
    if coll is None:
        from SIL.LCModel import IText  # lazy -- absent offline
        coll = IText(target_text).GenresRC
    return coll


def _apply_genres(plan, target, target_text, resolver_cache, tag, source,
                  ws_map, dropped, ctx=None):
    """Move-mode: attach each planned genre to the target text's `GenresRC`.

    Issue #161: `GenresRC` is a reference COLLECTION, so `apply_reference` is
    called with `owner_obj=None` (its arms would otherwise `setattr` a single
    item onto the collection, which fails) and the resolved possibility is
    `.Add()`-ed here unless a member with the same GUID is already present
    (re-runs stay idempotent; existing target genres are never removed --
    flexicon `SetGenre` is deliberately NOT used, it clears the collection).
    Every failure appends a DroppedItemRecord; a REPORT_DROPPED decision with
    no target item was already reported at plan time and is skipped."""
    spec = _genre_spec()
    text_guid = getattr(plan, "source_guid", "") or "?"

    def _drop(src, reason):
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped,
            DroppedItemRecord(
                owner_kind="Text", owner_guid=text_guid, owner_label="",
                field_name=spec.field_name,
                item_name=_references._item_label(src) if src is not None else "",
                item_guid=_guid_str(src) if src is not None else "",
                reason=reason,
            ),
            ctx,
            category=GrammarCategory.TEXTS,
        )

    coll = None
    for decision in plan.genre_decisions:
        if (getattr(decision, "action", None) == ReferenceAction.REPORT_DROPPED
                and getattr(decision, "target_item", None) is None):
            continue  # unresolvable -- already reported at plan time
        # Issue #146: a Preview-planned LINK is re-decided against Move's cache.
        rebound = _rebind_or_drop(
            decision, target, spec, resolver_cache, source, dropped,
            "Text", text_guid, spec.field_name, ctx=ctx)
        if rebound is None:
            continue
        if rebound is not decision and getattr(rebound, "dropped", None) is not None:
            # A rebind that re-decided to REPORT_DROPPED already collected via
            # dropped= on rebind (#285); skip unresolvable with no target.
            if getattr(rebound, "target_item", None) is None:
                continue
        src = getattr(rebound, "source_item", None)
        try:
            genre = _references.apply_reference(
                rebound, target, None, spec, resolver_cache, tag,
                ws_map=ws_map or None, source=source, dropped=dropped,
                owner_guid=text_guid, owner_label="",
            )
        except _references.UnmappedItemClassError as exc:
            # exc.dropped is already owner-stamped (#285).
            _categories_mod._append_dropped_once_or_exec_skip(
                dropped, exc.dropped, ctx, category=GrammarCategory.TEXTS)
            continue
        except Exception as e:
            _log.warning("texts.apply: genre apply failed for text %s: %s: %s",
                         text_guid, type(e).__name__, e)
            _drop(src, "text genre could not be linked or created in the target: "
                       f"{type(e).__name__}: {e}")
            continue
        if genre is None:
            _drop(src, "text genre could not be linked or created in the target")
            continue
        try:
            if coll is None:
                coll = _text_genres_rc(target_text)
        except Exception as e:
            _log.warning("texts.apply: adding genre %s to text %s failed: %s: %s",
                         _guid_str(genre), text_guid, type(e).__name__, e)
            _drop(src, "text genre could not be added to the target text's "
                       f"GenresRC: {type(e).__name__}: {e}")
            continue
        # R6 verified write (#857): already attached is idempotent
        # success; a silent Add no-op (or raised Add that did not land)
        # is a WRITE_FAILED drop, never counted as attached.
        ok, detail = _verified_write.verified_add(
            coll, genre, item_guid=_guid_str(genre), label="GenresRC",
            catch=(Exception,), skip_if_present=True, log=_log)
        if not ok:
            if "returned normally" in detail:
                detail = "Add returned normally but member absent on read-back"
            else:
                _log.warning(
                    "texts.apply: adding genre %s to text %s failed: %s",
                    _guid_str(genre), text_guid, detail)
            _drop(src, "WRITE_FAILED: text genre could not be added to the "
                       f"target text's GenresRC: {detail}")


def _apply_segment_notes(seg_plan, tgt_seg, dropped, ctx=None):
    """Reproduce (or report) a segment's captured notes.

    flexicon's `SegmentOperations` exposes `GetNotes` (read) but no note
    setter/factory wrapper, and the raw `ISegment.NotesOS` + `INoteFactory`
    write path is an unconfirmed live surface (the CLR `run_module` probe is
    down — R5-class deferral). Rather than silently discard a captured note
    (the pre-census behaviour, an SC-003 violation), emit one DroppedItemRecord
    per note so the loss is always surfaced (never-silent). Reproduction via the
    raw note factory is deferred to the same live-probe pass as R5 (T039).
    """
    for note_text in (seg_plan.notes or ()):
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped,
            DroppedItemRecord(
                owner_kind="Segment", owner_guid=seg_plan.source_guid or "?",
                owner_label="", field_name="NotesOS",
                item_name=str(note_text)[:60], item_guid="",
                reason="segment note not reproduced: no confirmed note write path "
                       "(deferred to live-probe, T039)",
            ),
            ctx,
            category=GrammarCategory.TEXTS,
        )


def _apply_segment_tags(seg_plan, target, target_text, tgt_seg, resolver_cache,
                        tag, source, ws_map, dropped, ctx=None):
    """US5 Move-mode — reproduce the per-segment text-markup tag references.

    For each tag ReferenceDecision on the segment: apply it via the shared
    resolver (LINK the existing possibility / CREATE the absent one, GUID-
    preserving, FR-017) to obtain the target tag possibility, then create the
    per-segment `ITextTag` referencing it. A REPORT_DROPPED (unresolvable) tag
    was already reported at plan time — nothing is written for it here."""
    if not seg_plan.tag_decisions:
        return
    spec = _tag_spec()
    tt_ops = getattr(target, "TextTags", None)
    # 033: positionally parallel source ITextTag GUIDs. A short/absent tuple
    # yields "" for that index, which MINTS a fresh identity (logged) rather
    # than borrowing some other object's GUID.
    src_tag_guids = getattr(seg_plan, "tag_source_guids", ()) or ()
    for idx, decision in enumerate(seg_plan.tag_decisions):
        if getattr(decision, "action", None) == ReferenceAction.REPORT_DROPPED:
            continue  # unresolvable — already reported (FR-017/023)
        # Issue #146: a Preview-planned LINK is re-decided against Move's cache.
        decision = _rebind_or_drop(
            decision, target, spec, resolver_cache, source, dropped,
            "TextTag", src_tag_guids[idx] if idx < len(src_tag_guids) else "",
            spec.field_name, ctx=ctx)
        if decision is None:
            continue
        src = getattr(decision, "source_item", None)
        try:
            possibility = _references.apply_reference(
                decision, target, None, spec, resolver_cache, tag,
                ws_map=ws_map or None, source=source, dropped=dropped,
                owner_guid=seg_plan.source_guid or "", owner_label="",
            )
        except Exception as exc:  # noqa: BLE001 -- reported; never fall back
            _log.warning(
                "texts.apply: tag apply_reference failed for segment %s: %s: %s",
                seg_plan.source_guid, type(exc).__name__, exc)
            _categories_mod._append_dropped_once_or_exec_skip(
                dropped,
                DroppedItemRecord(
                    owner_kind="Segment",
                    owner_guid=seg_plan.source_guid or "?",
                    owner_label="",
                    field_name=spec.field_name,
                    item_name=_references._item_label(src) if src is not None else "",
                    item_guid=_guid_str(src) if src is not None else "",
                    reason=("text-markup tag reference apply failed on the target: "
                            f"{type(exc).__name__}: {exc}"),
                ),
                ctx,
                category=GrammarCategory.TEXTS,
            )
            continue
        if possibility is None:
            possibility = getattr(decision, "target_item", None)
        if possibility is None:
            _categories_mod._append_dropped_once_or_exec_skip(
                dropped,
                DroppedItemRecord(
                    owner_kind="Segment",
                    owner_guid=seg_plan.source_guid or "?",
                    owner_label="",
                    field_name=spec.field_name,
                    item_name=_references._item_label(src) if src is not None else "",
                    item_guid=_guid_str(src) if src is not None else "",
                    reason="text-markup tag reference could not be resolved on the target",
                ),
                ctx,
                category=GrammarCategory.TEXTS,
            )
            continue
        src_tag_guid = src_tag_guids[idx] if idx < len(src_tag_guids) else ""
        _create_text_tag(target, target_text, tgt_seg, possibility, tt_ops,
                         seg_plan, dropped, src_tag_guid=src_tag_guid, ctx=ctx)


def _create_text_tag(target, target_text, tgt_seg, possibility, tt_ops,
                     seg_plan, dropped, src_tag_guid="", ctx=None):
    """Create one per-segment `ITextTag` wired to `possibility` (US5).

    Prefers a duck-typed `target.TextTags.Create` (offline seam / any future
    wrapper); otherwise reaches the raw LCM surface (`IStText.TagsOC` +
    `ITextTagFactory`, R6 [PROBE]/T039). A single-segment span (begin==end) is
    the offline-provable slice; a multi-segment span + exact analysis indices
    are part of the deferred live confirmation. A tag that cannot be created is
    reported, never silently dropped."""
    if tt_ops is not None and hasattr(tt_ops, "Create"):
        created = _safe(lambda: tt_ops.Create(target_text, possibility, tgt_seg, tgt_seg))
        if created is not None:
            return created
    write_failures: list = []
    created = _safe(lambda: _raw_create_text_tag(
        target, target_text, tgt_seg, possibility, src_tag_guid=src_tag_guid,
        _failure_out=write_failures))
    if created is None:
        reason = (write_failures[0] if write_failures
                  else "text-markup tag reference could not be created")
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped,
            DroppedItemRecord(
                owner_kind="TextTag", owner_guid=seg_plan.source_guid or "?",
                owner_label="", field_name="TagRA", item_name="",
                item_guid="", reason=reason,
            ),
            ctx,
            category=GrammarCategory.TEXTS,
        )
    return created


def _segment_factory(target):
    """`ISegmentFactory`, or None host-free. Seam for tests. Never raises."""
    try:
        from SIL.LCModel import ISegmentFactory  # lazy — absent offline
    except Exception:  # noqa: BLE001
        return None
    try:
        return target.GetFactory(ISegmentFactory)
    except Exception:  # noqa: BLE001
        return None


def _segment_begin_offset(seg):
    """A segment's `BeginOffset` as int, or None. `BeginOffset` is read-only on
    `ISegment` (MCP-confirmed), which is why segments must be POSITIONED at
    creation via the factory overload rather than moved afterward. Seam for
    tests. Never raises."""
    try:
        from SIL.LCModel import ISegment  # lazy — absent offline
        return int(ISegment(seg).BeginOffset)
    except Exception:  # noqa: BLE001
        pass
    try:
        return int(getattr(seg, "BeginOffset"))
    except Exception:  # noqa: BLE001
        return None


def _rebuild_segments_with_source_guids(target, seg_ops, new_para, seg_plans,
                                        tgt_segments, text_label,
                                        dropped=None, ctx=None):
    """033 Option A — give the auto-created segments their SOURCE GUIDs.

    LCM auto-segments when a paragraph's `Contents` is set, minting identities
    (see `_log_segment_guid_loss`). This re-creates each of those segments at
    its OWN existing offset via

        ISegmentFactory.Create(IStTxtPara owner, int initialOffset,
                               LcmCache cache, Guid guid)

    (MCP-confirmed overload) so the segment keeps its source identity.

    Why this shape, and not the two obvious alternatives:

    - NOT create-empty-then-`AppendSentence`: that wrapper auto-inserts a
      ". " sentence terminator when the paragraph does not already end in
      .!? (and a " " when it does), and strips its input. Building a
      paragraph that way FABRICATES punctuation absent from the source and
      corrupts the baseline — far worse than a minted GUID.
    - NOT create-then-assign-offset: `ISegment.BeginOffset` is read-only, so
      a segment cannot be repositioned after creation.

    Reusing each auto-segment's own offset (rather than the source's) keeps
    the offsets guaranteed-valid for THIS target's `Contents` and leaves the
    positional pairing exactly as the caller's alignment loop already had it;
    only identity changes. `Contents` is never touched, so the text is
    untouched by construction.

    Conservative by design — returns the rebuilt list, or None to keep the
    caller's existing segments unchanged (host-free, missing factory,
    incomplete identity, already-preserved: GUID-identity-only loss, which
    the caller logs per the 033 design). A PARTIAL failure is different:
    auto segments already deleted and not re-created are DATA loss, not
    identity loss. Those slots return as None placeholders (never the
    deleted objects spliced back), surviving/rebuilt segments keep their
    positions, and each lost segment reaches dropped/exec_skips.
    """
    pairs = min(len(tgt_segments), len(seg_plans))
    if pairs <= 0:
        return None
    guids = [(getattr(seg_plans[i], "source_guid", "") or "") for i in range(pairs)]
    if not all(guids):
        return None  # incomplete identity — do not disturb a working paragraph
    if all(_guid_str(tgt_segments[i]) == guids[i].lower() for i in range(pairs)):
        return None  # already preserved (e.g. a future create-first path)
    factory = _segment_factory(target)
    if factory is None:
        return None  # host-free / no factory — caller keeps auto segments
    cache = getattr(target, "Cache", None)
    if cache is None:
        return None
    offsets = [_segment_begin_offset(tgt_segments[i]) for i in range(pairs)]
    if any(o is None for o in offsets):
        return None
    parsed = [_parse_dotnet_guid(g) for g in guids]
    if any(p is None for p in parsed):
        return None
    def _report_lost(indices, exc):
        for j in indices:
            _report_drop(
                dropped, ctx, "Segment", guids[j], "SegmentsOS",
                "segment was deleted during the source-GUID rebuild and "
                "could not be re-created, so its segmentation is lost: "
                f"{type(exc).__name__}: {exc}",
                owner_label=text_label or "")

    # Delete first: a segment cannot be repositioned, so the auto-created one
    # must go before its replacement can occupy the same offset.
    for i in range(pairs):
        try:
            seg_ops.Delete(tgt_segments[i])
        except Exception as exc:  # noqa: BLE001
            _log.warning(
                "texts: segment GUID rebuild aborted in %r (delete failed at "
                "index %d: %s); keeping the surviving auto-created segments.",
                text_label or "<untitled>", i, exc)
            if i == 0:
                return None  # nothing deleted: identity-only loss, logged
            _report_lost(range(i), exc)
            return [None] * i + list(tgt_segments[i:])
    rebuilt = []
    for i in range(pairs):
        try:
            created = factory.Create(new_para, offsets[i], cache, parsed[i])
            if created is None:
                raise RuntimeError("segment factory returned None")
            rebuilt.append(created)
        except Exception as exc:  # noqa: BLE001
            _log.error(
                "texts: segment GUID rebuild FAILED in %r at index %d (%s). "
                "%d of %d segments were re-created; the paragraph text is "
                "untouched, but its segmentation is now incomplete. "
                "Re-run against a freshly restored target.",
                text_label or "<untitled>", i, exc, len(rebuilt), pairs)
            _report_lost(range(i, pairs), exc)
            return rebuilt + [None] * (pairs - i) + list(tgt_segments[pairs:])
    _log.info(
        "texts: re-created %d segment(s) in %r carrying their source GUIDs "
        "(033 Option A).", len(rebuilt), text_label or "<untitled>")
    return rebuilt + list(tgt_segments[pairs:])


def _parse_dotnet_guid(guid_str):
    """`System.Guid` for `guid_str`, or None (host-free / malformed)."""
    if not guid_str:
        return None
    try:
        from System import Guid as _DotNetGuid  # lazy — absent offline
        return _DotNetGuid.Parse(str(guid_str))
    except Exception:  # noqa: BLE001
        return None


def _log_segment_guid_loss(tgt_segments, seg_plans, text_label) -> int:
    """Record that N segments could not keep their source GUIDs (033).

    The 033 invariant allows a GUID loss that is **justified and logged**; what
    it forbids is a SILENT one. This is the logged half for segments.

    Why the loss happens: `_create_paragraph` sets the paragraph's `Contents`,
    and LCM auto-segments on that write. By the time the alignment loop runs,
    every positional slot is already filled, so `AppendSentence(..., guid=)` --
    the only GUID-preserving path -- never fires, and LCM GUIDs are immutable
    once created. Measured live 2026-08-15: 101 of 104 segments, 0 preserved.

    Deliberately NOT a `DroppedItemRecord`: the segment IS reproduced (baseline,
    translations, notes, analyses and `AnalysesRS` all land on it) -- only its
    identity differs. Filing these as drops would inflate the single unified
    never-silent drop channel with non-drops and corrupt the drop metric the
    fidelity census and full-copy stress test read.

    One aggregated WARNING per paragraph rather than one per segment: at ~101
    per run the per-segment form would bury the log it is meant to inform.
    Returns the number of lost GUIDs (0 = nothing logged).
    """
    lost = 0
    for idx, seg_plan in enumerate(seg_plans):
        if idx >= len(tgt_segments):
            break
        src_guid = (getattr(seg_plan, "source_guid", "") or "").lower()
        if not src_guid:
            continue
        if tgt_segments[idx] is None:
            continue  # data loss, already reported as a drop -- not identity
        if _guid_str(tgt_segments[idx]) != src_guid:
            lost += 1
    if lost:
        _log.warning(
            "texts: %d segment(s) in %r kept a NEW identity instead of the "
            "source GUID. Reason: LCM auto-segments when paragraph Contents is "
            "set, so the positional slot is already filled and "
            "AppendSentence(guid=) never runs; LCM GUIDs are immutable after "
            "create. The segments themselves ARE reproduced -- only their "
            "identity differs -- so they are not reported as dropped items. "
            "See specs/033-guid-preservation/TODO.md (Segment).",
            lost, text_label or "<untitled>")
    return lost


def _raw_create_text_tag(target, target_text, tgt_seg, possibility,
                         src_tag_guid="", *, _failure_out=None):
    """Raw-LCM per-segment `ITextTag` creation (R6 [PROBE]/T039).

    No flexicon wrapper exists for text-markup tags, so this is the Principle II
    fallback: create via `ITextTagFactory`, own it under the text's
    `IStText.TagsOC`, and wire `TagRA` + begin/end segment. Wrapped by `_safe`
    at the call site so an unconfirmed accessor degrades to a reported drop
    rather than aborting the walk.

    `src_tag_guid` is the OWNING source `ITextTag`'s own GUID (033) — never the
    referenced possibility's — so a re-run recognises the tag it already made.
    Empty mints a fresh identity, and the helper logs that it did."""
    from SIL.LCModel import IStText, ITextTagFactory  # lazy — absent offline
    contents = target.Texts.GetContents(target_text)
    st_text = IStText(contents)
    tags_oc = st_text.TagsOC
    tag_obj = _owned._create_owned_via_factory(
        ITextTagFactory(target.GetFactory(ITextTagFactory)),
        src_tag_guid, "TextTag")
    if tag_obj is None:
        return None
    # R6 verified write (#855): already-present returns the tag as-is;
    # otherwise Add with read-back. The wiring assignments run either
    # way (as before), but a tag absent on read-back returns None --
    # never counted as created -- with WRITE_FAILED via _failure_out
    # for the caller's drop/exec-skip sink.
    tag_guid = src_tag_guid or _guid_str(tag_obj)
    confirmed, _ = _verified_write.collection_contains(
        tags_oc, tag_obj, tag_guid)
    if confirmed:
        return tag_obj
    ok, detail = _verified_write.verified_add(
        tags_oc, tag_obj, item_guid=tag_guid, label="TagsOC",
        catch=(Exception,), log=_log)
    # R6 verified scalar writes: the RA wiring must read back too -- an
    # owned but unwired tag is not a created tag. Attempt all three
    # (as before, even when the Add failed) and route any failure to
    # this function's existing WRITE_FAILED sink below.
    wiring_failures = []
    for _name, _value in (("TagRA", possibility),
                          ("BeginSegmentRA", tgt_seg),
                          ("EndSegmentRA", tgt_seg)):
        _ok, _detail = _verified_write.verified_setattr(
            tag_obj, _name, _value, label=f"ITextTag.{_name}",
            catch=(Exception,), log=_log)
        if not _ok:
            wiring_failures.append(_detail)
    if ok and not wiring_failures:
        return tag_obj
    if not ok and "returned normally" in detail:
        detail = ("Add returned normally but the tag is absent from "
                  "TagsOC on read-back")
    if wiring_failures:
        wiring_detail = "; ".join(wiring_failures)
        detail = (f"{detail}; {wiring_detail}" if not ok
                  else wiring_detail)
    _log.warning(
        "texts._raw_create_text_tag: WRITE_FAILED for tag %s: %s",
        tag_guid, detail)
    if _failure_out is not None:
        _failure_out.append(f"WRITE_FAILED: {detail}")
    return None


def _raw_create_blank_paragraph(target, target_text, ws_handle, guid=None,
                                *, _failure_out=None):
    """Back-compat alias: a blank paragraph is just verbatim empty content."""
    return _raw_create_paragraph(target, target_text, "", ws_handle, guid,
                                 _failure_out=_failure_out)


def _raw_create_paragraph(target, target_text, content, ws_handle, guid=None,
                          *, _failure_out=None):
    """Raw-LCM paragraph create that writes `content` VERBATIM.

    Reproduces `ParagraphOperations.Create`'s OWN internal raw path
    (`IStTxtParaFactory.Create()` -> own under the text's
    `ContentsOA.ParagraphsOS` -> set `Contents`) in order to bypass two
    interactive-API conveniences in the wrapper that are wrong for faithful
    reproduction:

    1. **Blank content** (FIX 3, Site-2 finding #1) — the wrapper raises
       `FP_ParameterError("Content cannot be empty")`, but a genuinely blank
       source paragraph is common between segments/headers in glossed &
       interlinear practice texts, and must be reproduced as-is.
    2. **Whitespace stripping** (flexicon#242) — the wrapper does
       `content.strip()` and then writes the STRIPPED value
       (`ParagraphOperations.py:171`), so a source paragraph `'ká '` lands as
       `'ká'`. Silently: no exception, no drop record. Measured live on
       Ejagham Mini as 44 paragraphs + 41 segment baselines altered.

    Both are the same class of defect — a guard/convenience meant for a human
    typing text, applied to a client copying it. Writing `Contents` directly
    is the only way to be byte-faithful until upstream ships flexicon#242.

    Wrapped by `_safe` at the call site so an unconfirmed accessor degrades
    to a reported drop rather than aborting the walk."""
    from SIL.LCModel import IText, IStTxtParaFactory  # lazy — absent offline
    from SIL.LCModel.Core.Text import TsStringUtils
    text_obj = IText(target_text)
    factory = IStTxtParaFactory(target.GetFactory(IStTxtParaFactory))
    # GUID-preserved (033): mirrors ParagraphOperations.Create's guid= support
    # so the blank-paragraph bypass does not silently regenerate identity.
    parsed = None
    if guid:
        try:
            from System import Guid as _DotNetGuid
            parsed = _DotNetGuid.Parse(str(guid))
        except Exception as exc:  # noqa: BLE001 -- new GUID, identity lost
            # Falling back to a fresh GUID loses the paragraph's source
            # identity (a re-run cannot recognise it): report the loss
            # through _failure_out instead of silently regenerating.
            _log.warning(
                "texts._raw_create_paragraph: paragraph GUID %r could not "
                "be parsed, creating under a new GUID: %s: %s",
                guid, type(exc).__name__, exc)
            if _failure_out is not None:
                _failure_out.append(
                    f"paragraph GUID {guid!r} could not be parsed, so "
                    f"the paragraph was created under a new GUID and "
                    f"its source identity was lost: "
                    f"{type(exc).__name__}: {exc}")
            parsed = None
    para = factory.Create(parsed) if parsed is not None else factory.Create()
    # R6 verified write: a silent ParagraphsOS Add no-op must not be
    # returned/counted as a created paragraph. Return None -- the
    # caller's `_safe`/drop posture (blank: reported drop, not created;
    # whitespace: fallback to the stripping wrapper). Either way the
    # WRITE_FAILED detail goes to `_failure_out` (mirroring
    # `_raw_create_text_tag`) so it reaches dropped/exec_skips instead
    # of dying in this log. Contents is only written once ownership
    # is confirmed.
    ok, detail = _verified_write.verified_add(
        text_obj.ContentsOA.ParagraphsOS, para,
        item_guid=str(guid) if guid else _guid_str(para),
        label="ParagraphsOS", catch=(Exception,), log=_log)
    if not ok:
        if "returned normally" in detail:
            detail = ("Add returned normally but the paragraph is absent "
                      "from ParagraphsOS on read-back")
        _log.warning(
            "texts._raw_create_paragraph: WRITE_FAILED: %s", detail)
        if _failure_out is not None:
            _failure_out.append(f"WRITE_FAILED: {detail}")
        return None
    # VERBATIM -- no strip(). This is the whole point of the raw path.
    # R6 verified write (#878): ownership alone does not prove the
    # paragraph landed -- Contents must read back (text compare via
    # the helper) or the paragraph is not reported as created.
    ok, detail = _verified_write.verified_setattr(
        para, "Contents",
        TsStringUtils.MakeString(content or "", ws_handle),
        label="IStTxtPara.Contents", catch=(Exception,), log=_log)
    if not ok:
        _log.warning(
            "texts._raw_create_paragraph: WRITE_FAILED: %s", detail)
        if _failure_out is not None:
            _failure_out.append(f"WRITE_FAILED: {detail}")
        return None
    return para


def _create_paragraph(para_ops, target, target_text, content, ws_handle, guid=None,
                      *, _failure_out=None):
    """Create one target paragraph, faithfully reproducing a blank source
    paragraph instead of letting `ParagraphOperations.Create`'s empty-content
    guard cascade into a generic "paragraph create failed" drop (and, in turn,
    into Segment/alignment "no copied target referent" drops downstream).

    Content goes through the normal `ParagraphOperations.Create` (residue
    tagging, `_TransactionCM`, etc. all apply) EXCEPT in the two cases where
    that wrapper would not reproduce the source faithfully:

    - blank content — the wrapper's empty-content guard rejects it;
    - content with meaningful leading/trailing whitespace — the wrapper
      strips it and writes the stripped value (flexicon#242), losing it
      silently.

    Those route through `_raw_create_paragraph`, which writes `Contents`
    verbatim. The condition is deliberately narrow (`content != stripped`)
    so the overwhelming majority of paragraphs keep the wrapper's behaviour
    unchanged; revert this branch once flexicon#242 ships.

    Returns None (never raises) when even the raw path fails — the caller
    reports that as a distinct, non-generic drop reason (the paragraph truly
    has no mappable content and no confirmed raw-create surface). A raw-path
    WRITE_FAILED detail is appended to `_failure_out` when supplied, so the
    caller can surface it verbatim: as the drop reason on the blank path,
    and as a partial-loss record when the whitespace path falls back to the
    stripping wrapper and the paragraph still lands.
    """
    if content and content.strip():
        if content != content.strip():
            # flexicon#242: the wrapper would silently drop the surrounding
            # whitespace. Write it verbatim instead.
            def _raw_failed(exc):
                # _failure_out may already carry an identity-loss entry
                # (unparseable GUID) from before the raw create raised;
                # that must not suppress the create failure itself.
                if _failure_out is not None and not any(
                        f.startswith("raw paragraph create failed")
                        for f in _failure_out):
                    _failure_out.append(
                        f"raw paragraph create failed: "
                        f"{type(exc).__name__}: {exc}")
            raw = _safe(lambda: _raw_create_paragraph(
                target, target_text, content, ws_handle, guid,
                _failure_out=_failure_out), on_error=_raw_failed)
            if raw is not None:
                return raw
            # Raw surface unavailable (host-free/older LCM): fall through to
            # the wrapper rather than lose the paragraph entirely -- a
            # stripped paragraph beats no paragraph, and it is logged (and,
            # when the raw path reported WRITE_FAILED, recorded by the
            # caller via `_failure_out`).
            _log.warning(
                "texts: paragraph raw-create unavailable; falling back to the "
                "stripping wrapper, so leading/trailing whitespace in %r will "
                "be lost (flexicon#242).", content[:40])
        return para_ops.Create(target_text, content, ws_handle, guid=guid)
    return _safe(lambda: _raw_create_paragraph(
        target, target_text, content or "", ws_handle, guid,
        _failure_out=_failure_out))


def _apply_paragraphs(plan, target, target_text, para_ops, seg_ops, ctx, tag,
                      ws_map, tgt_id2h, default_vern_handle, _wordforms,
                      apply_residue, resolver_cache, source, dropped):
    """Reproduce the text's paragraphs/segments (+ analyses + alignment).

    Returns `(already, created)`: `already` is True when the text was already
    reproduced by a prior run and its structure is left as-is (SC-005
    idempotent no-op); `created` is the number of paragraphs ACTUALLY created
    this run (0 when ops are unavailable or every create failed) -- the caller
    stamps a matched text only when this is positive (issue #87)."""
    if para_ops is None or seg_ops is None:
        for para_plan in plan.paragraphs:
            _report_drop(
                dropped, ctx, "StTxtPara", para_plan.source_guid,
                "Paragraphs",
                "paragraph could not be reproduced: target has no "
                "Paragraphs/Segments operations surface",
                owner_label=plan.title or "")
        return False, 0
    # Idempotency (SC-005): never re-append paragraphs/segments to a text a
    # prior run already reproduced. Segment, analysis and gloss creation all
    # cascade from this paragraph loop, so a re-Move against an already-
    # populated target text must be a structural no-op. When the target text
    # already carries paragraphs, its structure + analyses + alignment are
    # present -- leave them as-is (surfaced in the run summary as "already
    # present", never silently duplicated).
    _existing_err: list = []
    existing = _safe(lambda: list(para_ops.GetAll(target_text) or []),
                     on_error=_existing_err.append) or []
    if _existing_err:
        exc = _existing_err[0]
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped,
            DroppedItemRecord(
                owner_kind="StText", owner_guid=plan.source_guid or "?",
                owner_label=plan.title, field_name="Paragraphs",
                item_name=plan.title or "", item_guid="",
                reason=("target paragraphs could not be read, so the "
                        "idempotency check cannot run and paragraphs "
                        f"were not reproduced: {type(exc).__name__}: {exc}")),
            ctx, category=GrammarCategory.TEXTS)
        return False, 0
    if existing:
        _log.info("apply_texts: %r already reproduced (%d paragraph(s)); "
                  "re-Move leaves its structure as-is (SC-005)",
                  plan.title, len(existing))
        return True, 0
    _created_paras = 0
    for para_plan in plan.paragraphs:
        content = _first_mapped(para_plan.baseline, ws_map, tgt_id2h)
        if content is None:
            # Reconstruct paragraph content from its segment baselines.
            content = " ".join(
                (_first_mapped(s.baseline, ws_map, tgt_id2h) or "")
                for s in para_plan.segments
            ).strip()
        para_failures: list = []
        try:
            new_para = _create_paragraph(
                para_ops, target, target_text, content, default_vern_handle,
                guid=para_plan.source_guid or None,
                _failure_out=para_failures)
        except Exception as e:
            reason = f"paragraph create failed: {type(e).__name__}"
            if para_failures:
                reason = f"{reason}; {'; '.join(para_failures)}"
            _categories_mod._append_dropped_once_or_exec_skip(
                dropped,
                DroppedItemRecord(
                    owner_kind="StTxtPara", owner_guid=para_plan.source_guid or "?",
                    owner_label=plan.title, field_name="Create",
                    item_name=(content or "")[:60], item_guid="",
                    reason=reason,
                ),
                ctx,
                category=GrammarCategory.TEXTS,
            )
            continue
        if new_para is None:
            # A genuinely blank source paragraph whose raw-create fallback
            # also failed (no confirmed write surface) — a DISTINCT reason
            # from the generic exception label above, per FIX 3. When the
            # raw path verified a WRITE_FAILED, that detail IS the reason;
            # the no-mappable-text label is only for the surface-absent
            # case (raw path raised before any verified write).
            _categories_mod._append_dropped_once_or_exec_skip(
                dropped,
                DroppedItemRecord(
                    owner_kind="StTxtPara", owner_guid=para_plan.source_guid or "?",
                    owner_label=plan.title, field_name="Create",
                    item_name="", item_guid="",
                    reason=("; ".join(para_failures) if para_failures else
                            "paragraph has no mappable baseline text"),
                ),
                ctx,
                category=GrammarCategory.TEXTS,
            )
            continue
        if para_failures:
            # Partial loss on a landed paragraph -- must reach the report,
            # not just the fallback log line. Two shapes: the verbatim raw
            # create WRITE_FAILED/raised and the stripping wrapper landed
            # the paragraph without its leading/trailing whitespace
            # (flexicon#242), or the raw create landed verbatim but under
            # a regenerated GUID (unparseable source GUID, identity lost).
            reason = "; ".join(para_failures)
            if any(f.startswith(("WRITE_FAILED",
                                 "raw paragraph create failed"))
                   for f in para_failures):
                reason = (f"{reason}; paragraph reproduced via the "
                          "stripping wrapper, leading/trailing whitespace "
                          "lost (flexicon#242)")
            _categories_mod._append_dropped_once_or_exec_skip(
                dropped,
                DroppedItemRecord(
                    owner_kind="StTxtPara", owner_guid=para_plan.source_guid or "?",
                    owner_label=plan.title, field_name="Contents",
                    item_name=(content or "")[:60], item_guid="",
                    reason=reason,
                ),
                ctx,
                category=GrammarCategory.TEXTS,
            )
        _created_paras += 1
        _apply_residue_or_report(
            new_para, default_vern_handle, tag, "StTxtPara",
            dropped=dropped, ctx=ctx,
            owner_guid=para_plan.source_guid or "?",
            owner_label=plan.title,
            apply_residue_fn=apply_residue)

        # Align target segments to source segments positionally; append
        # sentences for any the parser did not produce.
        try:
            tgt_segments = list(seg_ops.GetAll(new_para) or [])
        except Exception as exc:  # noqa: BLE001 -- reported; no duplicates
            # Existing auto-segments are unknown: appending sentences
            # would DUPLICATE them. Report and leave this paragraph's
            # segments/analyses/alignment unwired instead.
            _log.warning(
                "texts.apply: segments of new paragraph %s could not be "
                "read: %s: %s", para_plan.source_guid,
                type(exc).__name__, exc)
            _report_drop(
                dropped, ctx, "StTxtPara", para_plan.source_guid,
                "Segments",
                "target segments could not be read, so this paragraph's "
                "segments, analyses and alignment were not reproduced "
                f"(appending would duplicate them): "
                f"{type(exc).__name__}: {exc}",
                owner_label=plan.title or "")
            continue
        # 033 Option A: LCM auto-segmented these under minted identities.
        # Re-create them at their own offsets carrying the source GUIDs. Must
        # run BEFORE the loop below, which wires fields/analyses/AnalysesRS
        # onto these very segment objects. Conservative: returns None (keep
        # the auto segments) host-free or on any failure.
        _rebuilt = _safe(lambda: _rebuild_segments_with_source_guids(
            target, seg_ops, new_para, para_plan.segments, tgt_segments,
            plan.title, dropped=dropped, ctx=ctx))
        if _rebuilt is not None:
            # Full positional list (None = segment lost in a partial
            # rebuild, already reported; the loop below re-creates the
            # slot via AppendSentence or reports it).
            tgt_segments = list(_rebuilt)
        # Option B backstop: whatever identity the segments ended up with, a
        # GUID that could NOT be preserved is logged, never silent.
        _safe(lambda: _log_segment_guid_loss(
            tgt_segments, para_plan.segments, plan.title))
        for idx, seg_plan in enumerate(para_plan.segments):
            tgt_seg = tgt_segments[idx] if idx < len(tgt_segments) else None
            if tgt_seg is None:
                base = _first_mapped(seg_plan.baseline, ws_map, tgt_id2h) or ""
                tgt_seg = _safe(lambda b=base, sp=seg_plan: seg_ops.AppendSentence(
                    new_para, b, default_vern_handle,
                    guid=sp.source_guid or None))
                if tgt_seg is None:
                    _categories_mod._append_dropped_once_or_exec_skip(
                        dropped,
                        DroppedItemRecord(
                            owner_kind="Segment", owner_guid=seg_plan.source_guid or "?",
                            owner_label=plan.title, field_name="AppendSentence",
                            item_name=base[:60], item_guid="",
                            reason="target segment slot could not be created",
                        ),
                        ctx,
                        category=GrammarCategory.TEXTS,
                    )
                    continue
            _write_segment_fields(
                seg_plan, target, seg_ops, tgt_seg, ws_map, tgt_id2h,
                dropped=dropped, ctx=ctx, owner_label=plan.title)
            _apply_segment_notes(seg_plan, tgt_seg, dropped, ctx)
            # US2: analyses + AnalysesRS alignment.
            _wordforms.apply_analyses(
                seg_plan.analyses, source_of(ctx), target, ctx, tag,
                resolver_cache, dropped)
            _wordforms.apply_alignment(tgt_seg, seg_plan.alignment, ctx, dropped)
            # US5 (T035): per-segment text-markup tag references.
            _apply_segment_tags(seg_plan, target, target_text, tgt_seg,
                                resolver_cache, tag, source, ws_map, dropped, ctx)
    return False, _created_paras


def source_of(ctx):
    """Best-effort source handle off the run context (`source_handle`)."""
    return getattr(ctx, "source_handle", None)


def _write_segment_fields(seg_plan, target, seg_ops, tgt_seg, ws_map, tgt_id2h, *,
                          dropped, ctx=None, owner_label=""):
    """Non-destructive per-WS write of free/literal translation (FR-021).

    Never blanks a populated target alt from an empty source alt — only source
    slots present in the plan are written."""
    for src_id, text in (seg_plan.free_translation or {}).items():
        tgt_id = ws_map.get(src_id, src_id) if ws_map else src_id
        h = tgt_id2h.get(tgt_id)
        if text and h is None:
            _report_drop(
                dropped, ctx, "Segment", seg_plan.source_guid,
                "FreeTranslation",
                "free translation could not be written: no target "
                "writing-system handle for its writing system",
                item_name=str(tgt_id), owner_label=owner_label)
        if h is not None and text:
            _apply_segment_translation_write(
                lambda t=text, hh=h: seg_ops.SetFreeTranslation(tgt_seg, t, hh),
                field_name="FreeTranslation",
                seg_plan=seg_plan,
                tgt_id=tgt_id,
                text=text,
                dropped=dropped,
                ctx=ctx,
                owner_label=owner_label,
                action_label="free translation set")
    for src_id, text in (seg_plan.literal_translation or {}).items():
        tgt_id = ws_map.get(src_id, src_id) if ws_map else src_id
        h = tgt_id2h.get(tgt_id)
        if text and h is None:
            _report_drop(
                dropped, ctx, "Segment", seg_plan.source_guid,
                "LiteralTranslation",
                "literal translation could not be written: no target "
                "writing-system handle for its writing system",
                item_name=str(tgt_id), owner_label=owner_label)
        if h is not None and text:
            _apply_segment_translation_write(
                lambda t=text, hh=h: seg_ops.SetLiteralTranslation(tgt_seg, t, hh),
                field_name="LiteralTranslation",
                seg_plan=seg_plan,
                tgt_id=tgt_id,
                text=text,
                dropped=dropped,
                ctx=ctx,
                owner_label=owner_label,
                action_label="literal translation set")


def _apply_segment_translation_write(thunk, *, field_name, seg_plan, tgt_id, text,
                                     dropped, ctx=None, owner_label="",
                                     action_label):
    """Issue #900: segment translation multistring writes must not vanish in `_safe`."""
    try:
        thunk()
    except Exception as exc:  # noqa: BLE001 -- LCM/COM failures are wide
        _log.warning(
            "apply_texts: segment %s %s failed for ws %s: %s",
            seg_plan.source_guid, action_label, tgt_id, exc)
        drop = DroppedItemRecord(
            owner_kind="Segment",
            owner_guid=seg_plan.source_guid or "?",
            owner_label=owner_label or "",
            field_name=field_name,
            item_name=str(tgt_id),
            item_guid="",
            reason=f"{action_label} failed: {exc}",
        )
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped, drop, ctx, category=GrammarCategory.TEXTS)


def _first_mapped(ws_dict, ws_map, tgt_id2h) -> Optional[str]:
    """First non-empty value from a WS-id-keyed dict whose (mapped) target id is
    registered — the content string for paragraph/segment creation."""
    for src_id, text in (ws_dict or {}).items():
        if not text:
            continue
        tgt_id = ws_map.get(src_id, src_id) if ws_map else src_id
        if not tgt_id2h or tgt_id in tgt_id2h:
            return text
    # Fall back to any non-empty text (target inventory unavailable).
    for text in (ws_dict or {}).values():
        if text:
            return text
    return None


def _apply_text_container_field(thunk, *, field_name, plan, dropped, ctx=None):
    """Issue #902: FR-002 container writes must not vanish in `_safe`."""
    try:
        thunk()
    except Exception as exc:  # noqa: BLE001 -- LCM/COM failures are wide
        _log.warning(
            "apply_texts: text %s %s set failed: %s",
            plan.source_guid, field_name, exc)
        drop = DroppedItemRecord(
            owner_kind="Text",
            owner_guid=plan.source_guid or "?",
            owner_label=plan.title or UNTITLED_LABEL,
            field_name=field_name,
            item_name="",
            item_guid="",
            reason=f"{field_name} set failed: {exc}",
        )
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped, drop, ctx, category=GrammarCategory.TEXTS)


def _set_if(ops, method, obj, value, *, dropped=None, ctx=None,
            owner_guid="?", owner_label="", field_name=None):
    if not value:
        return
    fn = getattr(ops, method, None)
    fname = field_name or (method[3:] if method.startswith("Set") else method)
    if fn is None:
        _report_drop(
            dropped, ctx, "Text", owner_guid, fname,
            f"{fname} could not be written: target has no {method} "
            "operations surface",
            item_name=str(value), owner_label=owner_label or "")
        return
    if dropped is None and ctx is None:
        _safe(lambda: fn(obj, value))
        return
    try:
        fn(obj, value)
    except Exception as exc:  # noqa: BLE001
        _log.warning(
            "apply_texts: text %s %s set failed: %s",
            owner_guid, fname, exc)
        drop = DroppedItemRecord(
            owner_kind="Text",
            owner_guid=owner_guid or "?",
            owner_label=owner_label or "",
            field_name=fname,
            item_name=str(value),
            item_guid="",
            reason=f"{fname} set failed: {exc}",
        )
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped, drop, ctx, category=GrammarCategory.TEXTS)


def _apply_residue_or_report(obj, ws, tag, class_name, *, dropped, ctx,
                             owner_guid, owner_label="",
                             apply_residue_fn=None):
    """Issue #889: never let `apply_residue` WRITE_FAILED vanish in `_safe`.

    Feature 026 tags through Carrier B; #884 raises `WRITE_FAILED` when the
    Description write does not read back. Grammar create paths surface that;
    these Move sites must emit `dropped` / `ctx._exec_skips` like #486.
    Fail-soft as `_safe` was: a WRITE_FAILED is logged + reported, any other
    failure is logged and swallowed -- residue tagging never aborts the walk.
    `apply_residue_fn` preserves callers' injected seam (tests); default is
    the real `residue.apply_residue`, imported lazily so monkeypatching that
    module attribute is honoured."""
    if apply_residue_fn is None:
        if __package__:
            from .residue import apply_residue as apply_residue_fn
        else:  # pragma: no cover
            from residue import apply_residue as apply_residue_fn  # type: ignore
    try:
        apply_residue_fn(obj, ws, tag, class_name=class_name)
    except Exception as exc:  # noqa: BLE001 -- fail-soft, as `_safe` was
        msg = str(exc)
        if "WRITE_FAILED" not in msg:
            _log.debug("texts.apply_residue: swallowed %s: %s",
                       type(exc).__name__, exc)
            return
        _log.warning(
            "texts.apply_residue: %s residue tag not written: %s",
            class_name, msg)
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped,
            DroppedItemRecord(
                owner_kind=class_name or "ImportResidue",
                owner_guid=owner_guid or "?",
                owner_label=owner_label,
                field_name="Description",
                item_name="[GT-Tag]",
                item_guid="",
                reason=msg,
            ),
            ctx,
            category=GrammarCategory.TEXTS,
        )


def _safe(thunk, on_error=None):
    """Run `thunk`, swallowing runtime errors so one field's failure never
    aborts the walk. Returns the thunk's value or None.

    A swallowed failure must still reach dropped/exec_skips: pass
    ``on_error(exc)`` to report it, or check the None result and report
    at the call site. Bare ``_safe`` is only for probes with a genuine
    fallback (fenced by test_ratchet_write_failed_reporting)."""
    try:
        return thunk()
    except Exception as e:  # pragma: no cover - live-host paths
        _log.debug("texts.apply: swallowed %s: %s", type(e).__name__, e)
        if on_error is not None:
            on_error(e)
        return None
