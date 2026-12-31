"""User-created ``StStyle`` transfer + name-keyed comparison (#311 phase 2).

Phase 1 reported each source style missing from the target. Phase 2 moves
them: user-created styles are copied to the target (matched by NAME -- style
identity across projects is the name, since stock styles carry per-project
GUIDs and rich-text runs reference styles by name), stock styles already on
the target are linked, never duplicated, and a same-name definition that
diverges follows the normal conflict-mode rules.

STOCK vs USER-CREATED (the method, recorded per #311): ``IStStyle.IsBuiltIn``
-- the same predicate flexicon's ``StStyleOperations.GetAll(
user_created_only=True)`` filters on. When ``IsBuiltIn`` is unreadable or
absent (an older flexicon surface, a duck-typed handle), the phase-1 baseline
method decides: a name already on the target is stock/link, a source-only
name is user-created and is created. Either way a style whose name the target
already holds is never duplicated.

CONFLICT MODE. Styles have no ``GrammarCategory``, so no per-category mode
governs them. The default is LINK -- the Layer-1 default for the other
project-level furniture categories (CUSTOM_FIELDS, WRITING_SYSTEMS_CHECK)
and ``Selection.conflict_mode_for``'s ultimate fallback: link the existing
style, write nothing, and REPORT a divergent definition (never silent).
``transfer_user_styles(conflict_mode=...)`` implements the other modes'
semantics for a caller that has one: UPDATE applies the source definition
without blanking target fields from empty source values, OVERWRITE applies
it wholesale, and ADD_NEW -- which cannot duplicate a style name without
breaking name-based rich-text resolution -- links and reports, like LINK.

CREATE PATH. ``target.StStyles.CopyFromStyle`` (flexicon
``StStyleOperations``, #1045) clones the style including ``Rules`` with the
source GUID preserved. ``clone_properties`` SHARES reference objects, so a
copied ``BasedOnRA``/``NextRA`` would point into the SOURCE project's cache;
both refs are therefore rewired by name to target styles in a second pass
(after every create, so a based-on chain of user styles resolves), each
rewire a verified write, each unresolvable ref a reported drop. Every create
is likewise verified by read-back (the name present in the target sheet)
before it is counted as transferred.

PREVIEW/MOVE ALIGNMENT (Principle III). ``plan_user_styles`` (Preview) and
``transfer_user_styles`` (Move) run the same classification: a creatable
missing style is not a drop in either, a LINK/ADD_NEW divergence is a drop
in both, and only Move writes. Both stash the names that will exist on the
target afterwards (planned creates in Preview, confirmed creates in Move) on
the context, so the rich-text named-style check does not report a style this
very run is transferring as dangling -- and still reports a run naming a
style neither project holds.
"""
from __future__ import annotations

import logging
from typing import Any, Optional, Set

if __package__:
    from .models import (
        ConflictMode,
        DroppedItemRecord,
        GrammarCategory,
        Skip,
        SkipReason,
        dropped_dedup_key,
    )
    from .config_views import _target_style_names
    from . import references as _references
    from .sync_props import read_syncable_props as _read_syncable_props
    from . import verified_write as _verified_write
else:
    from models import (  # type: ignore
        ConflictMode,
        DroppedItemRecord,
        GrammarCategory,
        Skip,
        SkipReason,
        dropped_dedup_key,
    )
    from config_views import _target_style_names  # type: ignore
    import references as _references  # type: ignore
    from sync_props import read_syncable_props as _read_syncable_props  # type: ignore
    import verified_write as _verified_write  # type: ignore

_log = logging.getLogger(__name__)

_BASELINE_KEY = "_styles_target_baseline_names"
_TRANSFER_NAMES_KEY = "_styles_transfer_names"

#: Scalar definition fields, mirroring flexicon StStyleOperations'
#: _SCALAR_SYNC_KEYS minus Name (the key itself) and IsModified (bookkeeping:
#: a stock style the source user touched reads IsModified=True against the
#: target's False with an identical definition -- cycle-13 measured exactly
#: that -- so it is not a definition divergence).
_SCALAR_FIELDS = (
    "ShortName",
    "Type",
    "Context",
    "Structure",
    "Function",
    "UserLevel",
    "IsPublishedTextStyle",
    "IsFootnoteStyle",
)

