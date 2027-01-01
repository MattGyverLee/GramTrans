"""Text/interlinear ``CmBaseAnnotation`` transfer + classification (#312).

Annotations are discussion notes: owned by ``LangProject.AnnotationsOC``
(general notes; flexicon ``NoteOperations`` verified live that
``AnnotationsOC`` lives only on the LangProject) or by Scripture containers
(``ScrBookAnnotations.ResponsesOS``), pointing at their subject through
``BeginObjectRA``, typed by ``AnnotationTypeRA`` (a ``CmAnnotationDefn``),
authored by ``SourceRA``, with a multistring ``Comment``. Those four fields
plus ``DateCreated``/``DateModified`` are the whole verified surface
(flexicon ``NoteOperations.GetSyncableProperties``/``Duplicate``); there is
no ``EndObjectRA``/offset field on the flexicon surface, so none is read or
invented here.

CLASSIFICATION (the #312 rule, owner/type/begin-object driven). An
annotation is IN SCOPE iff what it annotates travels with the Texts /
Wordforms data: ``BeginObjectRA``'s class is a text/interlinear class
(``Text``, ``StText``, ``StTxtPara``, ``Segment``, ``WfiWordform``,
``WfiAnalysis``, ``WfiGloss``, ``WfiMorphBundle``), or it is a reply
(``BeginObjectRA`` is another ``CmBaseAnnotation``) whose parent annotation
is in scope. Everything else is OUT and reported per annotation, never
silent: Scripture (owner ``ScrBookAnnotations``, a ``Scr*`` begin class, or
a Scripture-named annotation type), discourse chart (``DsConstChart`` /
``ConstChart*`` / ``DsChart*`` owner or begin class), a general note on any
other object (lexicon entries, possibilities, ...), and the unclassifiable
(no readable ``BeginObjectRA``). The corpus owner/type census that would
validate this rule against real projects cannot run in the implementation
VM (no corpus ``.fwdata`` here); ``classify_corpus_annotations`` is the
read-only evidence function that run uses, and the census itself is a
named remainder on #312.

TRANSFER. A post-pass after the texts walk (Preview twin plans, Move
writes), gated on the TEXTS category like the texts walk itself. In-scope
annotations are created in the target ``LangProject.AnnotationsOC`` with
the source GUID preserved (``ICmBaseAnnotationFactory.Create(Guid)``; if
that overload is unavailable the annotation is a reported WRITE_FAILED
drop -- a minted GUID would break census identity pairing, so there is no
silent fallback). ``BeginObjectRA`` is remapped by GUID (through the run's
``identity_remap``) to the transferred object; an annotated object absent
from the target is a drop, not a dangling note. ``AnnotationTypeRA``
resolves by GUID, then by exact type name among the target's
``CmAnnotationDefn``\\ s (stock definition GUIDs are template furniture and
may differ per project); ``SourceRA`` resolves by GUID. An unresolved type
or source is a field-level drop and the annotation still carries -- losing
the whole note over its author record would be the larger loss, and the
field loss is reported either way. ``Comment`` alternatives are written
per writing system through ``ws_map`` under the #305 gate (a mapped id
absent from a known target inventory is a reported slot drop; identity
when unmapped). Re-running is idempotent: an annotation GUID already in
the target links, never duplicates, and a divergent existing definition
is reported (LINK semantics, as for styles).

``CmIndirectAnnotation`` DECISION (#312): classify-and-report only, never
transferred. Three instances corpus-wide, no flexicon surface at all (no
operations class, no field list), so its begin-object semantics are
unverified; transferring it on the ``CmBaseAnnotation`` shape would be
inventing fields. Every instance is enumerated and reported as a drop
with that reason until a live probe verifies its shape.

CENSUS PROMOTION: landed kind-level (#312, maintainer directive
2027-01-01). ``CmBaseAnnotation`` is in ``in_scope_classes`` (81 -> 82)
AND on the floor's ``kind_scoped_classes`` list: the class is measured,
but only the in-scope KINDS above are loss-eligible. Every accounting
surface classifies each instance first -- the 035 object plane buckets a
ruled-out kind ``out_of_scope`` per object (never unaccounted loss), the
035 coverage report counts only in-scope kinds as the class's source
instances (a project whose annotations are all ruled out is measured by
classification, not never-attempted), and the 038 census counts only
in-scope kinds on both sides (``Lib/census.py`` kind enumeration), so a
Scripture/chart/general annotation can neither inflate a shortfall nor
mask one. An instance the classifier cannot place is OUT with its reason
reported, exactly as in transfer; an instance missing from a supplied
classification is a harness error, never silently excused. The live
check that ``Create(Guid)`` really preserves identity for this factory,
and the corpus owner/type census (``debug/survey_annotation_kinds.py``,
read-only ``.fwdata`` scan), remain named remainders on #312 -- neither
blocks the accounting, which is correct for every disposition mix.
"""
from __future__ import annotations

import logging
from typing import Any, Optional

if __package__:
    from .models import (
        DroppedItemRecord,
        GrammarCategory,
        Skip,
        SkipReason,
        dropped_dedup_key,
    )
    from . import references as _references
    from . import verified_write as _verified_write
else:
    from models import (  # type: ignore
        DroppedItemRecord,
        GrammarCategory,
        Skip,
        SkipReason,
        dropped_dedup_key,
    )
    import references as _references  # type: ignore
    import verified_write as _verified_write  # type: ignore

_log = logging.getLogger(__name__)

