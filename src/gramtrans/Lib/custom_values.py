"""Issue #306: custom-field VALUES (spec 016 FR-008/FR-010/FR-011/SC-004).

flexicon's ``GetSyncableProperties`` never emits custom fields, so a transfer
used to create the field definitions and leave every one of them empty. This
module is the single reader/writer of custom-field values. It is called right
where an owner is created (entry, sense, sub-sense, example, allomorph, affix
process rule) and, with ``write=False``, from the Preview twin of each of those
sites, so both modes take the same decisions and count the same values.

Why not ``CustomFields.GetValue`` / ``SetValue``: both look the field up by the
object's CONCRETE class, and ``FindField("MoStemAllomorph", ...)`` finds none of
the fields declared on ``MoForm`` -- every allomorph value would fail. They also
reduce a multistring to one writing system and a list item to its short name.
So the field id is resolved once per run and per project, by (declared owner
class, name), and the value is moved through the data-access layer.

Rules:

* Field ids and writing-system handles are per project and never cross over.
* Only SELECTED fields are touched; a deselected one gets no write and no drop.
* An empty source value never clears the target -- except under true
  Overwrite (issue #22), where ``fill(overwrite=True)`` blanks exactly
  the rows ``overwrite_plan`` decides and Preview renders: empty-source
  values, target-only multistring alternatives (operator-SKIPped and
  unmapped-source writing systems protected), and target-only
  reference members, each verified by read-back. Owning StText and
  type-mismatched fields are held and reported, never cleared.
  An equal value is not rewritten (idempotent).
* Never silent: whatever cannot be written is a ``DroppedItemRecord``.
* A same-name field of a different type is not filled -- the wizard row says
  "Values will not be transferred into a mismatched field".
"""
from __future__ import annotations

import logging
from functools import cached_property
from types import SimpleNamespace
from typing import Any, Optional

if __package__:
    from .models import (
        CustomFieldFill, DroppedItemRecord, GrammarCategory, Skip, SkipReason,
    )
    from .verified_write import verified_add, verified_setattr, verified_write
else:  # pragma: no cover - script-mode import shim
    from models import (  # type: ignore
        CustomFieldFill, DroppedItemRecord, GrammarCategory, Skip, SkipReason,
    )
    from verified_write import (  # type: ignore
        verified_add, verified_setattr, verified_write,
    )

_log = logging.getLogger("gramtrans.Lib.custom_values")

# CellarPropertyType values.
_BOOLEAN, _INTEGER, _GENDATE, _STRING = 1, 2, 8, 13
_MULTI_STRING, _MULTI_UNICODE = 14, 16
_MULTI = frozenset((_MULTI_STRING, _MULTI_UNICODE))  # one accessor for both
_REF_ATOMIC = 24
_REF_SEQUENCE = 28
_REF_VECTOR = frozenset((26, _REF_SEQUENCE))  # 26 = ReferenceCollection
_OWNING_ATOMIC = 23
_OWNING_VECTOR = frozenset((25, 27))
_TYPE_MASK = 0x1F                     # GetFieldType carries flag bits above it


def _cats():
    if __package__:
        from . import categories as c
    else:  # pragma: no cover
        import categories as c  # type: ignore
    return c


def _skip_category_for_custom(owner_class, ctx=None):
    cat = getattr(ctx, "_closure_category", None) if ctx is not None else None
    if cat is not None:
        return cat
    if owner_class in ("MoAffixProcess", "MoMorphAdhocProhib", "MoAlloAdhocProhib"):
        return GrammarCategory.AFFIX_TEMPLATES
    return GrammarCategory.ENTRY


def _report_custom_field_drop(dropped, record, ctx=None) -> None:
    """Drop list when wired, else one run-report Skip (#416 / #138 / #319 / #735).

    Precedence: ``context._dropped`` → ``context._exec_skips`` → local
    ``dropped``. Host-free closure walks pass throwaway ``dropped=[]`` while
    only ``_exec_skips`` is wired (#735 class); routing on the local list
    first would discard multiparagraph and other custom-field losses."""
    wired_dropped = getattr(ctx, "_dropped", None) if ctx is not None else None
    if wired_dropped is not None:
        _cats()._append_dropped_once(wired_dropped, record)
        return
    exec_skips = getattr(ctx, "_exec_skips", None) if ctx is not None else None
    if exec_skips is not None:
        guid_for_skip = (record.owner_guid or "").lower()
        exec_skips.append(Skip(
            category=_skip_category_for_custom(record.owner_kind, ctx),
            source_guid=guid_for_skip or "?",
            reason=SkipReason.DEPENDENCY_UNRESOLVED,
            detail=f"{record.field_name}: {record.item_name} — {record.reason}",
        ))
        return
    if dropped is not None:
        _cats()._append_dropped_once(dropped, record)


def _sda(project):
    """The project's data-access object, as the managed interface when live
    (only that one exposes GenDate)."""
    sda = project.Cache.DomainDataByFlid
    if _cats()._is_dotnet(sda):
        from SIL.LCModel.Application import ISilDataAccessManaged
        return ISilDataAccessManaged(sda)
    return sda


def _field_type(project, flid) -> int:
    """Masked CellarPropertyType of `flid`; 0 when it cannot be read."""
    field_type = _cats()._harvest_field_shape(project, flid)[0]
    if not field_type:
        try:
            field_type = int(project.Cache.MetaDataCacheAccessor.GetFieldType(flid))
        except Exception:  # noqa: BLE001 -- unknown type, reported by the caller
            return 0
    return field_type & _TYPE_MASK