#: Reference fields, compared and rewired by the REFERENT'S NAME, never GUID.
_REF_FIELDS = (("BasedOnRA", "BasedOn"), ("NextRA", "Next"))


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


def _styles_by_name(project) -> dict:
    out = {}
    for style in _iter_styles(project):
        name = _style_name(style)
        if name and name not in out:
            out[name] = style
    return out


def _is_built_in(style: Any) -> Optional[bool]:
    """True/False from ``IsBuiltIn``; None when the surface cannot say."""
    value = getattr(style, "IsBuiltIn", None)
    if value is None:
        return None
    try:
        return bool(value)
    except Exception:  # noqa: BLE001 -- unreadable is "cannot say"
        return None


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


def _transfer_names(context: Any) -> Set[str]:
    """Names this run will have put on the target (planned or confirmed)."""
    if context is None:
        return set()
    names = getattr(context, _TRANSFER_NAMES_KEY, None)
    if names is None:
        names = set()
        try:
            object.__setattr__(context, _TRANSFER_NAMES_KEY, names)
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


def _drop(source, dropped, context, *, name, style, reason) -> None:
    owner_guid, owner_label = _langproject_owner(source)
    _report_style_drop(dropped, DroppedItemRecord(
        owner_kind="LangProject",
        owner_guid=owner_guid,
        owner_label=owner_label,
        field_name="StylesOC",
        item_name=name,
        item_guid=(_references._guid_str(style) if style is not None else "")
        or owner_guid,
        reason=reason,
    ), context)


# ---------------------------------------------------------------------------
# The name-keyed comparator (census promotion, #311 expected item 2)
# ---------------------------------------------------------------------------

def _normalize_scalar(value: Any) -> Any:
    """Enum/int/bool/str to a comparable form. Both projects are read through
    the same LCM build in one run, so an enum's ordinal is comparable here
    (the 035 field plane refuses raw ordinals across HOST versions; that
    refusal stays -- this comparator is the in-process one)."""
    if value is None or isinstance(value, (bool, str)):
        return value
    try:
        return int(value)
    except (TypeError, ValueError):
        return str(value)


def _rules_fingerprint(rules: Any) -> Any:
    """A comparable fingerprint of an ``ITsTextProps`` ``Rules`` value.

    Read by PROBING property types (``GetIntPropValues`` returns -1 for an
    absent type; ``GetStrPropValue`` returns None), never by enumerating with
    ``GetStrProp(i)`` -- that call hard-crashes the process on an undecodable
    value (field_reader.lcm_str_prop measured it). The probe range is checked
    against ``IntPropCount``/``StrPropCount``: a property outside the range
    makes the fingerprint an explicit "unreadable" marker, so two styles
    whose rules could not be fully read compare DIVERGED (reported), never
    silently equal. Duck-typed values (dict/tuple/list/str) canonicalise
    directly for host-free tests.
    """
    if rules is None:
        return None
    if isinstance(rules, dict):
        return tuple(sorted((str(k), _normalize_scalar(v))
                              for k, v in rules.items()))
    if isinstance(rules, (tuple, list)):
        return tuple(_normalize_scalar(v) for v in rules)
    if isinstance(rules, (str, int, bool)):
        return rules
    get_int = getattr(rules, "GetIntPropValues", None)
    get_str = getattr(rules, "GetStrPropValue", None)
    if not callable(get_int) and not callable(get_str):
        return ("unreadable", type(rules).__name__)
    items = []
    try:
        if callable(get_int):
            for tpt in range(64):
                res = get_int(tpt, 0)
                val, var = res if isinstance(res, tuple) else (res, 0)
                if int(val) != -1:
                    items.append(("i%d" % tpt, int(val), int(var)))
        if callable(get_str):
            for tpt in range(64):
                val = get_str(tpt)
                if val:
                    items.append(("s%d" % tpt, str(val)))
        int_count = getattr(rules, "IntPropCount", None)
        str_count = getattr(rules, "StrPropCount", None)
        found_int = sum(1 for i in items if i[0].startswith("i"))
        found_str = sum(1 for i in items if i[0].startswith("s"))
        if int_count is not None and int(int_count) != found_int:
            return ("unreadable", "int props %d of %d read"
                    % (found_int, int(int_count)))
        if str_count is not None and int(str_count) != found_str:
            return ("unreadable", "str props %d of %d read"
                    % (found_str, int(str_count)))
    except Exception as exc:  # noqa: BLE001 -- unreadable compares diverged
        return ("unreadable", "%s: %s" % (type(exc).__name__, exc))
    return tuple(items)


