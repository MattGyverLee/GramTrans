"""VirtualOrdering (#310): reproduce custom virtual-list order, never silently.

A `VirtualOrdering` row stores a user's custom order of an entry's or
sense's virtual list (`SourceRA` owner, `Field` list name, `ItemsRS`
ordered members). It is lexical data, so a transferred owner must get its
ordering reproduced on the target -- or every piece that cannot arrive
must be reported through the run's dropped/exec_skips sink.

Timing is the design constraint: `ItemsRS` members are typically OTHER
entries/senses (subentries, complex-form back-refs), which may not have
been transferred yet when the owner itself is walked. So the owner walk
sites only QUEUE the owner's orderings (`queue_virtual_orderings`, called
from the identical Preview and Move sites); a single final pass after the
leaf dispatch -- when the copy set is settled, the same timing as the
lexical-relation final pass -- resolves owners and items against the
target and writes (`reproduce_virtual_orderings`, Move) or reports the
items that will not resolve (`plan_virtual_orderings`, Preview twin).

Writes go through flexicon's `VirtualOrdering` operations
(`GetByField` / `Create(source, field, guid=...)` /
`ApplySyncableProperties`), with the source ordering's GUID preserved on
create so census identity pairing matches. Member GUIDs are remapped
through the run's `identity_remap` before resolving; a member that does
not resolve in the target is reported per item and left out of the
written sequence -- flexicon's apply would skip it with only a log line,
which is exactly the silent loss this module exists to prevent, so
resolution happens here first and only resolved GUIDs are handed over.
The written sequence is read back and compared as a sequence; a mismatch
is a WRITE_FAILED drop, never a counted success.
"""
from __future__ import annotations

import logging
from typing import Any

if __package__:
    from .models import (
        DroppedItemRecord,
        GrammarCategory,
        Skip,
        SkipReason,
        dropped_dedup_key,
    )
    from . import references as _references
    from .verified_write import verified_write
else:
    from models import (  # type: ignore
        DroppedItemRecord,
        GrammarCategory,
        Skip,
        SkipReason,
        dropped_dedup_key,
    )
    import references as _references  # type: ignore
    from verified_write import verified_write  # type: ignore

_log = logging.getLogger(__name__)

_INDEX_KEY = "_virtual_ordering_by_owner_guid"
_INDEX_ERROR_KEY = "_virtual_ordering_index_error"
_QUEUE_KEY = "_virtual_ordering_queue"
_DROP_REASON = "custom virtual-list order not transferred (#310)"


def _source_ref(obj):
    """Atomic source reference on a VirtualOrdering (live host or fake)."""
    for attr in ("SourceRA", "Source"):
        ref = getattr(obj, attr, None)
        if ref is not None:
            return ref
    return None


def _field_label(vo) -> str:
    field = getattr(vo, "Field", None)
    if field is None:
        return "VirtualOrdering"
    return str(field)


def _index_virtual_orderings(source_handle, errors: list | None = None) -> dict[str, list]:
    """Map lower-cased owner GUID -> list of source VirtualOrdering objects.

    An enumeration failure returns the same empty index as "no custom
    orderings", so it is also appended to ``errors`` (when given): the
    caller holding ``dropped``/``context`` reports it once, instead of
    every ordering silently never being reported dropped."""
    try:
        if __package__:
            from .census import objects_in_class, CensusError
        else:
            from census import objects_in_class, CensusError  # type: ignore
    except ImportError:
        return {}
    try:
        orders = objects_in_class(source_handle, "VirtualOrdering")
    except CensusError as exc:
        if "exposes no IVirtualOrderingRepository" in str(exc):
            # Enumeration surface absent (partial SIL stub / no LCM host):
            # same absent-by-design case as ModuleNotFoundError below -- a
            # real LCM host always exposes the repository, so there is no
            # ordering loss to report. A present repository that fails to
            # enumerate still reports.
            _log.debug(
                "virtual_ordering: no IVirtualOrderingRepository; "
                "enumeration absent by design: %s", exc)
            return {}
        _log.warning(
            "virtual_ordering: cannot enumerate VirtualOrdering: %s", exc)
        if errors is not None:
            errors.append(f"{type(exc).__name__}: {exc}")
        return {}
    except ModuleNotFoundError as exc:
        if (exc.name or "").split(".")[0] != "SIL":
            if errors is not None:
                errors.append(f"{type(exc).__name__}: {exc}")
            return {}
        # No LCM host in this process (host-free preview / offline fake):
        # enumeration is absent by design, not a source read that failed --
        # a real flexicon handle cannot exist without SIL loadable, so
        # there is no ordering loss to report. A host that IS present but
        # cannot enumerate still reports via CensusError above.
        _log.debug(
            "virtual_ordering: no SIL host; VirtualOrdering enumeration "
            "absent by design: %s", exc)
        return {}
    except Exception as exc:  # noqa: BLE001 -- host enumeration is best-effort
        _log.warning(
            "virtual_ordering: VirtualOrdering enumeration failed: %s", exc,
            exc_info=True,
        )
        if errors is not None:
            errors.append(f"{type(exc).__name__}: {exc}")
        return {}

    by_owner: dict[str, list] = {}
    for vo in orders:
        src = _source_ref(vo)
        owner_guid = _references._guid_str(src)
        if not owner_guid:
            continue
        by_owner.setdefault(owner_guid.lower(), []).append(vo)
    return by_owner


