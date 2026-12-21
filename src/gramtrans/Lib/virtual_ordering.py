"""VirtualOrdering (#310): report custom virtual-list order loss explicitly.

Full transfer (reproduce `VirtualOrdering` objects) is tracked in #310; until
then GramTrans must not silently drop lexical orderings on entries and senses.
"""
from __future__ import annotations

import logging
from typing import Any

if __package__:
    from .models import DroppedItemRecord, dropped_dedup_key
    from . import references as _references
else:
    from models import DroppedItemRecord, dropped_dedup_key  # type: ignore
    import references as _references  # type: ignore

_log = logging.getLogger(__name__)

_INDEX_KEY = "_virtual_ordering_by_owner_guid"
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


def _index_virtual_orderings(source_handle) -> dict[str, list]:
    """Map lower-cased owner GUID -> list of source VirtualOrdering objects."""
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
        _log.warning(
            "virtual_ordering: cannot enumerate VirtualOrdering: %s", exc)
        return {}
    except Exception as exc:  # noqa: BLE001 -- host enumeration is best-effort
        _log.warning(
            "virtual_ordering: VirtualOrdering enumeration failed: %s", exc,
            exc_info=True,
        )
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
    if source is None:
        cached = {}
    else:
        cached = _index_virtual_orderings(source)
    object.__setattr__(context, _INDEX_KEY, cached)
    return cached


def _append_once(dropped: list, record: DroppedItemRecord) -> None:
    key = dropped_dedup_key(record)
    for existing in dropped:
        if dropped_dedup_key(existing) == key:
            return
    dropped.append(record)


def report_dropped_virtual_orderings(
        owner_kind: str,
        src_obj: Any,
        context: Any,
        dropped: list) -> None:
    """Emit one drop per VirtualOrdering whose source is `src_obj`.

    Called from the same sites for Move and Preview so drop sets match."""
    if dropped is None:
        return
    owner_guid = _references._guid_str(src_obj)
    if not owner_guid:
        return
    index = _virtual_order_index(context)
    for vo in index.get(owner_guid.lower(), ()):
        vo_guid = _references._guid_str(vo)
        field = _field_label(vo)
        owner_label = _references._item_label(src_obj)
        _append_once(dropped, DroppedItemRecord(
            owner_kind=owner_kind,
            owner_guid=owner_guid,
            owner_label=owner_label,
            field_name=field,
            item_name=field,
            item_guid=vo_guid or owner_guid,
            reason=_DROP_REASON,
        ))