def style_definition(style: Any) -> dict:
    """One style's comparable definition, keyed by field label.

    Type/context/structure/function/user-level, based-on and next BY NAME,
    and the Rules/props fingerprint -- the #311 comparator payload. A field
    the surface cannot produce reads as None on both sides rather than
    raising: an absent accessor is not a divergence.
    """
    definition = {}
    for field_name in _SCALAR_FIELDS:
        definition[field_name] = _normalize_scalar(
            getattr(style, field_name, None))
    definition["IsBuiltIn"] = _is_built_in(style)
    for attr, label in _REF_FIELDS:
        ref = getattr(style, attr, None)
        definition[label] = _style_name(ref) if ref is not None else None
    definition["Rules"] = _rules_fingerprint(getattr(style, "Rules", None))
    return definition


def compare_style_definitions(source_style: Any, target_style: Any) -> tuple:
    """Field labels whose definitions diverge between two same-name styles.

    ``IsBuiltIn`` only counts when BOTH sides can state it: a target surface
    that cannot say is not evidence the definitions differ.
    """
    src = style_definition(source_style)
    tgt = style_definition(target_style)
    diverged = []
    for label in src:
        if label == "IsBuiltIn" and (src[label] is None or tgt[label] is None):
            continue
        if src[label] != tgt[label]:
            diverged.append(label)
    return tuple(diverged)


def compare_styles_by_name(source_styles, target_styles) -> dict:
    """The census comparator: source styles judged against the target sheet
    BY NAME. Returns ``{"missing": [name...], "diverged": {name: (field...)},
    "matched": [name...]}`` -- a source name absent from the target is
    flagged missing (never clean), a present name is matched only when its
    definition compares equal."""
    target_by_name = {}
    for style in target_styles:
        name = _style_name(style)
        if name and name not in target_by_name:
            target_by_name[name] = style
    missing, diverged, matched = [], {}, []
    for style in source_styles:
        name = _style_name(style)
        if not name:
            continue
        target_style = target_by_name.get(name)
        if target_style is None:
            missing.append(name)
            continue
        fields = compare_style_definitions(style, target_style)
        if fields:
            diverged[name] = fields
        else:
            matched.append(name)
    return {"missing": missing, "diverged": diverged, "matched": matched}


# ---------------------------------------------------------------------------
# Classification shared by Preview (plan) and Move (transfer)
# ---------------------------------------------------------------------------

def _classify(source, target) -> dict:
    """``{"create": [(name, style)], "link": [(name, src, tgt, fields)]}``.

    Create = user-created (or, when IsBuiltIn cannot say, source-only) and
    absent from the target. Everything whose name the target already holds
    links -- stock styles are never duplicated -- with its divergence fields
    attached for the conflict-mode decision. A built-in style absent from
    the target is NOT created (it is the target template's furniture to
    supply) and NOT silent either: it lands in ``"absent_builtin"`` for the
    caller to report.
    """
    target_by_name = _styles_by_name(target)
    create, link, absent_builtin = [], [], []
    for style in _iter_styles(source):
        name = _style_name(style)
        if not name:
            continue
        target_style = target_by_name.get(name)
        if target_style is not None:
            link.append((name, style, target_style,
                         compare_style_definitions(style, target_style)))
        elif _is_built_in(style):
            absent_builtin.append((name, style))
        else:
            create.append((name, style))
    return {"create": create, "link": link, "absent_builtin": absent_builtin}


def _mode(conflict_mode) -> ConflictMode:
    if conflict_mode is None:
        return ConflictMode.LINK
    return ConflictMode(conflict_mode)


