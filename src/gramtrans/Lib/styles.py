"""User-created ``StStyle`` handling (#311).

Full style transfer and census promotion are tracked in #311; until the
engine can create styles on the target, GramTrans reports each source style
whose name is absent from the target's baseline style sheet (never silent).
"""
from __future__ import annotations

import logging
from typing import Any, Optional, Set

if __package__:
    from .models import (
        DroppedItemRecord,
        GrammarCategory,
        Skip,
        SkipReason,
        dropped_dedup_key,
    )
    from .config_views import _target_style_names
    from . import references as _references
else:
    from models import (  # type: ignore
        DroppedItemRecord,
        GrammarCategory,
        Skip,
        SkipReason,
        dropped_dedup_key,
    )
    from config_views import _target_style_names  # type: ignore
    import references as _references  # type: ignore

_log = logging.getLogger(__name__)

_DROP_REASON = "user-created style not transferred (#311)"
_BASELINE_KEY = "_styles_target_baseline_names"


def _iter_styles(project) -> list:
    try:
        coll = project.Cache.LangProject.StylesOC
    except (AttributeError, TypeError):
        return []
    try:
        return list(coll)
    except TypeError:
        return []


def _style_name(style: Any) -> Optional[str]:
    name = getattr(style, "Name", None) or getattr(style, "name", None)
    if name is None:
        return None
    text = str(name).strip()
    return text or None


def _langproject_owner(project) -> tuple[str, str]:
    try:
        lp = project.Cache.LangProject
    except (AttributeError, TypeError):
        return ("LangProject", "")
    guid = _references._guid_str(lp)
    label = getattr(lp, "Name", None) or "LangProject"
    return (guid or "", str(label))


def _baseline_names(target, context: Any = None) -> Set[str]:
    cached = getattr(context, _BASELINE_KEY, None) if context is not None else None
    if cached is not None:
        return cached
    names = _target_style_names(target) or set()
    if context is not None:
        try:
            object.__setattr__(context, _BASELINE_KEY, names)
        except Exception:  # noqa: BLE001 -- immutable fake context
            pass
    return names


def _append_once(dropped: list, record: DroppedItemRecord) -> None:
    key = dropped_dedup_key(record)
    for existing in dropped:
        if dropped_dedup_key(existing) == key:
            return
    dropped.append(record)


def _report_style_drop(dropped, record: DroppedItemRecord, context=None) -> None:
    """FR-010 collector when wired; else ``context._exec_skips`` (#138 / #763)."""
    wired_dropped = getattr(context, "_dropped", None) if context is not None else None
    if wired_dropped is not None:
        _append_once(wired_dropped, record)
        return
    exec_skips = getattr(context, "_exec_skips", None) if context is not None else None
    if exec_skips is not None:
        guid_for_skip = (record.owner_guid or record.item_guid or "").lower()
        item_label = record.item_name or (
            str(record.item_guid)[:8] if record.item_guid else "?")
        exec_skips.append(Skip(
            category=GrammarCategory.ENTRY,
            source_guid=guid_for_skip or "?",
            reason=SkipReason.DEPENDENCY_UNRESOLVED,
            detail=(
                f"{record.owner_kind}.{record.field_name}: {item_label} — "
                f"{record.reason}"
            ),
        ))
        return
    if dropped is not None:
        _append_once(dropped, record)


def report_missing_user_styles(
        source,
        target,
        dropped: list,
        *,
        context: Any = None) -> None:
    """One drop per source style name missing from the target baseline sheet.

    Move and Preview both call this so drop sets stay aligned (Principle III).
    """
    baseline = _baseline_names(target, context)
    owner_guid, owner_label = _langproject_owner(source)
    for style in _iter_styles(source):
        name = _style_name(style)
        if not name or name in baseline:
            continue
        style_guid = _references._guid_str(style)
        _report_style_drop(dropped, DroppedItemRecord(
            owner_kind="LangProject",
            owner_guid=owner_guid,
            owner_label=owner_label,
            field_name="StylesOC",
            item_name=name,
            item_guid=style_guid or owner_guid,
            reason=_DROP_REASON,
        ), context)


def collect_named_styles_from_tss(src_tss) -> Set[str]:
    """Style names referenced by ``ktptNamedStyle`` runs on a source ITsString."""
    names: Set[str] = set()
    if src_tss is None:
        return names
    named_style = 0
    try:
        from SIL.LCModel.Core.KernelInterfaces import FwTextPropType
        named_style = int(FwTextPropType.ktptNamedStyle)
    except Exception:  # noqa: BLE001 -- host-free tests use fakes
        pass
    try:
        run_count = int(src_tss.RunCount)
    except Exception:  # noqa: BLE001
        return names
    for i in range(run_count):
        try:
            props = src_tss.get_Properties(i)
            style = props.GetStrPropValue(named_style)
        except Exception:  # noqa: BLE001
            continue
        if style:
            names.add(str(style))
    return names


def report_missing_named_styles_in_tss(
        src_tss,
        target,
        *,
        owner_kind: str,
        owner_guid: str,
        owner_label: str,
        field_name: str,
        dropped: list,
        context: Any = None) -> None:
    """Drop when a rich-text run names a style absent from the target sheet."""
    target_names = _baseline_names(target, context)
    for name in collect_named_styles_from_tss(src_tss):
        if name in target_names:
            continue
        _report_style_drop(dropped, DroppedItemRecord(
            owner_kind=owner_kind,
            owner_guid=owner_guid,
            owner_label=owner_label,
            field_name=field_name,
            item_name=name,
            item_guid=owner_guid,
            reason="rich-text run names style absent on target (#311)",
        ), context)