def _virtual_order_index(context) -> dict[str, list]:
    cached = getattr(context, _INDEX_KEY, None)
    if cached is not None:
        return cached
    source = getattr(context, "source_handle", None)
    errors: list = []
    if source is None:
        cached = {}
    else:
        cached = _index_virtual_orderings(source, errors)
    object.__setattr__(context, _INDEX_KEY, cached)
    if errors:
        # Stashed beside the cached index for the reporting caller to
        # consume exactly once: the index is built once per context, so
        # the failure is reported once, not once per owner visited.
        object.__setattr__(context, _INDEX_ERROR_KEY, "; ".join(errors))
    return cached


def _append_once(dropped: list, record: DroppedItemRecord) -> None:
    key = dropped_dedup_key(record)
    for existing in dropped:
        if dropped_dedup_key(existing) == key:
            return
    dropped.append(record)


def _report_virtual_ordering_drop(
        dropped: list | None, record: DroppedItemRecord, context: Any = None,
) -> None:
    """VirtualOrdering loss: ``context._dropped``, then ``context._exec_skips``,
    else closure-local ``dropped`` (#460 / #717)."""
    wired_dropped = getattr(context, "_dropped", None) if context is not None else None
    if wired_dropped is not None:
        _append_once(wired_dropped, record)
        return
    exec_skips = getattr(context, "_exec_skips", None) if context is not None else None
    if exec_skips is not None:
        category = (
            getattr(context, "_closure_category", None) or GrammarCategory.STEMS
        )
        guid_for_skip = (record.owner_guid or record.item_guid or "").lower()
        exec_skips.append(Skip(
            category=category,
            source_guid=guid_for_skip or "?",
            reason=SkipReason.DEPENDENCY_UNRESOLVED,
            detail=f"{record.field_name}: {record.item_name} — {record.reason}",
        ))
        return
    if dropped is not None:
        _append_once(dropped, record)


def _drop_record(owner_kind, owner_guid, owner_label, field, item_name,
                 item_guid, reason) -> DroppedItemRecord:
    return DroppedItemRecord(
        owner_kind=owner_kind,
        owner_guid=owner_guid,
        owner_label=owner_label,
        field_name=field,
        item_name=item_name,
        item_guid=item_guid,
        reason=reason,
    )