#: BeginObjectRA classes that travel with the Texts/Wordforms data (026).
TEXT_BEGIN_CLASSES = frozenset({
    "Text", "StText", "StTxtPara", "Segment",
    "WfiWordform", "WfiAnalysis", "WfiGloss", "WfiMorphBundle",
})

IN_SCOPE = "in_scope"
OUT_OF_SCOPE = "out_of_scope"
REPLY = "reply"

#: The kind-scoped census class (#312): measured as a class, loss-eligible
#: only for the in-scope kinds. The floor's ``kind_scoped_classes`` row
#: names this class; the accounting surfaces read that row, and this
#: constant is the one place the engine spells it.
KIND_SCOPED_CLASS = "CmBaseAnnotation"
KIND_MEASURE = "annotation_kind"


def classify_annotation(owner_class, begin_class, type_name=None,
                        *, parent_disposition=None) -> tuple:
    """``(disposition, reason)`` for one annotation. Pure; no host reads.

    ``disposition`` is ``IN_SCOPE``, ``OUT_OF_SCOPE``, or ``REPLY`` (the
    begin object is another annotation; the caller resolves the parent's
    disposition and passes it back as ``parent_disposition``, or treats a
    bare ``REPLY`` as not-yet-classified). Scripture and chart checks run
    before the text check: a Scripture-typed note on a text paragraph is
    still a Scripture note, ruled out of scope.
    """
    owner = str(owner_class or "")
    begin = str(begin_class or "")
    type_label = str(type_name or "")
    if owner == "ScrBookAnnotations" or begin.startswith("Scr"):
        return OUT_OF_SCOPE, (
            "Scripture annotation (owner %r, annotates %r); Scripture is "
            "out of scope (#312)" % (owner or "?", begin or "?"))
    if "scripture" in type_label.lower() or type_label.startswith("Scr"):
        return OUT_OF_SCOPE, (
            "Scripture annotation type %r; Scripture is out of scope "
            "(#312)" % type_label)
    if (owner.startswith(("DsConstChart", "ConstChart", "DsChart"))
            or begin.startswith(("DsConstChart", "ConstChart", "DsChart"))):
        return OUT_OF_SCOPE, (
            "discourse-chart annotation (owner %r, annotates %r); charts "
            "are out of scope (#312)" % (owner or "?", begin or "?"))
    if begin == "CmBaseAnnotation":
        if parent_disposition == IN_SCOPE:
            return IN_SCOPE, "reply to an in-scope text annotation (#312)"
        if parent_disposition == OUT_OF_SCOPE:
            return OUT_OF_SCOPE, (
                "reply to an out-of-scope annotation (#312)")
        return REPLY, "reply to another annotation; parent decides (#312)"
    if begin in TEXT_BEGIN_CLASSES:
        return IN_SCOPE, (
            "text/interlinear annotation on %s (#312)" % begin)
    if not begin:
        return OUT_OF_SCOPE, (
            "annotation has no readable BeginObjectRA; cannot classify "
            "as a text annotation (#312)")
    return OUT_OF_SCOPE, (
        "general annotation on %s; only text/interlinear annotations "
        "transfer (#312)" % begin)


def _row_get(row, name):
    if isinstance(row, dict):
        return row.get(name)
    return getattr(row, name, None)


def classify_annotation_rows(rows) -> list:
    """Every row classified: ``[{guid, owner_class, begin_class,
    begin_guid, type_name, disposition, reason}]``, replies resolved
    through ``begin_guid`` when the parent row is present (a reply whose
    parent is absent or cyclic is OUT, with that reason -- never guessed
    in). This is the ONE kind classification every accounting surface
    (035 object/coverage planes, 038 census, corpus evidence) consumes,
    so the surfaces cannot disagree about which kinds are loss-eligible.
    """
    rows = list(rows or ())
    by_guid = {}
    for row in rows:
        guid = str(_row_get(row, "guid") or "").lower()
        if guid:
            by_guid[guid] = row

    def _resolve(row, seen):
        owner = _row_get(row, "owner_class")
        begin = _row_get(row, "begin_class")
        type_name = _row_get(row, "type_name")
        disposition, reason = classify_annotation(owner, begin, type_name)
        if disposition != REPLY:
            return disposition, reason
        parent_guid = str(_row_get(row, "begin_guid") or "").lower()
        parent = by_guid.get(parent_guid)
        if parent is None or parent_guid in seen:
            return OUT_OF_SCOPE, (
                "reply whose parent annotation is not in the enumeration; "
                "cannot classify as a text annotation (#312)")
        parent_disp, _ = _resolve(parent, seen | {parent_guid})
        return classify_annotation(
            owner, begin, type_name, parent_disposition=parent_disp)

    out = []
    for row in rows:
        disposition, reason = _resolve(row, frozenset())
        out.append({
            "guid": str(_row_get(row, "guid") or "").lower(),
            "owner_class": str(_row_get(row, "owner_class") or ""),
            "begin_class": str(_row_get(row, "begin_class") or ""),
            "begin_guid": str(_row_get(row, "begin_guid") or "").lower(),
            "type_name": str(_row_get(row, "type_name") or ""),
            "disposition": disposition,
            "reason": reason,
        })
    return out


def kind_counts(classified) -> dict:
    """``{in_scope, out_of_scope, total}`` over classified rows."""
    rows = list(classified or ())
    in_scope = sum(1 for r in rows if r["disposition"] == IN_SCOPE)
    return {"in_scope": in_scope, "out_of_scope": len(rows) - in_scope,
            "total": len(rows)}


