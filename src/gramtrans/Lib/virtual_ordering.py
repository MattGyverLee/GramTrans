"""VirtualOrdering (#310): report custom virtual-list order loss explicitly.

Full transfer (reproduce `VirtualOrdering` objects) is tracked in #310; until
then GramTrans must not silently drop lexical orderings on entries and senses.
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
else:
    from models import (  # type: ignore
        DroppedItemRecord,
        GrammarCategory,
        Skip,
        SkipReason,
        dropped_dedup_key,
    )
    import references as _references  # type: ignore

_log = logging.getLogger(__name__)

_INDEX_KEY = "_virtual_ordering_by_owner_guid"
_INDEX_ERROR_KEY = "_virtual_ordering_index_error"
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


def report_dropped_virtual_orderings(
        owner_kind: str,
        src_obj: Any,
        context: Any,
        dropped: list) -> None:
    """Emit one drop per VirtualOrdering whose source is `src_obj`.

    Called from the same sites for Move and Preview so drop sets match."""
    wired_dropped = getattr(context, "_dropped", None) if context is not None else None
    exec_skips = getattr(context, "_exec_skips", None) if context is not None else None
    if dropped is None and wired_dropped is None and exec_skips is None:
        return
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
    for vo in index.get(owner_guid.lower(), ()):
        vo_guid = _references._guid_str(vo)
        field = _field_label(vo)
        owner_label = _references._item_label(src_obj)
        _report_virtual_ordering_drop(dropped, DroppedItemRecord(
            owner_kind=owner_kind,
            owner_guid=owner_guid,
            owner_label=owner_label,
            field_name=field,
            item_name=field,
            item_guid=vo_guid or owner_guid,
            reason=_DROP_REASON,
        ), context)