def _ws_id(project, handle, known) -> str:
    """WS id for `handle`. `known` covers the ACTIVE writing systems only, so an
    alternative in an inactive one is named through the factory."""
    ws_id = known.get(handle)
    if ws_id is None:
        try:
            ws_id = project.Cache.WritingSystemFactory.GetStrFromWs(handle)
        except Exception:  # noqa: BLE001 -- unnamed handle, still reported
            ws_id = None
    return ws_id or "ws-handle %s" % handle


def _alternatives(sda, hvo, flid) -> dict:
    """`{ws_handle: tss}` of every NON-EMPTY alternative actually stored, active
    writing system or not."""
    multi = sda.get_MultiStringProp(hvo, flid)
    out = {}
    for i in range(multi.StringCount):
        tss, handle = multi.GetStringFromIndex(i, 0)
        if tss is not None and _cats()._tss_read_text(tss):
            out[int(handle)] = tss
    return out


class _Field:
    """One selected custom field with its id and type on each side."""

    def __init__(self, record, target, writing):
        self.owner_class = record.owner_class
        self.name = record.name
        self.key = (record.owner_class, record.name)
        self.src_flid = record.field_id
        self.type = int(record.field_type or 0) & _TYPE_MASK
        self.outcomes = {}            # owner source guid -> value landed?
        self.lossy = set()            # owners whose landed value lost a part
        self.tgt_list = ""            # root GUID of the list the target field uses
        self.loses_formatting = False # MultiString -> plain-text MultiUnicode
        self.tgt_flid = None
        try:
            self.tgt_flid = target.CustomFields.FindField(
                record.owner_class, record.name) or None
        except Exception as exc:  # noqa: BLE001 -- reported per value below
            _log.warning("FindField(%s, %r) failed on the target: %s",
                         record.owner_class, record.name, exc)
        # Why NO value of this field can be written; "" when it can.
        self.blocked = ""
        if self.tgt_flid is None:
            # In Preview a NEW field has no target id yet: Move creates it
            # before any value is written.
            if writing:
                self.blocked = "the custom field does not exist in the target"
        else:
            tgt_type = _field_type(target, self.tgt_flid)
            self.loses_formatting = (
                (self.type, tgt_type) == (_MULTI_STRING, _MULTI_UNICODE))
            if self.type == _REF_ATOMIC or self.type in _REF_VECTOR:
                self.tgt_list = str(_cats()._harvest_field_shape(
                    target, self.tgt_flid)[2] or "").lower()
            if tgt_type != self.type and not {tgt_type, self.type} <= _MULTI:
                label = _cats().custom_field_type_label
                self.blocked = (
                    "the target's field has a different type (source %s, target "
                    "%s); values are not transferred into a mismatched field"
                    % (label(self.type), label(tgt_type)))