def classify_corpus_annotations(rows) -> dict:
    """Read-only classification evidence over annotation rows.

    ``rows`` is an iterable of mappings (or objects) with ``owner_class``,
    ``begin_class``, ``type_name`` (and optionally ``guid`` /
    ``begin_guid`` for reply resolution). Returns counts keyed by
    ``(owner_class, begin_class, type_name, disposition)`` plus a
    ``"_total"`` -- the table the corpus census on #312 records. Replies
    resolve through ``begin_guid`` when the parent row is present.
    """
    classified = classify_annotation_rows(rows)
    counts: dict = {}
    for row in classified:
        key = (row["owner_class"], row["begin_class"], row["type_name"],
               row["disposition"])
        counts[key] = counts.get(key, 0) + 1
    counts["_total"] = len(classified)
    return counts


#: Schema token for the corpus evidence document (JSON + markdown twin).
CORPUS_EVIDENCE_SCHEMA = "312-annotation-kind-census-1"


def corpus_evidence_report(per_project_rows, *, indirect_counts=None) -> dict:
    """The #312 corpus evidence document, JSON-able and deterministic.

    ``per_project_rows``: ``{project: [annotation rows]}`` (the
    ``classify_annotation_rows`` input shape). ``indirect_counts``:
    optional ``{project: n}`` of ``CmIndirectAnnotation`` instances --
    reported, never classified into a disposition (classify-and-report
    only stands; see module docstring). Per project and in total: kind
    counts plus the owner/begin/type/disposition table. A project with
    zero annotations is recorded with zeros, not omitted: an omitted
    project and a measured-empty one must not read the same.
    """
    indirect_counts = dict(indirect_counts or {})
    projects = {}
    totals = {"in_scope": 0, "out_of_scope": 0, "total": 0,
              "cm_indirect_annotation": 0, "projects_scanned": 0,
              "projects_with_annotations": 0}
    table_totals: dict = {}
    for project in sorted(per_project_rows or {}):
        classified = classify_annotation_rows(per_project_rows[project])
        counts = kind_counts(classified)
        table: dict = {}
        for row in classified:
            key = (row["owner_class"], row["begin_class"],
                   row["type_name"], row["disposition"])
            table[key] = table.get(key, 0) + 1
            table_totals[key] = table_totals.get(key, 0) + 1
        indirect = int(indirect_counts.get(project, 0) or 0)
        projects[project] = {
            **counts,
            "cm_indirect_annotation": indirect,
            "by_owner_begin_type": [
                {"owner_class": k[0], "begin_class": k[1],
                 "type_name": k[2], "disposition": k[3], "count": n}
                for k, n in sorted(table.items())],
        }
        totals["projects_scanned"] += 1
        if counts["total"]:
            totals["projects_with_annotations"] += 1
        for key in ("in_scope", "out_of_scope", "total"):
            totals[key] += counts[key]
        totals["cm_indirect_annotation"] += indirect
    return {
        "schema": CORPUS_EVIDENCE_SCHEMA,
        "class": KIND_SCOPED_CLASS,
        "rule": ("in scope iff BeginObjectRA class in "
                 + "/".join(sorted(TEXT_BEGIN_CLASSES))
                 + " or a reply to an in-scope annotation; Scripture, "
                   "discourse-chart, general and unclassifiable "
                   "annotations are out (#312)"),
        "totals": totals,
        "by_owner_begin_type": [
            {"owner_class": k[0], "begin_class": k[1], "type_name": k[2],
             "disposition": k[3], "count": n}
            for k, n in sorted(table_totals.items())],
        "projects": projects,
    }


def format_corpus_evidence_markdown(report) -> str:
    """The evidence document as markdown -- the tracked-evidence twin a
    reviewer reads without parsing JSON."""
    totals = report["totals"]
    lines = [
        "# CmBaseAnnotation kind census (#312)",
        "",
        "Schema: `%s`. Rule: %s." % (report["schema"], report["rule"]),
        "",
        "Projects scanned: %d (%d with annotations). Annotations: %d "
        "(in scope %d, out of scope %d). CmIndirectAnnotation "
        "(classify-and-report only): %d." % (
            totals["projects_scanned"],
            totals["projects_with_annotations"], totals["total"],
            totals["in_scope"], totals["out_of_scope"],
            totals["cm_indirect_annotation"]),
        "",
        "| Owner | Annotates | Type | Disposition | Count |",
        "|---|---|---|---|---|",
    ]
    for row in report["by_owner_begin_type"]:
        lines.append("| %s | %s | %s | %s | %d |" % (
            row["owner_class"] or "(unknown)",
            row["begin_class"] or "(none)",
            row["type_name"] or "(none)",
            row["disposition"], row["count"]))
    lines += ["", "| Project | Total | In scope | Out | Indirect |",
              "|---|---|---|---|---|"]
    for project in sorted(report["projects"]):
        row = report["projects"][project]
        lines.append("| %s | %d | %d | %d | %d |" % (
            project, row["total"], row["in_scope"], row["out_of_scope"],
            row["cm_indirect_annotation"]))
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Reading source annotations (offline-fakeable seams)
# ---------------------------------------------------------------------------

def _class_name(obj) -> Optional[str]:
    if obj is None:
        return None
    name = _references._anc_class_name(obj)
    if name:
        return name
    for attr in ("class_name", "ClassName"):
        value = getattr(obj, attr, None)
        if isinstance(value, str) and value:
            return value
    return None


def _owner_class(annotation) -> Optional[str]:
    explicit = getattr(annotation, "owner_class", None)
    if isinstance(explicit, str) and explicit:
        return explicit
    owner = getattr(annotation, "Owner", None)
    return _class_name(owner)