def queue_virtual_orderings(
        owner_kind: str,
        src_obj: Any,
        context: Any,
        dropped: list) -> None:
    """Queue every VirtualOrdering whose source is `src_obj` for the final
    pass. Called from the same sites for Move and Preview so the queued
    sets match; Preview's final pass reports what will not resolve, Move's
    reproduces the rest.

    An enumeration failure is reported immediately (it is already final:
    no ordering can be queued from an unreadable index). A context that
    cannot carry the queue (a bare test double with no attribute storage)
    falls back to the pre-#310 immediate drop report, so a caller without
    a final pass never loses the ordering silently."""
    owner_guid = _references._guid_str(src_obj)
    if not owner_guid:
        return
    index = _virtual_order_index(context)
    index_error = getattr(context, _INDEX_ERROR_KEY, None)
    if index_error:
        # Consume before reporting so repeat owners on this context do
        # not re-report the one enumeration failure.
        object.__setattr__(context, _INDEX_ERROR_KEY, None)
        _report_virtual_ordering_drop(dropped, DroppedItemRecord(
            owner_kind="VirtualOrdering",
            owner_guid="",
            owner_label="source project",
            field_name="VirtualOrdering",
            item_name="(virtual orderings unreadable)",
            item_guid="",
            reason=(
                "custom virtual-list orderings could not be enumerated: "
                f"{index_error} (#310)"
            ),
        ), context)
    orderings = index.get(owner_guid.lower(), ())
    if not orderings:
        return
    queue = getattr(context, _QUEUE_KEY, None)
    if queue is None:
        queue = []
        try:
            object.__setattr__(context, _QUEUE_KEY, queue)
        except Exception:  # noqa: BLE001 -- no queue storage: report now
            queue = None
    owner_label = _references._item_label(src_obj)
    for vo in orderings:
        field = _field_label(vo)
        vo_guid = _references._guid_str(vo)
        if queue is None:
            _report_virtual_ordering_drop(dropped, _drop_record(
                owner_kind, owner_guid, owner_label, field, field,
                vo_guid or owner_guid, _DROP_REASON), context)
            continue
        key = (owner_guid.lower(), field, vo_guid.lower())
        if any(entry[0] == key for entry in queue):
            continue
        queue.append((key, owner_kind, owner_guid, owner_label, vo))


# Back-compat name for the pre-reproduction call sites/tests: queueing is
# what "reporting" an ordering means now -- the final pass decides.
report_dropped_virtual_orderings = queue_virtual_orderings


def _identity_remap(context, explicit) -> dict:
    """`{source_guid_lower: target_guid_lower}` for this run."""
    remap = explicit
    if remap is None:
        plan = getattr(context, "_run_plan", None)
        remap = getattr(plan, "identity_remap", None)
    if remap is None:
        remap = getattr(context, "_identity_remap", None)
    return {
        str(k).lower(): str(v).lower()
        for k, v in dict(remap or {}).items() if k and v
    }


_TARGET_READ_FAILED = object()


def _target_object(target, guid: str, *, on_error=None):
    """Target object by GUID (fake `get_object_by_guid`, flexicon
    `Object`), or None when absent. flexicon `Object` raises
    FP_ParameterError for an absent GUID -- that is absence. Any other
    raise is a read failure: reported via `on_error(guid, exc)` and
    returned as `_TARGET_READ_FAILED`, never mislabeled not-in-target."""
    if target is None or not guid:
        return None
    getter = getattr(target, "get_object_by_guid", None)
    lookup = getter if callable(getter) else getattr(target, "Object", None)
    if not callable(lookup):
        return None
    try:
        return lookup(guid)
    except Exception as exc:  # noqa: BLE001 -- absent vs read failure
        if type(exc).__name__ == "FP_ParameterError":
            return None
        if on_error is not None:
            on_error(guid, exc)
        return _TARGET_READ_FAILED


def _resolve_guid(context, target, source_guid: str, remap: dict,
                  *, on_error=None):
    """`(target_guid, target_obj_or_None, resolves, read_failed)`.

    Resolves when the object was transferred this run (copy set; in
    Preview the value is a `True` placeholder and the object does not
    exist yet) or already exists in the target under its remapped GUID."""
    source_guid = (source_guid or "").lower()
    target_guid = remap.get(source_guid, source_guid)
    copy_set = getattr(context, "_copy_set", None) or {}
    copied = copy_set.get(source_guid)
    if copied is not None and copied is not True:
        return target_guid, copied, True, False
    found = _target_object(target, target_guid, on_error=on_error)
    if found is _TARGET_READ_FAILED:
        return target_guid, None, False, True
    if found is not None:
        return target_guid, found, True, False
    return target_guid, None, copied is True, False


def _member_guids(vo) -> list:
    """Ordered source member GUIDs of one ordering. Raises when the
    member sequence cannot be read -- the caller reports the ordering."""
    items = getattr(vo, "ItemsRS", None)
    if items is None:
        raise AttributeError("VirtualOrdering exposes no ItemsRS")
    return [_references._guid_str(item) for item in items]


