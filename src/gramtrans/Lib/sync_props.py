"""Issue #305 Layer 1: read stored-but-inactive source alternatives.

flexicon >= 4.14.0 ``GetSyncableProperties(item,
include_stored_inactive=True)`` enumerates the LDML store
(``WritingSystems.GetAllInStore()``) instead of only the active
vernacular/analysis lists, so text in a writing system the source project
stores but does not list active finally enters the props dict a transfer
applies. GramTrans previously never passed the flag, so a MAP/CREATE row
for such a tag created the target writing system and then transferred
nothing into it.

This module is the ONE seam for that read, plus the matching widened
writing-system enumeration for the direct-read paths that walk
``source.WritingSystems.GetAll()`` by hand (semantic-domain multistrings,
scalar supplemental fields, reference fingerprints, preview gathering).

Filtering (the danger this seam exists to contain): including inactive
alternatives unconditionally would hand ``ApplySyncableProperties`` values
the operator SKIPped or never mapped. flexicon drops those (mapped target
absent), but the UPDATE read-back verification in
``conflict.apply_update_semantic`` would then record one dropped field per
object per field -- a flood duplicating the per-writing-system loss record
``ws_mapping.ws_usage_losses`` already emits. So when the caller supplies
the run's ``ws_map``, top-level multistring alternatives in a source
writing system that is NOT active are kept only when the map routes them
to a real target tag (MAP/CREATE); SKIP (the sentinel target) and
unmapped inactive tags are filtered out here and reported once per
writing system by ``ws_usage_losses``. Active alternatives are never
filtered -- their handling (including unmapped-active reporting) is
unchanged. When ``ws_map`` is None (Preview/compare reads that have no
mapping in scope) nothing is filtered: Preview must see the inactive
alternative to plan the update a mapped Move will perform.

Target-side reads deliberately stay active-only and do NOT use this
helper: ``ApplySyncableProperties`` writes through the target's active
table, and ``api._ensure_writing_systems`` activates/creates every mapped
CREATE target before any write, so a carried alternative lands in an
active target writing system that an active-only read-back can see. A
stored-but-inactive target alternative that no mapping routes to is not
transfer content and must not force UPDATE dispositions.

Nested structures (e.g. example ``TranslationsOC`` rows) are filtered
the same way, recursively: a nested dict is recognised as a multistring
only when at least one key is a KNOWN writing-system tag (the source
store's ids, active or stored-inactive). That guard is what keeps
structural dicts -- ``{"FeatureGuid": ..., "ValueGuid": ...}`` specs,
whose keys are field names, not tags -- from being mistaken for
multistrings and emptied. A nested multistring whose every tag is
unknown to the store is left untouched rather than guessed away.
"""
from __future__ import annotations

import logging

if __package__:
    from .ws_mapping import _SKIPPED_WS_TARGET_ID, to_ws_map_dict
else:  # pragma: no cover - script-mode import shim
    from ws_mapping import _SKIPPED_WS_TARGET_ID, to_ws_map_dict  # type: ignore

_log = logging.getLogger(__name__)


def ws_defs(ws_ops, *, include_stored_inactive=False, errors=None):
    """``[ws_def, ...]`` for a WritingSystems ops object, or ``[]``.

    With ``include_stored_inactive`` the LDML store enumeration
    (``GetAllInStore``) is used when the ops object offers it; older
    flexicon / test fakes without it fall back to active-only ``GetAll``
    (the pre-#305 behaviour, never a crash). A store enumeration that
    raises is logged and also falls back, so a read path degrades to
    active-only instead of aborting the run.
    """
    if ws_ops is None:
        return []
    if include_stored_inactive:
        getter = getattr(ws_ops, "GetAllInStore", None)
        if callable(getter):
            try:
                return list(getter() or [])
            except Exception as exc:  # noqa: BLE001 -- degrade to active-only
                _log.warning(
                    "GetAllInStore failed; falling back to active writing "
                    "systems only (stored-but-inactive alternatives will "
                    "not be read)", exc_info=True)
                if errors is not None:
                    errors.append(
                        "GetAllInStore failed, inactive alternatives not "
                        "read: %s" % exc)
    try:
        return list(ws_ops.GetAll() or [])
    except Exception as exc:  # noqa: BLE001 -- caller treats [] as "no WS info"
        if errors is not None:
            errors.append("writing-system enumeration failed: %s" % exc)
        return []


def project_ws_defs(project, *, include_stored_inactive=False,
                    errors=None):
    """``ws_defs`` for a project handle (``project.WritingSystems``)."""
    return ws_defs(getattr(project, "WritingSystems", None),
                   include_stored_inactive=include_stored_inactive,
                   errors=errors)


def _active_ws_ids(ops):
    """Lower-cased active WS ids of the project `ops` is bound to, or None
    when unreadable (filtering then cannot tell inactive from active and
    must not guess -- the caller keeps every alternative)."""
    for attr in ("project", "_project", "_target_project"):
        proj = getattr(ops, attr, None)
        if proj is None:
            continue
        defs = project_ws_defs(proj)
        ids = {str(w.Id).lower() for w in defs if getattr(w, "Id", None)}
        if ids:
            return ids
    return None