def _type_name(annotation) -> str:
    explicit = getattr(annotation, "type_name", None)
    if isinstance(explicit, str) and explicit:
        return explicit
    ref = getattr(annotation, "AnnotationTypeRA", None)
    if ref is None:
        return ""
    name = getattr(ref, "Name", None)
    if isinstance(name, str):
        return name
    snapshot = _references._multistring_dict(name)
    for text in snapshot.values():
        if text:
            return text
    return ""


def _enumerate_annotations(source, class_name: str, errors: list) -> list:
    """Every source instance of ``class_name``; failures land in ``errors``.

    Fake seam: ``source._annotations_by_class`` dict. Live seam: the census
    repository enumeration (``objects_in_class``), whose absent-repository
    / no-SIL-host cases are absent-by-design (a real LCM host always
    exposes the repository), mirroring ``virtual_ordering``. A present
    surface that fails to enumerate is an error the caller reports --
    never a silent empty list.
    """
    fake = getattr(source, "_annotations_by_class", None)
    if isinstance(fake, dict):
        return list(fake.get(class_name) or ())
    try:
        if __package__:
            from .census import CensusError, objects_in_class
        else:
            from census import CensusError, objects_in_class  # type: ignore
    except ImportError as exc:
        errors.append("%s: %s" % (type(exc).__name__, exc))
        return []
    try:
        return list(objects_in_class(source, class_name))
    except CensusError as exc:
        if "exposes no I%sRepository" % class_name in str(exc):
            _log.debug("annotations: no I%sRepository; enumeration "
                       "absent by design: %s", class_name, exc)
            return []
        errors.append("%s: %s" % (type(exc).__name__, exc))
        return []
    except ModuleNotFoundError as exc:
        if (exc.name or "").split(".")[0] == "SIL":
            _log.debug("annotations: no SIL host; enumeration absent "
                       "by design: %s", exc)
            return []
        errors.append("%s: %s" % (type(exc).__name__, exc))
        return []
    except Exception as exc:  # noqa: BLE001 -- reported by the caller
        errors.append("%s: %s" % (type(exc).__name__, exc))
        return []


def classified_rows_from_objects(annotations) -> list:
    """Classified kind rows for live (or duck-typed) annotation objects.

    The 038 census enumerates the class and calls this; transfer calls
    it through ``_annotation_rows``. One classification, every surface.
    """
    rows = []
    for annotation in annotations or ():
        begin = getattr(annotation, "BeginObjectRA", None)
        rows.append({
            "guid": _references._guid_str(annotation),
            "owner_class": _owner_class(annotation),
            "begin_class": _class_name(begin),
            "begin_guid": _references._guid_str(begin),
            "type_name": _type_name(annotation),
        })
    return classify_annotation_rows(rows)


def _annotation_rows(source, errors: list) -> list:
    """``[{annotation, guid, owner_class, begin, begin_class, type_name,
    disposition, reason}]`` for every source CmBaseAnnotation, replies
    resolved against their parents within the same enumeration."""
    annotations = _enumerate_annotations(source, "CmBaseAnnotation", errors)
    classified = classified_rows_from_objects(annotations)
    rows = []
    for annotation, kind in zip(annotations, classified):
        rows.append({
            "annotation": annotation,
            "guid": kind["guid"],
            "owner_class": kind["owner_class"] or None,
            "begin": getattr(annotation, "BeginObjectRA", None),
            "begin_class": kind["begin_class"] or None,
            "type_name": kind["type_name"],
            "disposition": kind["disposition"],
            "reason": kind["reason"],
        })
    return rows


# ---------------------------------------------------------------------------
# Drop reporting (styles/virtual_ordering sink shape)
# ---------------------------------------------------------------------------

def _append_once(dropped: list, record: DroppedItemRecord) -> None:
    key = dropped_dedup_key(record)
    for existing in dropped:
        if dropped_dedup_key(existing) == key:
            return
    dropped.append(record)


def _report_drop(dropped, record: DroppedItemRecord, context=None) -> None:
    wired = getattr(context, "_dropped", None) if context is not None else None
    if wired is not None:
        _append_once(wired, record)
        return
    exec_skips = getattr(context, "_exec_skips", None) \
        if context is not None else None
    if exec_skips is not None:
        exec_skips.append(Skip(
            category=GrammarCategory.TEXTS,
            source_guid=(record.owner_guid or record.item_guid or "?").lower(),
            reason=SkipReason.DEPENDENCY_UNRESOLVED,
            detail="%s.%s: %s — %s" % (
                record.owner_kind, record.field_name,
                record.item_name or "?", record.reason),
        ))
        return
    if dropped is not None:
        _append_once(dropped, record)


def _drop(dropped, context, row, *, field_name, reason, item_name=None,
          item_guid=None) -> None:
    begin = row.get("begin") if row else None
    _report_drop(dropped, DroppedItemRecord(
        owner_kind=row.get("begin_class") or "CmBaseAnnotation",
        owner_guid=_references._guid_str(begin) or row.get("guid") or "",
        owner_label=_references._item_label(begin) if begin is not None else "",
        field_name=field_name,
        item_name=item_name if item_name is not None
        else (row.get("type_name") or "annotation"),
        item_guid=item_guid if item_guid is not None
        else (row.get("guid") or ""),
        reason=reason,
    ), context)


def _report_enumeration_errors(dropped, context, errors, class_name) -> None:
    for error in errors:
        _report_drop(dropped, DroppedItemRecord(
            owner_kind=class_name,
            owner_guid="",
            owner_label="source project",
            field_name=class_name,
            item_name="(%s unreadable)" % class_name,
            item_guid="",
            reason="%s could not be enumerated: %s (#312)"
                   % (class_name, error),
        ), context)