def _report_divergences(source, dropped, context, classified, mode) -> dict:
    """LINK/ADD_NEW divergences are drops in BOTH Preview and Move (the
    target definition stays); UPDATE/OVERWRITE divergences are written by
    Move, so Preview does not drop them. Absent built-ins are always
    reported: nothing in the run will supply them."""
    diverged = {}
    for name, style, _tgt, fields in classified["link"]:
        if not fields:
            continue
        diverged[name] = fields
        if mode in (ConflictMode.LINK, ConflictMode.ADD_NEW):
            _drop(source, dropped, context, name=name, style=style, reason=(
                "style definition diverges from target (%s); target kept "
                "under %s conflict mode (#311)"
                % (", ".join(fields), mode.value)))
    for name, style in classified["absent_builtin"]:
        _drop(source, dropped, context, name=name, style=style, reason=(
            "built-in style absent on target; stock styles are linked, "
            "not created (#311)"))
    return diverged


def plan_user_styles(source, target, dropped: list, *, context: Any = None,
                     conflict_mode=None) -> dict:
    """Preview twin of :func:`transfer_user_styles`: same classification and
    divergence reporting, no writes. Creatable user styles are announced to
    the context (so named-style run checks do not call them dangling), not
    dropped -- Move will create them."""
    mode = _mode(conflict_mode)
    classified = _classify(source, target)
    _baseline_names(target, context)
    _transfer_names(context).update(name for name, _ in classified["create"])
    diverged = _report_divergences(source, dropped, context, classified, mode)
    return {
        "create": [name for name, _ in classified["create"]],
        "link": [name for name, *_ in classified["link"]],
        "diverged": diverged,
    }


# ---------------------------------------------------------------------------
# Move
# ---------------------------------------------------------------------------

def _create_style(source, target, dropped, context, name, style):
    """Copy one user style onto the target; the created style or None.

    Verified by read-back: success is the name present in the target sheet
    afterwards, not ``CopyFromStyle`` returning normally.
    """
    ops = getattr(target, "StStyles", None)
    copy_from = getattr(ops, "CopyFromStyle", None)
    if not callable(copy_from):
        _drop(source, dropped, context, name=name, style=style, reason=(
            "user-created style not transferred: flexicon StStyleOperations "
            "(target.StStyles.CopyFromStyle) unavailable (#311)"))
        return None
    created = []

    def _write():
        guid = _references._guid_str(style) or None
        created.append(copy_from(style, guid=guid))

    ok, detail = _verified_write.verified_write(
        _write,
        lambda: name in _styles_by_name(target),
        label="StStyle %r create" % name,
        catch=(Exception,), log=_log)
    if not ok:
        _drop(source, dropped, context, name=name, style=style, reason=(
            "user-created style not transferred: WRITE_FAILED: %s (#311)"
            % detail))
        return None
    if detail:
        _log.warning("style %r create: %s", name, detail)
    return created[0] if created else _styles_by_name(target).get(name)


def _rewire_refs(source, target, dropped, context, pending) -> None:
    """Second pass: BasedOnRA/NextRA of created/updated styles, by name.

    ``pending`` is ``[(name, source_style, target_style)]``. A ref whose
    name no target style holds is reported and left unset -- never left
    pointing at the source project's object, which is what clone_properties'
    shared references would otherwise leave behind.
    """
    target_by_name = _styles_by_name(target)
    for name, src_style, tgt_style in pending:
        for attr, label in _REF_FIELDS:
            src_ref = getattr(src_style, attr, None)
            ref_name = _style_name(src_ref) if src_ref is not None else None
            if ref_name is None:
                continue
            tgt_ref = target_by_name.get(ref_name)
            if tgt_ref is None:
                # Clear whatever clone_properties shared in from the source
                # project: a dangling cross-project ref is worse than none.
                _verified_write.verified_setattr(
                    tgt_style, attr, None,
                    label="StStyle %r %s" % (name, attr),
                    catch=(Exception,), log=_log)
                _drop(source, dropped, context, name=name, style=src_style,
                      reason=(
                          "style %s %r absent on target; reference not "
                          "wired (#311)" % (label, ref_name)))
                continue
            if getattr(tgt_style, attr, None) is tgt_ref:
                continue
            ok, detail = _verified_write.verified_setattr(
                tgt_style, attr, tgt_ref,
                label="StStyle %r %s" % (name, attr),
                catch=(Exception,), log=_log)
            if not ok:
                _drop(source, dropped, context, name=name, style=src_style,
                      reason=(
                          "style %s not wired to %r: WRITE_FAILED: %s (#311)"
                          % (label, ref_name, detail)))