def _stored_ws_ids(ops):
    """Lower-cased ids of every WS in the source store (active +
    stored-inactive), or None when unreadable. This is the known-tag
    set nested-multistring recognition keys off (see module docstring):
    without it, a nested multistring holding ONLY an unmapped inactive
    alternative could not be told apart from a structural dict."""
    for attr in ("project", "_project", "_target_project"):
        proj = getattr(ops, attr, None)
        if proj is None:
            continue
        defs = project_ws_defs(proj, include_stored_inactive=True)
        ids = {str(w.Id).lower() for w in defs if getattr(w, "Id", None)}
        if ids:
            return ids
    return None


def _normalize_ws_map(ws_map):
    """Accept a ``{source: target}`` dict, a WSMapping, or None."""
    if ws_map is None or isinstance(ws_map, dict):
        return ws_map
    if hasattr(ws_map, "entries"):
        return to_ws_map_dict(ws_map)
    return None


def filter_props_to_carried_ws(props, active_ids, ws_map, known_ids=None):
    """Drop multistring alternatives this run will not carry, recursively.

    Pure. ``active_ids`` is a set of lower-cased source-active tags (None
    = unknown, no filtering); ``ws_map`` is the run's
    ``{source_ws_id: target_ws_id}`` dict (None = no mapping in scope, no
    filtering). An alternative is kept when its tag is source-active, or
    when ``ws_map`` routes it to a real target tag (MAP/CREATE); SKIP and
    unmapped inactive alternatives are dropped at every nesting level, so
    Apply/UPDATE read-back cannot flood per-object drops for nested rows
    either (the per-WS loss record covers reporting).

    ``known_ids`` is the source store's tag set used to recognise nested
    multistrings (see module docstring); when omitted it defaults to
    active ∪ mapped tags, which still recognises any nested multistring
    carrying an active or explicitly routed alternative. Returns a new
    dict; structural values are rebuilt, never mutated in place.
    """
    if not isinstance(props, dict) or active_ids is None or ws_map is None:
        return props
    mapped = {str(k).lower(): v for k, v in ws_map.items()}
    known = ({str(t).lower() for t in known_ids} if known_ids is not None
             else set(active_ids) | set(mapped))

    def _carried(tag):
        if tag in active_ids:
            return True
        target = mapped.get(tag)
        return bool(target) and target != _SKIPPED_WS_TARGET_ID

    def _is_multistring(value, top_level):
        if not isinstance(value, dict) or not value:
            return False
        if not all(v is None or isinstance(v, str)
                   for v in value.values()):
            return False
        # Top-level props dicts keep the original recognition (a
        # {ws: text} field value); nested dicts must prove themselves
        # with a known tag so structural specs survive untouched.
        return top_level or any(
            str(k).lower() in known for k in value)

    def _filter(value, top_level=False):
        if _is_multistring(value, top_level):
            return {ws_id: text for ws_id, text in value.items()
                    if _carried(str(ws_id).lower())}
        if isinstance(value, dict):
            return {k: _filter(v) for k, v in value.items()}
        if isinstance(value, list):
            return [_filter(v) for v in value]
        if isinstance(value, tuple):
            return tuple(_filter(v) for v in value)
        return value

    return {key: _filter(value, top_level=True)
            for key, value in props.items()}


def inactive_not_carried(ws_id, active_ids, ws_map):
    """True when `ws_id` is stored-but-inactive in the source and this run
    does not carry it (unmapped, or SKIPped via the sentinel target).

    Direct-read copy paths use this to skip such an alternative WITHOUT a
    per-object dropped record: `ws_mapping.ws_usage_losses` already
    reports it once per writing system with its count, and a per-field
    record for every semantic domain would flood the report (issue #305).
    Unknown active set (None) or no mapping in scope (None) -> False:
    never guess an alternative away.
    """
    if active_ids is None or ws_map is None:
        return False
    tag = str(ws_id).lower()
    if tag in active_ids:
        return False
    normalized = _normalize_ws_map(ws_map)
    mapped = ({str(k).lower(): v for k, v in normalized.items()}
              if normalized is not None else {})
    target = mapped.get(tag)
    return not target or target == _SKIPPED_WS_TARGET_ID


def active_ws_ids(project):
    """Lower-cased active WS ids of a project handle, or None if unreadable."""
    ids = {str(w.Id).lower() for w in project_ws_defs(project)
           if getattr(w, "Id", None)}
    return ids or None


def read_syncable_props(ops, obj, ws_map=None):
    """Source-side ``GetSyncableProperties`` including stored-but-inactive
    alternatives (issue #305), filtered to what this run carries.

    ``ws_map``: the run's ``{source_ws_id: target_ws_id}`` dict (or a
    WSMapping) when the caller has it -- inactive alternatives the map
    does not route to a real target are dropped here (see module
    docstring). Pass None for Preview/compare reads with no mapping in
    scope; every alternative is then kept.

    Fakes / older flexicon whose getter rejects the
    ``include_stored_inactive`` keyword fall back to the plain call; a
    TypeError from inside the getter itself is NOT swallowed.
    """
    getter = ops.GetSyncableProperties
    try:
        props = getter(obj, include_stored_inactive=True)
    except TypeError as exc:
        if "include_stored_inactive" not in str(exc) and \
                "unexpected keyword" not in str(exc):
            raise
        props = getter(obj)
    ws_map = _normalize_ws_map(ws_map)
    if ws_map is None:
        return props
    return filter_props_to_carried_ws(
        props, _active_ws_ids(ops), ws_map, known_ids=_stored_ws_ids(ops))