def _report_indirect(source, dropped, context) -> int:
    """CmIndirectAnnotation: classify-and-report only (module docstring)."""
    errors: list = []
    indirect = _enumerate_annotations(
        source, "CmIndirectAnnotation", errors)
    _report_enumeration_errors(
        dropped, context, errors, "CmIndirectAnnotation")
    for annotation in indirect:
        begin = getattr(annotation, "BeginObjectRA", None)
        row = {
            "guid": _references._guid_str(annotation),
            "begin": begin,
            "begin_class": _class_name(begin),
            "type_name": _type_name(annotation),
        }
        _drop(dropped, context, row, field_name="CmIndirectAnnotation",
              reason=(
                  "CmIndirectAnnotation not transferred: classify-and-"
                  "report only until a live probe verifies its shape "
                  "(no flexicon surface; #312 decision)"))
    return len(indirect)


# ---------------------------------------------------------------------------
# Target resolution
# ---------------------------------------------------------------------------

_TARGET_READ_FAILED = object()


def _target_object(target, guid: str, dropped=None):
    """Target object by GUID, None when absent, ``_TARGET_READ_FAILED``
    when the lookup itself failed (never mislabeled absent). A read
    failure is appended to ``dropped`` when given (the caller's report
    sink); callers without one treat the sentinel as unresolved and
    report that drop themselves."""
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
        _log.warning("annotations: target GUID lookup failed for %s: %s",
                     guid, exc)
        if dropped is not None:
            dropped.append(
                "target GUID lookup failed for %s: %s" % (guid, exc))
        return _TARGET_READ_FAILED


def _identity_remap(context, explicit) -> dict:
    remap = explicit
    if remap is None and context is not None:
        plan = getattr(context, "_run_plan", None)
        remap = getattr(plan, "identity_remap", None)
    if remap is None and context is not None:
        remap = getattr(context, "_identity_remap", None)
    return {str(k).lower(): str(v).lower()
            for k, v in dict(remap or {}).items() if k and v}


def _resolve_target_ref(target, source_ref, remap, planned_guids):
    """``(target_obj_or_None, resolves)`` for a source reference.

    Resolves when the object exists in the target under its remapped GUID
    or is planned to be created this run (Preview: ``planned_guids``).
    A read failure does not resolve -- the caller reports it as
    unresolved rather than writing a dangling reference."""
    guid = _references._guid_str(source_ref)
    if not guid:
        return None, False
    target_guid = remap.get(guid, guid)
    found = _target_object(target, target_guid)
    if found is not None and found is not _TARGET_READ_FAILED:
        return found, True
    if guid in planned_guids or target_guid in planned_guids:
        return None, True
    return None, False


def _target_annotation_defn_by_name(target, type_name: str):
    """Target CmAnnotationDefn with this exact type name, or None."""
    if not type_name:
        return None
    errors: list = []
    for defn in _enumerate_annotations(target, "CmAnnotationDefn", errors):
        name = getattr(defn, "Name", None)
        names = [name] if isinstance(name, str) else list(
            _references._multistring_dict(name).values())
        if type_name in names:
            return defn
    return None


def _ws_map(context, explicit) -> dict:
    if explicit is not None:
        return dict(explicit)
    return dict(getattr(context, "_ws_map", None) or {})


def _target_ws_ids(target, errors=None) -> frozenset:
    ws_ops = getattr(target, "WritingSystems", None)
    if ws_ops is None:
        return frozenset()
    try:
        return frozenset(str(ws.Id) for ws in (ws_ops.GetAll() or [])
                         if getattr(ws, "Id", None))
    except Exception as exc:  # noqa: BLE001 -- gate fail-open, reported
        _log.warning("annotations: target WS inventory unreadable: %s", exc)
        if errors is not None:
            errors.append("target WS inventory unreadable: %s" % exc)
        return frozenset()


def _comment_alts(source, annotation, errors: list) -> dict:
    """``{source_ws_id: text}`` for the Comment multistring."""
    handle_to_id = _references._project_handle_to_id(source)
    snapshot = _references._multistring_dict(
        getattr(annotation, "Comment", None),
        handle_to_id=handle_to_id or None, errors=errors)
    return {str(k): v for k, v in snapshot.items() if v}


def _gated_comment_alts(alts, ws_map, tgt_ws_ids):
    """``({target_ws_id: text}, [unmapped_source_ws_id])`` -- #305 gate:
    mapped id absent from a known target inventory does not carry."""
    carried, unmapped = {}, []
    for src_id, text in alts.items():
        tgt_id = ws_map.get(src_id, src_id) if ws_map else src_id
        if tgt_ws_ids and tgt_id not in tgt_ws_ids:
            unmapped.append(src_id)
            continue
        carried[tgt_id] = text
    return carried, unmapped


# ---------------------------------------------------------------------------
# Comparator (in-process twin of the field-plane comparison)
# ---------------------------------------------------------------------------

def annotation_definition(source, annotation, ws_map=None) -> dict:
    """One annotation's comparable definition: annotated object, type and
    source by GUID, Comment by (mapped) writing system."""
    errors: list = []
    alts = _comment_alts(source, annotation, errors)
    if ws_map:
        alts = {ws_map.get(k, k): v for k, v in alts.items()}
    return {
        "BeginObjectRA": _references._guid_str(
            getattr(annotation, "BeginObjectRA", None)) or None,
        "AnnotationTypeRA": _references._guid_str(
            getattr(annotation, "AnnotationTypeRA", None)) or None,
        "SourceRA": _references._guid_str(
            getattr(annotation, "SourceRA", None)) or None,
        "Comment": alts,
    }