def _final_pass(context, dropped, identity_remap, *, write: bool) -> None:
    queue = getattr(context, _QUEUE_KEY, None) or []
    if not queue:
        return
    # Drain first: a second final pass on this context is a no-op, and a
    # failure mid-pass cannot re-queue what was already reported.
    try:
        object.__setattr__(context, _QUEUE_KEY, [])
    except Exception:  # noqa: BLE001 -- queue came from this context
        pass
    target = getattr(context, "target_handle", None)
    remap = _identity_remap(context, identity_remap)
    for _key, owner_kind, owner_guid, owner_label, vo in queue:
        field = _field_label(vo)
        vo_guid = _references._guid_str(vo)

        def _report(item_name, item_guid, reason, _field=field):
            _report_virtual_ordering_drop(dropped, _drop_record(
                owner_kind, owner_guid, owner_label, _field, item_name,
                item_guid, reason), context)

        if not field or field == "VirtualOrdering":
            _report(field, vo_guid or owner_guid,
                    "custom virtual-list ordering has no field name (#310)")
            continue
        try:
            member_guids = _member_guids(vo)
        except Exception as exc:  # noqa: BLE001 -- reported, never silent
            _report(field, vo_guid or owner_guid,
                    "custom virtual-list order members unreadable: "
                    f"{type(exc).__name__}: {exc} (#310)")
            continue
        def _read_failed(guid, exc, _field=field):
            _report(_field, guid,
                    "custom virtual-list order target object could not be "
                    f"read by GUID: {type(exc).__name__}: {exc} (#310)")

        _owner_tguid, owner_obj, owner_resolves, owner_read_failed = \
            _resolve_guid(context, target, owner_guid, remap,
                          on_error=_read_failed)
        if not owner_resolves:
            if not owner_read_failed:
                _report(field, vo_guid or owner_guid,
                        "custom virtual-list order owner not in target (#310)")
            continue
        resolved: list = []
        for member_guid in member_guids:
            if not member_guid:
                _report(field, vo_guid or owner_guid,
                        "custom virtual-list order member has no GUID (#310)")
                continue
            target_guid, _obj, resolves, read_failed = _resolve_guid(
                context, target, member_guid, remap, on_error=_read_failed)
            if resolves:
                resolved.append(target_guid)
            elif not read_failed:
                _report(field, member_guid,
                        "custom virtual-list order item not in target "
                        "(#310)")
        if not write:
            continue
        if owner_obj is None:
            # Resolves only as a Preview placeholder -- Move must hold the
            # real target owner; without it nothing can be written.
            _report(field, vo_guid or owner_guid,
                    "custom virtual-list order owner not in target (#310)")
            continue
        _write_ordering(
            target, owner_obj, field, vo_guid, resolved, _report)


def _write_ordering(target, owner_obj, field, vo_guid, resolved, _report_drop):
    """Create-or-update the target ordering and verify the sequence."""
    ops = getattr(target, "VirtualOrdering", None)
    if ops is None or not hasattr(ops, "Create"):
        _report_drop(field, vo_guid,
               "WRITE_FAILED: target exposes no VirtualOrdering "
               "operations (flexicon too old) (#310)")
        return
    try:
        existing = None
        get_by_field = getattr(ops, "GetByField", None)
        if callable(get_by_field):
            existing = get_by_field(owner_obj, field)
        target_vo = existing
        if target_vo is None:
            target_vo = ops.Create(owner_obj, field, guid=vo_guid or None)
    except Exception as exc:  # noqa: BLE001 -- reported, never silent
        _report_drop(field, vo_guid,
               f"WRITE_FAILED: VirtualOrdering create failed: "
               f"{type(exc).__name__}: {exc} (#310)")
        return

    def _apply():
        ops.ApplySyncableProperties(
            target_vo, {"Field": field, "MemberGuids": list(resolved)})

    def _readback():
        return _member_guids(target_vo) == list(resolved)

    ok, detail = verified_write(
        _apply, _readback, label="VirtualOrdering.ItemsRS",
        catch=(Exception,))
    if not ok:
        _report_drop(field, vo_guid,
               f"WRITE_FAILED: custom virtual-list order sequence not "
               f"confirmed on read-back: {detail} (#310)")


def plan_virtual_orderings(context, dropped, identity_remap=None) -> None:
    """Preview final pass: report each queued ordering piece that will
    not resolve in the target. Writes nothing."""
    _final_pass(context, dropped, identity_remap, write=False)


def reproduce_virtual_orderings(context, dropped, identity_remap=None) -> None:
    """Move final pass: reproduce each queued ordering on the target,
    reporting every owner/item/write that does not arrive."""
    _final_pass(context, dropped, identity_remap, write=True)