def _apply_definition(source, target, dropped, context, name, src_style,
                      tgt_style, fields, mode) -> bool:
    """UPDATE/OVERWRITE: write the source definition onto the same-name
    target style. Scalars go through flexicon ApplySyncableProperties when
    available (its BasedOn/Next GUID resolution is bypassed -- refs are
    rewired by name in the second pass -- by stripping the GUID keys);
    Rules, which the sync surface does not carry, are set directly. Every
    write is verified by re-comparing the definition afterwards: fields
    still diverged are reported, never counted as applied."""
    ops = getattr(target, "StStyles", None)
    src_ops = getattr(source, "StStyles", None)
    applied = False
    props = None
    if src_ops is not None and callable(getattr(src_ops, "GetSyncableProperties", None)):
        try:
            props = dict(_read_syncable_props(
                src_ops, src_style, getattr(context, "_ws_map", None)))
        except Exception as exc:  # noqa: BLE001 -- routed to the drop sink
            _drop(source, dropped, context, name=name, style=src_style,
                  reason=("style definition not applied: "
                          "GetSyncableProperties failed: %s: %s (#311)"
                          % (type(exc).__name__, exc)))
    if props is not None and ops is not None and callable(
            getattr(ops, "ApplySyncableProperties", None)):
        for key in ("Guid", "BasedOnGuid", "NextGuid", "IsBuiltIn", "Name"):
            props.pop(key, None)
        if mode is ConflictMode.UPDATE:
            # Never blank a target field from an empty source value.
            props = {k: v for k, v in props.items()
                     if v is not None and v != ""}
        try:
            ops.ApplySyncableProperties(tgt_style, props)
            applied = True
        except Exception as exc:  # noqa: BLE001 -- routed to the drop sink
            _drop(source, dropped, context, name=name, style=src_style,
                  reason=("style definition not applied: "
                          "ApplySyncableProperties failed: %s: %s (#311)"
                          % (type(exc).__name__, exc)))
    else:
        for field_name in _SCALAR_FIELDS:
            if field_name not in fields:
                continue
            value = getattr(src_style, field_name, None)
            if mode is ConflictMode.UPDATE and (value is None or value == ""):
                continue
            ok, _detail = _verified_write.verified_setattr(
                tgt_style, field_name, value,
                label="StStyle %r %s" % (name, field_name),
                catch=(Exception,), log=_log)
            applied = applied or ok
    if "Rules" in fields:
        ok, detail = _verified_write.verified_setattr(
            tgt_style, "Rules", getattr(src_style, "Rules", None),
            label="StStyle %r Rules" % name, catch=(Exception,), log=_log)
        if not ok:
            _drop(source, dropped, context, name=name, style=src_style,
                  reason=("style Rules not applied: WRITE_FAILED: %s (#311)"
                          % detail))
        applied = applied or ok
    return applied


def transfer_user_styles(source, target, dropped: list, *, context: Any = None,
                         conflict_mode=None) -> dict:
    """Move: create user-created styles, link stock/same-name styles, apply
    or report divergences per conflict mode. Returns
    ``{"created": [...], "linked": [...], "updated": [...],
    "diverged": {name: fields}, "failed": [...]}``."""
    mode = _mode(conflict_mode)
    classified = _classify(source, target)
    _baseline_names(target, context)
    diverged = _report_divergences(source, dropped, context, classified, mode)

    created, failed, pending = [], [], []
    for name, style in classified["create"]:
        new_style = _create_style(source, target, dropped, context, name, style)
        if new_style is None:
            failed.append(name)
            continue
        created.append(name)
        _transfer_names(context).add(name)
        pending.append((name, style, new_style))

    updated = []
    if mode in (ConflictMode.UPDATE, ConflictMode.OVERWRITE):
        for name, src_style, tgt_style, fields in classified["link"]:
            if not fields:
                continue
            if _apply_definition(source, target, dropped, context, name,
                                 src_style, tgt_style, fields, mode):
                updated.append(name)
            pending.append((name, src_style, tgt_style))

    _rewire_refs(source, target, dropped, context, pending)

    # Post-write verification for UPDATE/OVERWRITE: a field still diverged
    # after the apply (and the ref rewire) is reported, not assumed landed.
    # IsBuiltIn is not writable, so it is excluded from the residue check.
    if mode in (ConflictMode.UPDATE, ConflictMode.OVERWRITE):
        target_by_name = _styles_by_name(target)
        for name, src_style, _tgt, _fields in classified["link"]:
            tgt_style = target_by_name.get(name)
            if tgt_style is None:
                continue
            residue = tuple(
                f for f in compare_style_definitions(src_style, tgt_style)
                if f != "IsBuiltIn"
                and not (mode is ConflictMode.UPDATE
                         and style_definition(src_style)[f] in (None, "")))
            if residue:
                _drop(source, dropped, context, name=name, style=src_style,
                      reason=(
                          "style definition still diverges from target (%s) "
                          "after %s apply (#311)"
                          % (", ".join(residue), mode.value)))

    return {
        "created": created,
        "linked": [name for name, *_ in classified["link"]],
        "updated": updated,
        "diverged": diverged,
        "failed": failed,
    }