def compare_annotations_by_guid(source, target, source_annotations,
                                target_annotations, ws_map=None) -> dict:
    """Source annotations judged against the target BY GUID (identity
    pairing, as the 035 field plane does). Returns ``{"missing": [guid],
    "diverged": {guid: (field...)}, "matched": [guid]}`` -- a source GUID
    absent from the target is missing (never clean)."""
    target_by_guid = {}
    for annotation in target_annotations or ():
        guid = _references._guid_str(annotation)
        if guid and guid not in target_by_guid:
            target_by_guid[guid] = annotation
    missing, diverged, matched = [], {}, []
    for annotation in source_annotations or ():
        guid = _references._guid_str(annotation)
        if not guid:
            continue
        target_annotation = target_by_guid.get(guid)
        if target_annotation is None:
            missing.append(guid)
            continue
        src_def = annotation_definition(source, annotation, ws_map)
        tgt_def = annotation_definition(target, target_annotation)
        fields = tuple(f for f in src_def if src_def[f] != tgt_def[f])
        if fields:
            diverged[guid] = fields
        else:
            matched.append(guid)
    return {"missing": missing, "diverged": diverged, "matched": matched}


# ---------------------------------------------------------------------------
# Shared classification pass (Preview plan / Move transfer)
# ---------------------------------------------------------------------------

def _classify_pass(source, target, dropped, context, *, planned_guids,
                   identity_remap, ws_map):
    """Rows split for action; out-of-scope and unresolvable rows reported
    in BOTH Preview and Move (parity), in-scope resolvable rows returned
    for Move to write (Preview writes nothing)."""
    errors: list = []
    rows = _annotation_rows(source, errors)
    _report_enumeration_errors(dropped, context, errors, "CmBaseAnnotation")
    _report_indirect(source, dropped, context)
    remap = _identity_remap(context, identity_remap)
    planned = {str(g).lower() for g in (planned_guids or ()) if g}
    ws = _ws_map(context, ws_map)
    ws_errors: list = []
    tgt_ws_ids = _target_ws_ids(target, ws_errors)
    _report_enumeration_errors(dropped, context, ws_errors,
                               "CmBaseAnnotation")

    actionable, linked, reported = [], [], 0
    # Replies point at their parent annotation: a reply whose parent is
    # itself being created this run resolves through the parent's GUID
    # even though the parent is not in the target yet (Preview) -- and in
    # Move the parent is written first (rows are ordered parent-first
    # below), so the target lookup then succeeds.
    in_scope_guids = {r["guid"] for r in rows
                      if r["disposition"] == IN_SCOPE and r["guid"]}
    for row in rows:
        if row["disposition"] != IN_SCOPE:
            _drop(dropped, context, row, field_name="AnnotationsOC",
                  reason=row["reason"])
            reported += 1
            continue
        existing = _target_object(target, row["guid"]) if row["guid"] else None
        if existing is not None and existing is not _TARGET_READ_FAILED:
            linked.append((row, existing))
            continue
        begin_obj, resolves = _resolve_target_ref(
            target, row["begin"], remap, planned | in_scope_guids)
        if not resolves:
            _drop(dropped, context, row, field_name="BeginObjectRA",
                  reason=(
                      "text annotation not transferred: annotated object "
                      "%s (%s) is not in the target (#312)"
                      % (_references._guid_str(row["begin"]) or "?",
                         row["begin_class"] or "?")))
            reported += 1
            continue
        row["target_begin"] = begin_obj
        # Type/source resolution is judged here so Preview reports the
        # same field drops Move will; Move re-resolves at write time.
        for field_name in ("AnnotationTypeRA", "SourceRA"):
            ref = getattr(row["annotation"], field_name, None)
            if ref is None:
                row[field_name] = None
                continue
            obj, ok = _resolve_target_ref(target, ref, remap, planned)
            if not ok and field_name == "AnnotationTypeRA":
                obj = _target_annotation_defn_by_name(
                    target, row["type_name"])
                ok = obj is not None
            row[field_name] = obj if ok else None
            if not ok:
                _drop(dropped, context, row, field_name=field_name,
                      reason=(
                          "annotation %s %s not in target; annotation "
                          "carries without it (#312)"
                          % (field_name,
                             _references._guid_str(ref) or "?")),
                      item_guid=row["guid"])
                reported += 1
        # Comment WS gate, judged in both modes.
        read_errors: list = []
        alts = _comment_alts(source, row["annotation"], read_errors)
        for error in read_errors:
            _drop(dropped, context, row, field_name="Comment",
                  reason="annotation Comment could not be fully read: "
                         "%s (#312)" % error)
            reported += 1
        carried, unmapped = _gated_comment_alts(alts, ws, tgt_ws_ids)
        row["comment_alts"] = carried
        for src_id in unmapped:
            _drop(dropped, context, row, field_name="Comment",
                  reason=(
                      "annotation Comment in writing system %r not "
                      "mapped to a target writing system (#312)" % src_id),
                  item_name=alts.get(src_id, "")[:60],
                  item_guid="")
            reported += 1
        actionable.append(row)

    # Parent-first order so replies find their parent already written.
    ordered, placed, pending = [], set(), list(actionable)
    while pending:
        progressed = False
        for row in list(pending):
            begin_guid = _references._guid_str(row["begin"])
            if (row["begin_class"] != "CmBaseAnnotation"
                    or begin_guid in placed
                    or begin_guid not in in_scope_guids):
                ordered.append(row)
                placed.add(row["guid"])
                pending.remove(row)
                progressed = True
        if not progressed:  # reply cycle: keep source order, writes report
            ordered.extend(pending)
            break
    return {"actionable": ordered, "linked": linked, "reported": reported,
            "rows": rows}