class ValueFiller:
    """The run's custom-field value state: which fields, and what happened."""

    def __init__(self, source, target, records, ws_map, write,
                 pending_ws=()):
        self.source, self.target, self.write = source, target, write
        # Preview only: target writing systems Move creates before any value.
        self.pending_ws = frozenset() if write else frozenset(pending_ws)
        self.ws_map = ws_map or {}
        self.fields = {}
        for record in records:
            self.fields.setdefault(record.owner_class, []).append(
                _Field(record, target, write))

    # Resolved on first use, i.e. inside `fill`'s guard: a handle that cannot
    # supply them costs the values (reported), not the whole run.
    @cached_property
    def _src(self):
        return _sda(self.source)

    @cached_property
    def _tgt(self):
        return _sda(self.target)

    @cached_property
    def _src_ids(self):
        return _cats()._ws_id_by_handle(self.source, include_stored_inactive=True)

    @cached_property
    def _tgt_handles(self):
        return {i: h for h, i in
                _cats()._ws_id_by_handle(self.target).items()}

    # -- public ------------------------------------------------------------
    def fill(self, owner_class, src_obj, new_obj, dropped, owner_guid="",
             owner_label=None, only_if_empty=False, ctx=None,
             overwrite=False, skipped_ws=()) -> None:
        """Copy every selected custom field of `owner_class` from `src_obj` to
        `new_obj` (None in Preview). Never raises. `only_if_empty` keeps a
        target value that is already set (fill-gaps merge). `overwrite`
        (true Overwrite, issue #22; never with `only_if_empty`) also
        blanks the pre-fill ``overwrite_plan`` rows on the target --
        Merge/fill-gaps never blank."""
        fields = self.fields.get(owner_class, ())
        # The blanking decision is taken BEFORE any fill write, from the
        # pre-overwrite target, exactly as Preview took it.
        plans = {}
        if overwrite and self.write and new_obj is not None:
            for field in fields:
                try:
                    plans[field.key] = self._overwrite_plan_field(
                        field, src_obj, new_obj, skipped_ws)
                except Exception as exc:  # noqa: BLE001 -- reported below
                    plans[field.key] = [(
                        field, "held", None, None,
                        "overwrite blanking not decided: %s: %s"
                        % (type(exc).__name__, exc))]
        landed_by_key = {}
        for field in fields:
            lost = []

            def drop(item, reason, item_guid="", relocated=False, _f=field,
                     lost=lost):
                if not relocated:
                    lost.append(item)
                _report_custom_field_drop(dropped, DroppedItemRecord(
                    owner_kind=owner_class, owner_guid=owner_guid,
                    owner_label=(_cats()._owner_label_for(owner_class, src_obj)
                                 if owner_label is None else owner_label),
                    field_name="custom field %s.%s" % _f.key,
                    item_name=item, item_guid=item_guid, reason=reason,
                    relocated=relocated), ctx)
            try:
                landed = self._fill_one(field, src_obj, new_obj, drop,
                                        only_if_empty)
            except Exception as exc:  # noqa: BLE001 -- LCM/COM failures are wide
                _log.warning("custom field %s.%s on %s: %s", owner_class,
                             field.name, owner_guid, exc, exc_info=True)
                drop("value", "value not transferred (%s: %s)"
                     % (type(exc).__name__, exc))
                landed = False
            landed_by_key[field.key] = landed
            if landed is not None:
                field.outcomes[owner_guid] = landed
                if landed and lost:
                    field.lossy.add(owner_guid)
        for field in fields:
            for entry in plans.get(field.key, ()):
                def drop(item, reason, item_guid="", relocated=False,
                         _f=field):
                    _report_custom_field_drop(dropped, DroppedItemRecord(
                        owner_kind=owner_class, owner_guid=owner_guid,
                        owner_label=(
                            _cats()._owner_label_for(owner_class, src_obj)
                            if owner_label is None else owner_label),
                        field_name="custom field %s.%s" % _f.key,
                        item_name=item, item_guid=item_guid, reason=reason,
                        relocated=relocated), ctx)
                self._apply_overwrite_entry(
                    entry, new_obj, drop,
                    fill_landed=landed_by_key.get(field.key))

    def counts(self, planned=None) -> tuple:
        """One `CustomFieldFill` per selected field, empty ones included.
        `planned` is the plan's own tuple when this is the Move side."""
        plan = {(p.owner_class, p.field_name): p for p in (planned or ())}
        rows = []
        for fields in self.fields.values():
            for f in fields:
                before = plan.get(f.key)
                landed = sum(1 for ok in f.outcomes.values() if ok)
                rows.append(CustomFieldFill(
                    owner_class=f.owner_class, field_name=f.name,
                    # Move runs after the definitions were created, so only the
                    # plan still knows which ones were new.
                    is_new=(before.is_new if before is not None
                            else f.tgt_flid is None),
                    planned=before.planned if before is not None else landed,
                    filled=landed if self.write else 0,
                    dropped=len(f.outcomes) - landed,
                    partial=len(f.lossy)))
        return tuple(rows)

    # -- true Overwrite blanking (issue #22) --------------------------------
    def overwrite_plan(self, owner_class, src_obj, tgt_obj, skipped_ws=()):
        """Blanking rows true Overwrite performs on `tgt_obj`, as
        ``conflict.OverwriteDeletion`` (``kind="custom"``, or
        ``kind="held"`` with the reason in ``target_value`` for a shape
        that must not be cleared). Preview renders these; Move's
        ``fill(overwrite=True)`` applies the same per-field plan."""
        if __package__:
            from .conflict import OverwriteDeletion
        else:  # pragma: no cover
            from conflict import OverwriteDeletion  # type: ignore
        rows = []
        for field in self.fields.get(owner_class, ()):
            try:
                entries = self._overwrite_plan_field(
                    field, src_obj, tgt_obj, skipped_ws)
            except Exception as exc:  # noqa: BLE001 -- a REPORT row, not silence
                entries = [(field, "held", None, None,
                            "overwrite blanking not decided: %s: %s"
                            % (type(exc).__name__, exc))]
            for _f, action, ws_id, target_value, payload in entries:
                rows.append(OverwriteDeletion(
                    "custom field %s.%s" % field.key, ws_id,
                    target_value,
                    kind="held" if action == "held" else "custom",
                    source_value=payload if action == "held" else None))
        return tuple(rows)

    def snapshot(self, owner_class, tgt_obj) -> dict:
        """Pre-overwrite target values for the residue undo trail."""
        out, errors = {}, []
        for field in self.fields.get(owner_class, ()):
            if field.tgt_flid is None or tgt_obj is None:
                continue
            try:
                value = self._target_value_repr(field, tgt_obj)
            except Exception as exc:  # noqa: BLE001 -- named in snapshot
                errors.append("CustomField.%s.%s unreadable: %s: %s"
                              % (field.key + (type(exc).__name__, exc)))
                value = None
            if value is not None:
                out["CustomField.%s.%s" % field.key] = value
        if errors:
            out["_custom_snapshot_errors"] = errors
        return out

    def _target_value_repr(self, field, tgt_obj):
        hvo, flid, kind = tgt_obj.Hvo, field.tgt_flid, field.type
        c = _cats()
        if kind in _MULTI:
            alts = _alternatives(self._tgt, hvo, flid)
            if not alts:
                return None
            known = {h: i for i, h in self._tgt_handles.items()}
            return {_ws_id(self.target, h, known):
                    c._tss_read_text(t) for h, t in alts.items()}
        if kind == _STRING:
            text = c._tss_read_text(self._tgt.get_StringProp(hvo, flid))
            return text or None
        if kind in (_INTEGER, _BOOLEAN, _GENDATE):
            getter = {_INTEGER: "get_IntProp", _BOOLEAN: "get_BooleanProp",
                      _GENDATE: "get_GenDateProp"}[kind]
            value = getattr(self._tgt, getter)(hvo, flid)
            empty = value.IsEmpty if kind == _GENDATE else not value
            return None if empty else repr(value)
        if kind == _REF_ATOMIC or kind in _REF_VECTOR:
            items = self._items(self._tgt, kind, hvo, flid)
            return [self._hvo_guid(i) for i in items] or None
        if kind == _OWNING_ATOMIC:
            tgt_hvo = self._tgt.get_ObjectProp(hvo, flid)
            if not tgt_hvo:
                return None
            obj = self._object(self.target, int(tgt_hvo))
            return self._st_text_paragraph_texts(obj) or None
        return None

    def _hvo_guid(self, hvo) -> str:
        try:
            return str(self._object(self.target, int(hvo)).Guid).lower()
        except Exception:  # noqa: BLE001 -- hvo still identifies it locally
            return "hvo:%s" % hvo

    def _overwrite_plan_field(self, field, src_obj, tgt_obj, skipped_ws):
        """``[(field, action, ws_id, target_value, payload)]`` for one field.

        Actions: ``multi_alt`` (payload target WS handle), ``string``,
        ``scalar`` (payload clear value), ``ref_atomic``, ``ref_member``
        (payload target hvo), ``held`` (payload reason; reported, never
        cleared). Empty when nothing would be blanked.
        """
        if field.tgt_flid is None or tgt_obj is None:
            return []
        c = _cats()
        src_hvo, tgt_hvo = src_obj.Hvo, tgt_obj.Hvo
        kind = field.type
        skipped = {str(t) for t in (skipped_ws or ())}

        def held(reason, target_value=None):
            return [(field, "held", None, target_value, reason)]

        if kind in _MULTI:
            source = _alternatives(self._src, src_hvo, field.src_flid)
            target = _alternatives(self._tgt, tgt_hvo, field.tgt_flid)
            if not target:
                return []
            src_text_ids = {_ws_id(self.source, h, self._src_ids)
                            for h in source}
            mapped_ids = {self.ws_map.get(i, i) for i in src_text_ids
                          if i not in skipped}
            known = {h: i for i, h in self._tgt_handles.items()}
            entries = []
            for handle, tss in target.items():
                tgt_id = _ws_id(self.target, handle, known)
                if tgt_id in mapped_ids or tgt_id in skipped:
                    continue
                if tgt_id in src_text_ids:
                    continue  # unmapped source text protects this alt
                entries.append((field, "multi_alt", tgt_id,
                                c._tss_read_text(tss), handle))
            if entries and field.blocked:
                return held(field.blocked,
                            [e[3] for e in entries])
            return entries
        if kind == _STRING:
            src_text = c._tss_read_text(
                self._src.get_StringProp(src_hvo, field.src_flid))
            tgt_text = c._tss_read_text(
                self._tgt.get_StringProp(tgt_hvo, field.tgt_flid))
            if src_text or not tgt_text:
                return []
            if field.blocked:
                return held(field.blocked, tgt_text)
            return [(field, "string", None, tgt_text, None)]
        if kind in (_INTEGER, _BOOLEAN, _GENDATE):
            getter = {_INTEGER: "get_IntProp", _BOOLEAN: "get_BooleanProp",
                      _GENDATE: "get_GenDateProp"}[kind]

            def is_empty(v):
                return v.IsEmpty if kind == _GENDATE else not v
            src_value = getattr(self._src, getter)(src_hvo, field.src_flid)
            tgt_value = getattr(self._tgt, getter)(tgt_hvo, field.tgt_flid)
            if not is_empty(src_value) or is_empty(tgt_value):
                return []
            if field.blocked:
                return held(field.blocked, repr(tgt_value))
            clear = src_value if kind == _GENDATE else (
                False if kind == _BOOLEAN else 0)
            return [(field, "scalar", None, repr(tgt_value), clear)]
        if kind == _REF_ATOMIC or kind in _REF_VECTOR:
            src_items = self._items(self._src, kind, src_hvo, field.src_flid)
            tgt_items = self._items(self._tgt, kind, tgt_hvo, field.tgt_flid)
            if not tgt_items:
                return []
            src_guids = set()
            for item in src_items:
                try:
                    src_guids.add(str(self._object(
                        self.source, item).Guid).lower())
                except Exception:  # noqa: BLE001 -- unidentifiable: hold all
                    return held("source reference member unreadable; "
                                "target members kept")
            entries = []
            for item in tgt_items:
                guid = self._hvo_guid(item)
                if guid not in src_guids:
                    entries.append((field,
                                    "ref_atomic" if kind == _REF_ATOMIC
                                    else "ref_member",
                                    None, guid, item))
            if entries and field.blocked:
                return held(field.blocked, [e[3] for e in entries])
            return entries
        if kind == _OWNING_ATOMIC:
            if self._src.get_ObjectProp(src_hvo, field.src_flid):
                return []  # fill replaces the paragraphs wholesale
            tgt_st_hvo = self._tgt.get_ObjectProp(tgt_hvo, field.tgt_flid)
            if not tgt_st_hvo:
                return []
            obj = self._object(self.target, int(tgt_st_hvo))
            texts = self._st_text_paragraph_texts(obj)
            if not texts:
                return []
            return held("owning StText custom field is not blanked "
                        "(deleting owned text is held for live "
                        "verification)", texts)
        if kind in _OWNING_VECTOR:
            if self._src.get_VecSize(src_hvo, field.src_flid):
                return []
            if self._tgt.get_VecSize(tgt_hvo, field.tgt_flid):
                return held("owning-collection custom field is not "
                            "blanked (deleting owned children is held "
                            "for live verification)")
        return []

    def _apply_overwrite_entry(self, entry, tgt_obj, _drop, fill_landed):
        field, action, ws_id, target_value, payload = entry
        item = ws_id or "value"
        if action == "held":
            _drop(item, "overwrite blanking not applied: %s" % payload)
            return
        if action == "ref_member" and fill_landed is False:
            # The source members did not land; removing target-only
            # members now would leave the field emptier than either side.
            _drop(item, "overwrite blanking not applied: source value "
                        "did not land, target member kept",
                  item_guid=str(target_value))
            return
        c = _cats()
        hvo, flid = tgt_obj.Hvo, field.tgt_flid
        try:
            if action == "multi_alt":
                self._tgt.SetMultiStringAlt(
                    hvo, flid, payload, c._tss_make_string("", payload))
                ok = payload not in _alternatives(self._tgt, hvo, flid)
            elif action == "string":
                self._tgt.SetString(
                    hvo, flid, c._tss_make_string(
                        "", getattr(self.target.Cache,
                                    "DefaultAnalWs", None)))
                ok = not c._tss_read_text(
                    self._tgt.get_StringProp(hvo, flid))
            elif action == "scalar":
                setter = {_INTEGER: "SetInt", _BOOLEAN: "SetBoolean",
                          _GENDATE: "SetGenDate"}[field.type]
                getter = {_INTEGER: "get_IntProp",
                          _BOOLEAN: "get_BooleanProp",
                          _GENDATE: "get_GenDateProp"}[field.type]
                getattr(self._tgt, setter)(hvo, flid, payload)
                got = getattr(self._tgt, getter)(hvo, flid)
                ok = got.IsEmpty if field.type == _GENDATE else not got
            elif action == "ref_atomic":
                ok, _detail = verified_write(
                    lambda: self._tgt.SetObjProp(hvo, flid, 0),
                    lambda: not self._tgt.get_ObjectProp(hvo, flid),
                    label="custom field SetObjProp", catch=(Exception,))
            elif action == "ref_member":
                current = self._items(self._tgt, field.type, hvo, flid)
                if payload in current:
                    wanted = [i for i in current if i != payload]
                    values = wanted
                    if c._is_dotnet(self._tgt):
                        from System import Array, Int32
                        values = Array[Int32](wanted)
                    ok, _detail = verified_write(
                        lambda: self._tgt.Replace(
                            hvo, flid, 0, len(current), values, len(wanted)),
                        lambda: payload not in self._items(
                            self._tgt, field.type, hvo, flid),
                        label="custom field Replace", catch=(Exception,))
                else:
                    ok = True  # already gone: idempotent re-run
            else:  # pragma: no cover - plan actions are closed above
                ok = False
        except Exception as exc:  # noqa: BLE001 -- recorded, never silent
            _drop(item, "overwrite blanking not applied: %s: %s"
                  % (type(exc).__name__, exc),
                  item_guid=str(target_value) if action.startswith("ref")
                  else "")
            return
        if not ok:
            _drop(item, "overwrite blanking not applied: value still "
                        "present on read-back",
                  item_guid=str(target_value) if action.startswith("ref")
                  else "")

    # -- one value ---------------------------------------------------------
    def _fill_one(self, field, src_obj, new_obj, drop, only_if_empty):
        """True = landed (or would), False = dropped, None = nothing to copy."""
        hvo, flid, kind = src_obj.Hvo, field.src_flid, field.type
        tgt_hvo = new_obj.Hvo if self.write else None
        args = (field, hvo, flid, tgt_hvo, drop, only_if_empty)
        if kind in _MULTI:
            return self._multi(*args)
        if kind == _STRING:
            return self._string(*args)
        if kind in (_INTEGER, _BOOLEAN, _GENDATE):
            return self._scalar(*args)
        if kind == _REF_ATOMIC or kind in _REF_VECTOR:
            return self._references(*args)
        if kind == _OWNING_ATOMIC:
            return self._owning_st_text(*args)
        if self._unsupported_has_value(kind, hvo, flid):
            drop("value", field.blocked or "values of type %r are not supported"
                 % _cats().custom_field_type_label(kind))
            return False
        return None

    def _multi(self, field, hvo, flid, tgt_hvo, drop, only_if_empty):
        c = _cats()
        source = _alternatives(self._src, hvo, flid)
        if not source:
            return None
        if field.blocked:
            drop("value", field.blocked)
            return False
        landed = False
        for handle, tss in source.items():
            src_id = _ws_id(self.source, handle, self._src_ids)
            tgt_id = self.ws_map.get(src_id, src_id)
            if not self._has_target_ws(tgt_id):
                drop(src_id, "no active target writing system %r for this "
                     "alternative" % tgt_id)
                continue
            if field.loses_formatting and self._is_formatted(tss):
                drop(src_id, "relocated: the target's field holds plain text, so "
                     "the text is kept without its formatting", relocated=True)
            tgt_ws = self._tgt_handles.get(tgt_id)
            if not self.write:
                landed = True
                continue

            def read(ws=tgt_ws):
                return self._tgt.get_MultiStringAlt(tgt_hvo, field.tgt_flid, ws)
            current = c._tss_read_text(read())
            if current and (only_if_empty or current == c._tss_read_text(tss)):
                landed = True
                continue
            self._tgt.SetMultiStringAlt(
                tgt_hvo, field.tgt_flid, tgt_ws, self._localize(tss, tgt_ws))
            if c._tss_read_text(read()) != c._tss_read_text(tss):
                drop(src_id, "alternative not present on read-back")
            else:
                landed = True
        return landed

    def _string(self, field, hvo, flid, tgt_hvo, drop, only_if_empty):
        c = _cats()
        tss = self._src.get_StringProp(hvo, flid)
        text = c._tss_read_text(tss) if tss is not None else None
        if not text:
            return None
        if field.blocked:
            drop("value", field.blocked)
            return False
        for handle in self._run_handles(tss):
            src_id = _ws_id(self.source, handle, self._src_ids)
            tgt_id = self.ws_map.get(src_id, src_id)
            if not self._has_target_ws(tgt_id):
                # The text survives; only its language label changes.
                drop(src_id, "relocated: no active target writing system %r; the "
                     "text is kept in the default analysis writing system" % tgt_id,
                     relocated=True)
        if not self.write:
            return True
        current = c._tss_read_text(
            self._tgt.get_StringProp(tgt_hvo, field.tgt_flid))
        if current and (only_if_empty or current == text):
            return True
        self._tgt.SetString(tgt_hvo, field.tgt_flid, self._localize(
            tss, getattr(self.target.Cache, "DefaultAnalWs", None)))
        return self._verify(drop, text, c._tss_read_text(
            self._tgt.get_StringProp(tgt_hvo, field.tgt_flid)))

    def _scalar(self, field, hvo, flid, tgt_hvo, drop, only_if_empty):
        getter, setter = {
            _INTEGER: ("get_IntProp", "SetInt"),
            _BOOLEAN: ("get_BooleanProp", "SetBoolean"),
            _GENDATE: ("get_GenDateProp", "SetGenDate"),
        }[field.type]

        def is_empty(v):  # 0 / False are LCM's "never set"
            return v.IsEmpty if field.type == _GENDATE else not v
        value = getattr(self._src, getter)(hvo, flid)
        if is_empty(value):
            return None
        if field.blocked:
            drop("value", field.blocked)
            return False
        if not self.write:
            return True
        current = getattr(self._tgt, getter)(tgt_hvo, field.tgt_flid)
        if current == value or (only_if_empty and not is_empty(current)):
            return True
        getattr(self._tgt, setter)(tgt_hvo, field.tgt_flid, value)
        return self._verify(
            drop, value, getattr(self._tgt, getter)(tgt_hvo, field.tgt_flid))

    def _references(self, field, hvo, flid, tgt_hvo, drop, only_if_empty):
        """List items, matched by GUID -- never by their short name."""
        src_items = self._items(self._src, field.type, hvo, flid)
        if not src_items:
            return None
        if field.blocked:
            drop("value", field.blocked)
            return False
        wanted = []
        for item in src_items:
            obj = self._object(self.source, item)
            try:
                match = int(self._tgt.get_ObjFromGuid(obj.Guid))
                reason = ""
                if field.tgt_list:
                    _list_errors = []
                    _list_guid = self._list_guid(
                        match, on_error=_list_errors.append)
                    if _list_errors:
                        # Unverifiable is not verified: "" used to pass
                        # the wrong-list check below, writing a value
                        # whose list membership was never confirmed.
                        _exc = _list_errors[0]
                        reason = ("could not verify list item belongs to "
                                  "the list the target's field uses "
                                  "(%s: %s); value not transferred"
                                  % (type(_exc).__name__, _exc))
                    elif _list_guid not in ("", field.tgt_list):
                        reason = ("list item belongs to a different list "
                                  "than the one the target's field uses")
            except Exception:  # noqa: BLE001 -- KeyNotFoundException on a miss
                reason = "list item not present in the target"
            if not reason:
                wanted.append(match)
            else:
                if __package__:
                    from .references import _item_label
                else:  # pragma: no cover
                    from references import _item_label  # type: ignore
                guid = str(obj.Guid).lower()
                drop(_item_label(obj) or guid,
                     reason, item_guid=guid)
        if not wanted:
            return False
        if not self.write:
            return True
        current = self._items(self._tgt, field.type, tgt_hvo, field.tgt_flid)
        if current == wanted or (only_if_empty and current):
            return True
        if field.type == _REF_ATOMIC:
            self._tgt.SetObjProp(tgt_hvo, field.tgt_flid, wanted[0])
        else:
            values = wanted
            if _cats()._is_dotnet(self._tgt):
                from System import Array, Int32
                values = Array[Int32](wanted)
            self._tgt.Replace(tgt_hvo, field.tgt_flid, 0, len(current),
                              values, len(wanted))
        # Only a sequence guarantees its order.
        order = list if field.type == _REF_SEQUENCE else sorted
        return self._verify(drop, order(wanted), order(self._items(
            self._tgt, field.type, tgt_hvo, field.tgt_flid)))

    def _owning_st_text(self, field, hvo, flid, tgt_hvo, drop, only_if_empty):
        """Issue #319: Multiparagraph Text custom fields own an ``StText``."""
        src_hvo = self._src.get_ObjectProp(hvo, flid)
        if not src_hvo:
            return None
        src_st = self._object(self.source, int(src_hvo))
        if not self._is_st_text(src_st):
            drop("value", field.blocked or (
                "values of type %r are not supported"
                % _cats().custom_field_type_label(_OWNING_ATOMIC)))
            return False
        src_texts = self._st_text_paragraph_texts(src_st)
        if not src_texts:
            return None
        if field.blocked:
            drop("value", field.blocked)
            return False
        if not self.write:
            return True
        try:
            tgt_st = self._ensure_target_st_text(tgt_hvo, field.tgt_flid)
        except Exception as exc:  # noqa: BLE001 -- factory / SetObjProp failures
            _log.warning(
                "custom field %s.%s: target StText not created: %s",
                field.owner_class, field.name, exc, exc_info=True,
            )
            drop("value", "multiparagraph value not transferred (%s: %s)"
                 % (type(exc).__name__, exc))
            return False
        if only_if_empty and self._st_text_paragraph_texts(tgt_st):
            return True
        if not self._copy_st_text_paragraphs(src_st, tgt_st, drop):
            return False
        return self._verify(
            drop, src_texts, self._st_text_paragraph_texts(tgt_st))

    # -- helpers -----------------------------------------------------------
    def _has_target_ws(self, ws_id) -> bool:
        return ws_id in self._tgt_handles or ws_id in self.pending_ws

    def _list_guid(self, hvo, on_error=None) -> str:
        """Root GUID of the list target item `hvo` is in; "" when unknown.

        "" alone used to pass the caller's wrong-list check, so a read
        failure was indistinguishable from a verified match. The
        failure is now handed to ``on_error(exc)``; the caller drops
        the value with that reason instead of writing it unverified."""
        try:
            item = self._object(self.target, hvo)
            if _cats()._is_dotnet(item):
                from SIL.LCModel import ICmPossibility
                item = ICmPossibility(item)
            return str(item.OwningList.Guid).lower()
        except Exception as exc:  # noqa: BLE001 -- reported via on_error
            if on_error is not None:
                on_error(exc)
            return ""

    @staticmethod
    def _is_formatted(tss) -> bool:
        """More than one run, or any run property besides the writing system."""
        runs = int(getattr(tss, "RunCount", 1))
        if runs != 1:
            return runs > 1
        if not hasattr(tss, "get_Properties"):
            return False
        props = tss.get_Properties(0)
        return int(props.IntPropCount) > 1 or int(props.StrPropCount) > 0

    @staticmethod
    def _verify(drop, want, got) -> bool:
        if got == want:
            return True
        drop("value", "value not present on read-back")
        return False

    @staticmethod
    def _items(sda, kind, hvo, flid) -> list:
        if kind == _REF_ATOMIC:
            item = sda.get_ObjectProp(hvo, flid)
            return [int(item)] if item else []
        return [int(sda.get_VecItem(hvo, flid, i))
                for i in range(sda.get_VecSize(hvo, flid))]

    @staticmethod
    def _object(project, hvo):
        return project.Cache.ServiceLocator.ObjectRepository.GetObject(hvo)

    @staticmethod
    def _is_st_text(obj) -> bool:
        if obj is None:
            return False
        if getattr(obj, "ClassName", "") == "StText":
            return True
        if hasattr(obj, "paragraphs"):
            return True
        if hasattr(obj, "ParagraphsOS"):
            return True
        if _cats()._is_dotnet(obj):
            try:
                from SIL.LCModel import IStText  # lazy -- host-only
                IStText(obj)
                return True
            except Exception:  # noqa: BLE001 -- not an StText
                return False
        return False

    def _st_text_paragraph_texts(self, st_text) -> list:
        """Whitespace-stripped paragraph bodies in order (read-back helper)."""
        c = _cats()
        out = []
        if hasattr(st_text, "paragraphs"):
            for text in st_text.paragraphs:
                snippet = " ".join(str(text).split())
                if snippet:
                    out.append(snippet)
            return out
        paras = getattr(st_text, "ParagraphsOS", None) or []
        for para in paras:
            try:
                from .categories import _as_st_txt_para
            except ImportError:  # pragma: no cover
                from categories import _as_st_txt_para  # type: ignore
            txt_para = _as_st_txt_para(para)
            tss = getattr(txt_para, "Contents", None)
            text = c._tss_read_text(tss) if tss is not None else ""
            snippet = " ".join(str(text or "").split())
            if snippet:
                out.append(snippet)
        return out

    def _ensure_target_st_text(self, tgt_hvo, tgt_flid):
        hvo = self._tgt.get_ObjectProp(tgt_hvo, tgt_flid)
        if hvo:
            return self._object(self.target, int(hvo))
        if __package__:
            from . import owned as _owned
        else:  # pragma: no cover
            import owned as _owned  # type: ignore
        factory = _owned._get_owned_factory(self.target, "IStTextFactory")
        new_st = factory.Create()
        # R6 verified write: SetObjProp must read back as the new
        # StText's hvo -- a silent no-op would copy paragraphs into an
        # unowned StText and count the value landed. Failure raises
        # WRITE_FAILED into _owning_st_text's existing drop path (a
        # raising SetObjProp still propagates as itself, catch=()).
        want_hvo = int(new_st.Hvo)
        ok, detail = verified_write(
            lambda: self._tgt.SetObjProp(tgt_hvo, tgt_flid, want_hvo),
            lambda: int(self._tgt.get_ObjectProp(tgt_hvo, tgt_flid) or 0)
            == want_hvo,
            label="StText SetObjProp", catch=(), log=_log)
        if not ok:
            raise RuntimeError(f"WRITE_FAILED: {detail}")
        return new_st

    def _copy_st_text_paragraphs(self, src_st, tgt_st, drop) -> bool:
        c = _cats()
        if hasattr(src_st, "paragraphs"):
            texts = [str(t) for t in src_st.paragraphs if str(t).strip()]
            # R6 verified write (duck seam): an unlanded assignment
            # drops + reports not-landed, never counted as copied.
            ok, detail = verified_setattr(
                tgt_st, "paragraphs", list(texts),
                label="StText.paragraphs", catch=(Exception,), log=_log)
            if not ok:
                drop("value", f"WRITE_FAILED: {detail}")
                return False
            return bool(texts)
        try:
            from SIL.LCModel import IStText  # lazy -- host-only
            from SIL.LCModel.Core.Text import TsStringUtils
        except ImportError:
            drop("value", "multiparagraph copy unavailable without a live host")
            return False
        if __package__:
            from . import owned as _owned
        else:  # pragma: no cover
            import owned as _owned  # type: ignore
        try:
            from .categories import _as_st_txt_para
        except ImportError:  # pragma: no cover
            from categories import _as_st_txt_para  # type: ignore
        tgt_iface = IStText(tgt_st)
        para_factory = _owned._get_owned_factory(
            self.target, "IStTxtParaFactory")
        default_ws = getattr(self.target.Cache, "DefaultAnalWs", None)
        coll = tgt_iface.ParagraphsOS
        while len(list(coll)) > 0:
            coll.RemoveAt(0)
        landed = False
        for para in list(getattr(src_st, "ParagraphsOS", None) or []):
            txt_para = _as_st_txt_para(para)
            tss = getattr(txt_para, "Contents", None)
            text = c._tss_read_text(tss) if tss is not None else ""
            if not str(text or "").strip():
                continue
            new_para = para_factory.Create()
            # R6: `landed` only on verified read-back. A raising or
            # silently-no-op Add drops this paragraph (WRITE_FAILED) and
            # the remaining paragraphs still copy; the caller's content
            # verify then reports the value incomplete, so a partial
            # copy is never claimed landed whole. (Previously a raising
            # Add aborted the field via fill()'s sink and a silent one
            # set landed=True on an unowned paragraph.)
            ok, detail = verified_add(
                tgt_iface.ParagraphsOS, new_para, label="ParagraphsOS",
                catch=Exception, log=_log)
            if not ok:
                drop("value", f"WRITE_FAILED: {detail}")
                continue
            if tss is not None and c._is_dotnet(tss):
                contents_value = self._localize(tss, default_ws)
            else:
                contents_value = TsStringUtils.MakeString(text, default_ws)
            # R6 verified write (#880): `landed` only when Contents
            # reads back as the source text -- expected text is
            # str(text or ""), not merely whatever _localize returned,
            # so a silent setter no-op (or a wrong localized string)
            # drops this paragraph instead of counting it copied.
            want = str(text or "")

            def _contents_text(new_para=new_para) -> str:
                tss_out = getattr(new_para, "Contents", None)
                if tss_out is None:
                    return ""
                got = c._tss_read_text(tss_out)
                if got is tss_out:  # no .Text -- duck fake's .text
                    low = getattr(tss_out, "text", None)
                    return str(low) if low is not None else ""
                return "" if got is None else str(got)

            ok, detail = verified_write(
                lambda new_para=new_para, v=contents_value:
                setattr(new_para, "Contents", v),
                lambda want=want: _contents_text() == want,
                label="IStTxtPara.Contents", catch=(Exception,), log=_log)
            if not ok:
                if "returned normally" in detail:
                    detail = (
                        "Contents write returned normally but paragraph "
                        "text is absent or differs on read-back "
                        f"(got {_contents_text()!r}, wanted {want!r})")
                drop("value", f"WRITE_FAILED: {detail}")
                continue
            landed = True
        return landed

    def _unsupported_has_value(self, kind, hvo, flid) -> bool:
        if kind == _OWNING_ATOMIC:
            return bool(self._src.get_ObjectProp(hvo, flid))
        if kind in _OWNING_VECTOR:
            return self._src.get_VecSize(hvo, flid) > 0
        # FLEx's own dialog cannot create any other type, and there is no
        # generic "is it set" test for them: report rather than guess empty.
        return True

    def _localize(self, tss, fallback_ws):
        """`tss` with its run properties kept and its writing-system handles
        translated to the target's."""
        c = _cats()
        if not c._is_dotnet(tss):
            return tss
        return c._tss_remap_ws_runs(
            tss, fallback_ws, self._src_ids_with(tss), self._tgt_handles,
            self.ws_map)

    def _src_ids_with(self, tss) -> dict:
        """The active source ids plus any inactive one `tss` uses."""
        ids = dict(self._src_ids)
        for handle in self._run_handles(tss):
            ids.setdefault(handle, _ws_id(self.source, handle, self._src_ids))
        return ids

    @staticmethod
    def _run_handles(tss) -> list:
        """Distinct writing-system handles of the runs of a live string."""
        if not _cats()._is_dotnet(tss):
            return []
        from SIL.LCModel.Core.KernelInterfaces import FwTextPropType
        handles = []
        for i in range(int(tss.RunCount)):
            res = tss.get_Properties(i).GetIntPropValues(
                int(FwTextPropType.ktptWs), 0)
            handle = int(res[0] if isinstance(res, tuple) else res)
            if handle > 0 and handle not in handles:
                handles.append(handle)
        return handles