def collect_named_styles_from_tss(src_tss, errors: list | None = None) -> Set[str]:
    """Style names referenced by ``ktptNamedStyle`` runs on a source ITsString.

    A run that cannot be read is not a run with no style: every failure is
    appended to ``errors`` (when given) so the caller -- the one holding
    ``dropped``/``context`` -- can report that the named styles on this
    field could not be checked, instead of the style silently never being
    reported missing. Collection itself stays best-effort: readable runs
    still contribute their names.
    """
    names: Set[str] = set()
    if src_tss is None:
        return names
    named_style = 0
    prop_error: Exception | None = None
    try:
        from SIL.LCModel.Core.KernelInterfaces import FwTextPropType
        named_style = int(FwTextPropType.ktptNamedStyle)
    except Exception as exc:  # noqa: BLE001 -- host-free tests use fakes
        # Fall back to property 0 (the host-free fake contract). Whether
        # that fallback actually read anything is judged below, once the
        # runs have been walked: names found means it worked, no names on
        # a non-empty string means the check cannot be trusted.
        prop_error = exc
    try:
        run_count = int(src_tss.RunCount)
    except Exception as exc:  # noqa: BLE001
        if errors is not None:
            errors.append(
                f"run count unreadable ({type(exc).__name__}: {exc})")
        return names
    for i in range(run_count):
        try:
            props = src_tss.get_Properties(i)
            style = props.GetStrPropValue(named_style)
        except Exception as exc:  # noqa: BLE001
            if errors is not None:
                errors.append(
                    f"run {i} unreadable ({type(exc).__name__}: {exc})")
            continue
        if style:
            names.add(str(style))
    if prop_error is not None and run_count and not names and errors is not None:
        errors.append(
            "ktptNamedStyle unavailable "
            f"({type(prop_error).__name__}: {prop_error}); "
            "named styles could not be checked")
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
    """Drop when a rich-text run names a style absent from the target sheet.

    "Absent" is judged against the target baseline PLUS the styles this run
    itself transfers (planned in Preview, confirmed in Move -- see
    ``_transfer_names``): a run naming a user style the run is creating is
    not dangling, and a run naming a style neither project holds still is.
    Runs that could not be read at all get one aggregated drop of their
    own: an unreadable run may name a style the target lacks, and "could
    not check" must not read as "nothing missing"."""
    target_names = _baseline_names(target, context) | _transfer_names(context)
    errors: list = []
    for name in collect_named_styles_from_tss(src_tss, errors):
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
    if errors:
        _report_style_drop(dropped, DroppedItemRecord(
            owner_kind=owner_kind,
            owner_guid=owner_guid,
            owner_label=owner_label,
            field_name=field_name,
            # GUID-less item (#76): the unreadable style has no identity,
            # so item_name carries it and cannot dedup-collide with a
            # named style's record (item_guid=owner_guid) on this field.
            item_name="(named style unreadable)",
            item_guid="",
            reason=(
                "rich-text named styles could not be checked: "
                + "; ".join(errors) + " (#311)"
            ),
        ), context)