def plan_text_annotations(source, target, dropped: list, *, context=None,
                          planned_guids=(), identity_remap=None,
                          ws_map=None) -> dict:
    """Preview twin of :func:`transfer_text_annotations`: same
    classification and drop reporting, no writes. ``planned_guids`` are
    source GUIDs this run will create (texts/segments/wordforms), so an
    annotation on a not-yet-created text is planned, not dropped."""
    result = _classify_pass(
        source, target, dropped, context, planned_guids=planned_guids,
        identity_remap=identity_remap, ws_map=ws_map)
    return {
        "create": [r["guid"] for r in result["actionable"]],
        "link": [r["guid"] for r, _ in result["linked"]],
        "reported": result["reported"],
    }


# ---------------------------------------------------------------------------
# Move
# ---------------------------------------------------------------------------

def _annotation_factory(target, errors=None):
    """``ICmBaseAnnotationFactory`` or None. Fake seam:
    ``target._annotation_factory``. Live: lazy SIL + ``GetFactory``.
    A factory read failure is appended to ``errors`` when given; the
    caller raises/reports the unavailable factory either way."""
    fake = getattr(target, "_annotation_factory", None)
    if fake is not None:
        return fake
    try:
        from SIL.LCModel import ICmBaseAnnotationFactory  # lazy, host-only
    except Exception:  # noqa: BLE001 -- host-free: no factory
        return None
    try:
        return ICmBaseAnnotationFactory(target.GetFactory(
            ICmBaseAnnotationFactory))
    except Exception as exc:  # noqa: BLE001 -- reported by caller
        _log.warning("annotations: factory unavailable: %s", exc)
        if errors is not None:
            errors.append("annotation factory unavailable: %s" % exc)
        return None


def _target_annotations_owner(target):
    """Target LangProject (owner of AnnotationsOC), or None."""
    for attr in ("lp", "LangProject", "lang_project"):
        owner = getattr(target, attr, None)
        if owner is not None and hasattr(owner, "AnnotationsOC"):
            return owner
    cache = getattr(target, "Cache", None)
    owner = getattr(cache, "LangProject", None)
    if owner is not None and hasattr(owner, "AnnotationsOC"):
        return owner
    return None


def _create_annotation(target, guid: str):
    """GUID-preserved create + own under target AnnotationsOC.

    Returns the new annotation, or raises. No minted-GUID fallback: if
    ``Create(Guid)`` is not the live overload, the caller reports
    WRITE_FAILED rather than landing an identity the census cannot pair.
    Ownership comes before any property write (flexicon: an unowned
    CmObject has no Services, so Comment writes throw)."""
    factory_errors: list = []
    factory = _annotation_factory(target, factory_errors)
    if factory is None:
        raise RuntimeError(
            "ICmBaseAnnotationFactory unavailable on target")
    owner = _target_annotations_owner(target)
    if owner is None:
        raise RuntimeError(
            "target LangProject.AnnotationsOC unavailable")
    guid_arg: Any = guid
    try:
        from System import Guid as _DotNetGuid  # lazy, host-only
        guid_arg = _DotNetGuid.Parse(guid)
    except Exception:  # noqa: BLE001 -- fake factory takes the string
        guid_arg = guid
    note = factory.Create(guid_arg)
    if note is None:
        raise RuntimeError("ICmBaseAnnotationFactory.Create returned None")
    if not isinstance(owner.AnnotationsOC, list):
        ok, detail = _verified_write.verified_add(
            owner.AnnotationsOC, note, item_guid=guid,
            label="LangProject.AnnotationsOC", catch=(Exception,),
            log=_log)
        if not ok:
            raise RuntimeError(
                "WRITE_FAILED: annotation not owned: %s" % detail)
    else:  # duck-typed collection (offline fakes)
        owner.AnnotationsOC.append(note)
        if note not in owner.AnnotationsOC:
            raise RuntimeError(
                "WRITE_FAILED: annotation not owned (fake collection)")
    return note


def _write_comment_alt(target, note, ws_id: str, text: str) -> tuple:
    """One Comment alternative, verified by read-back. ``(ok, detail)``."""
    ms = getattr(note, "Comment", None)
    if ms is None:
        return False, "target annotation exposes no Comment"
    # Branch on the object in hand, not on process imports (reversals.py
    # lesson): a duck-typed multistring takes plain text keyed by WS id;
    # a live .NET multistring takes (handle, ITsString).
    is_dotnet = type(ms).__module__.startswith("System") or \
        hasattr(ms, "GetStringFromIndex") and not hasattr(ms, "_data") \
        and not hasattr(ms, "calls")
    if not is_dotnet:
        try:
            setter = ms.set_string
        except AttributeError:
            setter = None
        if callable(setter):
            def _readback():
                snapshot = _references._multistring_dict(ms)
                return snapshot.get(ws_id) == text or \
                    text in snapshot.values()

            return _verified_write.verified_write(
                lambda: setter(ws_id, text), _readback,
                label="CmBaseAnnotation.Comment[%s]" % ws_id,
                catch=(Exception,), log=_log)
        if hasattr(ms, "set_String"):
            return _verified_write.verified_set_string(
                ms, ws_id, text, text=text,
                label="CmBaseAnnotation.Comment[%s]" % ws_id,
                catch=(Exception,), log=_log)
        return False, "Comment multistring has no setter"
    try:
        from SIL.LCModel.Core.Text import TsStringUtils  # lazy, host-only
        ws_handle = target.WSHandle(ws_id)
        if ws_handle is None:
            return False, "writing system %r absent in target" % ws_id
    except Exception as exc:  # noqa: BLE001 -- WRITE_FAILED detail
        return False, "%s: %s" % (type(exc).__name__, exc)

    return _verified_write.verified_set_string(
        ms, ws_handle, TsStringUtils.MakeString(text, ws_handle),
        text=text, label="CmBaseAnnotation.Comment[%s]" % ws_id,
        catch=(Exception,), log=_log)