# ---------------------------------------------------------------------------
# Run wiring
# ---------------------------------------------------------------------------

def build(source, target, selection, ws_map, *, write,
          pending_ws=()) -> Optional[ValueFiller]:
    """The run's filler over its SELECTED custom fields (the same enumeration
    the definitions are planned from); None when the category is off.
    `pending_ws`: target writing systems Move will create (Preview only)."""
    if selection is None or not selection.is_on(GrammarCategory.CUSTOM_FIELDS):
        return None
    records = _cats().custom_fields_enumerate_source(
        SimpleNamespace(source_handle=source), selection)
    return ValueFiller(source, target, records, ws_map, write, pending_ws)


def attach(context, filler) -> None:
    """Hang the run's filler (or None) on its context, where `fill` finds it."""
    object.__setattr__(context, "_custom_values", filler)


def fill(context, owner_class, src_obj, new_obj, dropped, owner_guid="",
         owner_label=None) -> None:
    """Fill `new_obj`'s custom fields (Move), or count and report what would be
    filled (Preview, `new_obj=None`). No-op when no filler is attached."""
    filler = getattr(context, "_custom_values", None)
    if filler is not None:
        filler.fill(owner_class, src_obj, new_obj, dropped, owner_guid,
                    owner_label, ctx=context)


# ---------------------------------------------------------------------------
# Display reader (merge preview pane)
# ---------------------------------------------------------------------------

def read_for_display(project, obj, flid) -> Any:
    """Text of custom field `flid` on `obj`: a str, or `{ws_id: text}` with
    EVERY alternative of a multistring. Returns NotImplemented for the other
    types and for a handle without a data-access layer, so the caller keeps its
    own reader for those."""
    c = _cats()
    if not getattr(getattr(project, "Cache", None), "DomainDataByFlid", None):
        return NotImplemented
    kind = _field_type(project, flid)
    if kind == _STRING:
        tss = _sda(project).get_StringProp(obj.Hvo, flid)
        return c._tss_read_text(tss) if tss is not None else None
    if kind in _MULTI:
        known = c._ws_id_by_handle(project)
        return {_ws_id(project, h, known): c._tss_read_text(t)
                for h, t in _alternatives(_sda(project), obj.Hvo, flid).items()}
    return NotImplemented