def transfer_text_annotations(source, target, dropped: list, *,
                              context=None, planned_guids=(),
                              identity_remap=None, ws_map=None) -> dict:
    """Move: create in-scope text/interlinear annotations in the target,
    link existing GUIDs, report everything uncarried. Returns
    ``{"created": [guid], "linked": [guid], "failed": [guid],
    "reported": int}``."""
    result = _classify_pass(
        source, target, dropped, context, planned_guids=planned_guids,
        identity_remap=identity_remap, ws_map=ws_map)
    remap = _identity_remap(context, identity_remap)
    ws = _ws_map(context, ws_map)

    created, failed = [], []
    written_by_guid = {}
    for row, existing in result["linked"]:
        written_by_guid[row["guid"]] = existing
        # LINK semantics: a divergent existing definition is reported,
        # never silently overwritten and never silently accepted.
        comparison = compare_annotations_by_guid(
            source, target, [row["annotation"]], [existing], ws_map=ws)
        fields = comparison["diverged"].get(row["guid"])
        if fields:
            _drop(dropped, context, row, field_name="AnnotationsOC",
                  reason=(
                      "annotation already in target with divergent "
                      "definition (%s); target kept (#312)"
                      % ", ".join(fields)))

    for row in result["actionable"]:
        annotation = row["annotation"]
        try:
            note = _create_annotation(target, row["guid"])
        except Exception as exc:  # noqa: BLE001 -- reported, never crash
            _drop(dropped, context, row, field_name="AnnotationsOC",
                  reason="text annotation not transferred: WRITE_FAILED: "
                         "%s: %s (#312)" % (type(exc).__name__, exc))
            failed.append(row["guid"])
            continue
        written_by_guid[row["guid"]] = note
        # BeginObjectRA: the object resolved in classification, or (reply)
        # the parent annotation written earlier in this pass.
        begin_obj = row.get("target_begin")
        if begin_obj is None:
            parent_guid = _references._guid_str(row["begin"])
            begin_obj = written_by_guid.get(parent_guid) or \
                _target_object(target, remap.get(parent_guid, parent_guid))
            if begin_obj is _TARGET_READ_FAILED:
                begin_obj = None
        refs = [("BeginObjectRA", begin_obj),
                ("AnnotationTypeRA", row.get("AnnotationTypeRA")),
                ("SourceRA", row.get("SourceRA"))]
        for field_name, ref_obj in refs:
            if ref_obj is None:
                if field_name == "BeginObjectRA":
                    _drop(dropped, context, row, field_name=field_name,
                          reason=(
                              "annotation created but BeginObjectRA "
                              "could not be wired to the annotated "
                              "object (#312)"))
                continue
            ok, detail = _verified_write.verified_setattr(
                note, field_name, ref_obj,
                label="CmBaseAnnotation.%s" % field_name,
                catch=(Exception,), log=_log)
            if not ok:
                _drop(dropped, context, row, field_name=field_name,
                      reason="annotation %s not wired: WRITE_FAILED: %s "
                             "(#312)" % (field_name, detail))
        for ws_id, text in sorted((row.get("comment_alts") or {}).items()):
            ok, detail = _write_comment_alt(target, note, ws_id, text)
            if not ok:
                _drop(dropped, context, row, field_name="Comment",
                      reason="annotation Comment[%s] not written: "
                             "WRITE_FAILED: %s (#312)" % (ws_id, detail),
                      item_name=text[:60], item_guid="")
        for date_field in ("DateCreated", "DateModified"):
            value = getattr(annotation, date_field, None)
            if value is None:
                continue
            ok, detail = _verified_write.verified_setattr(
                note, date_field, value,
                label="CmBaseAnnotation.%s" % date_field,
                catch=(Exception,), log=_log)
            if not ok:
                _drop(dropped, context, row, field_name=date_field,
                      reason="annotation %s not copied: WRITE_FAILED: %s "
                             "(#312)" % (date_field, detail))
        # Read-back: success is the GUID present in the target afterwards,
        # not Create returning normally.
        landed = _target_object(target, row["guid"])
        if landed is None or landed is _TARGET_READ_FAILED:
            # A fake target may not index created objects by GUID; the
            # AnnotationsOC membership is the other honest read-back.
            owner = _target_annotations_owner(target)
            members = []
            if owner is not None:
                try:
                    members = list(owner.AnnotationsOC)
                except TypeError:
                    members = []
            if not any(_references._guid_str(m) == row["guid"]
                       for m in members):
                _drop(dropped, context, row, field_name="AnnotationsOC",
                      reason=(
                          "text annotation create not confirmed on "
                          "read-back: GUID absent from target (#312)"))
                failed.append(row["guid"])
                continue
        created.append(row["guid"])

    return {
        "created": created,
        "linked": [r["guid"] for r, _ in result["linked"]],
        "failed": failed,
        "reported": result["reported"],
    }
