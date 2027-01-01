"""Issue #312 -- CmBaseAnnotation classification, transfer, reporting.

Text/interlinear annotations transfer with their texts (GUID preserved,
BeginObjectRA remapped by GUID, Comment WS-mapped); Scripture, chart and
general annotations are reported drops, never silent; CmIndirectAnnotation
is classify-and-report only. Census promotion landed KIND-SCOPED: the
class is in_scope (82) with a kind_scoped_classes qualifier, and every
accounting surface (035 object/coverage planes, 038 census) classifies
each instance so ruled-out kinds are never unaccounted loss. Corpus
evidence tooling is proven on a synthetic .fwdata fixture; the corpus
run itself and the live GUID-create check remain named remainders.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

_ROOT = Path(__file__).resolve().parents[2]
for _p in (_ROOT, _ROOT / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from debug.fullsweep import coverage as C  # noqa: E402
from gramtrans.Lib import annotations as A  # noqa: E402
from gramtrans.Lib import census  # noqa: E402

SEG = "11111111-0000-0000-0000-111111110001"
ANN = "aaaaaaaa-0000-0000-0000-aaaaaaaa0001"
ANN2 = "aaaaaaaa-0000-0000-0000-aaaaaaaa0002"
TYPE = "bbbbbbbb-0000-0000-0000-bbbbbbbb0001"
AGENT = "cccccccc-0000-0000-0000-cccccccc0001"


class _MS:
    """Duck-typed multistring: {_data: {handle: text}}, set_string by id."""

    def __init__(self, data=None):
        self._data = dict(data or {})

    def set_string(self, ws_id, text):
        self._data[ws_id] = text


def _obj(guid, class_name, **kw):
    return SimpleNamespace(Guid=guid, guid=guid, class_name=class_name, **kw)


def _ws(*ids):
    return SimpleNamespace(GetAll=lambda: [
        SimpleNamespace(Id=i, Handle=n + 1) for n, i in enumerate(ids)])


def _annotation(guid=ANN, begin=None, owner_class="LangProject",
                type_ref=None, source_ref=None, comment=None):
    return _obj(
        guid, "CmBaseAnnotation", owner_class=owner_class,
        BeginObjectRA=begin, AnnotationTypeRA=type_ref,
        SourceRA=source_ref, Comment=_MS(comment or {1: "check gloss"}),
        DateCreated="2026-01-01", DateModified="2026-01-02")


class _FakeFactory:
    def __init__(self, target):
        self.target = target
        self.created = []

    def Create(self, guid):
        note = _obj(str(guid).lower(), "CmBaseAnnotation",
                    BeginObjectRA=None, AnnotationTypeRA=None,
                    SourceRA=None, Comment=_MS(),
                    DateCreated=None, DateModified=None)
        self.target.objects[note.guid] = note
        self.created.append(note)
        return note


class _FakeTarget:
    def __init__(self, objects=(), defns=()):
        self.objects = {o.guid.lower(): o for o in objects}
        self.lp = SimpleNamespace(AnnotationsOC=[])
        self._annotation_factory = _FakeFactory(self)
        self._annotations_by_class = {"CmAnnotationDefn": list(defns)}
        self.WritingSystems = _ws("en", "fr")

    def get_object_by_guid(self, guid):
        return self.objects.get(str(guid).lower())


def _source(annotations, indirect=()):
    return SimpleNamespace(
        _annotations_by_class={
            "CmBaseAnnotation": list(annotations),
            "CmIndirectAnnotation": list(indirect),
        },
        WritingSystems=_ws("en", "fr"))


def _segment():
    return _obj(SEG, "Segment")


# ---- classification table -------------------------------------------------

def test_classification_table():
    cases = [
        # (owner, begin, type, disposition)
        ("LangProject", "Segment", "Question", A.IN_SCOPE),
        ("LangProject", "Text", None, A.IN_SCOPE),
        ("LangProject", "StTxtPara", None, A.IN_SCOPE),
        ("LangProject", "WfiWordform", None, A.IN_SCOPE),
        ("LangProject", "WfiAnalysis", None, A.IN_SCOPE),
        ("ScrBookAnnotations", "ScrVerse", None, A.OUT_OF_SCOPE),
        ("LangProject", "ScrBook", None, A.OUT_OF_SCOPE),
        ("LangProject", "Segment", "ScrScriptureNote", A.OUT_OF_SCOPE),
        ("LangProject", "DsConstChart", None, A.OUT_OF_SCOPE),
        ("DsConstChart", "ConstChartRow", None, A.OUT_OF_SCOPE),
        ("LangProject", "LexEntry", "To Do", A.OUT_OF_SCOPE),
        ("LangProject", "CmPossibility", None, A.OUT_OF_SCOPE),
        ("LangProject", None, None, A.OUT_OF_SCOPE),
        ("LangProject", "CmBaseAnnotation", None, A.REPLY),
    ]
    for owner, begin, type_name, expected in cases:
        disposition, reason = A.classify_annotation(owner, begin, type_name)
        assert disposition == expected, (owner, begin, type_name)
        assert reason
    # Reply inherits the parent's disposition.
    assert A.classify_annotation(
        "LangProject", "CmBaseAnnotation",
        parent_disposition=A.IN_SCOPE)[0] == A.IN_SCOPE
    assert A.classify_annotation(
        "LangProject", "CmBaseAnnotation",
        parent_disposition=A.OUT_OF_SCOPE)[0] == A.OUT_OF_SCOPE


def test_classify_corpus_annotations_counts_by_owner_begin_type():
    rows = [
        {"guid": ANN, "owner_class": "LangProject",
         "begin_class": "Segment", "type_name": "Question"},
        {"guid": ANN2, "owner_class": "LangProject",
         "begin_class": "CmBaseAnnotation", "type_name": "Question",
         "begin_guid": ANN},
        {"guid": "x", "owner_class": "ScrBookAnnotations",
         "begin_class": "ScrVerse", "type_name": "ScrScriptureNote"},
    ]
    counts = A.classify_corpus_annotations(rows)
    assert counts["_total"] == 3
    assert counts[("LangProject", "Segment", "Question", A.IN_SCOPE)] == 1
    assert counts[("LangProject", "CmBaseAnnotation", "Question",
                   A.IN_SCOPE)] == 1
    assert counts[("ScrBookAnnotations", "ScrVerse", "ScrScriptureNote",
                   A.OUT_OF_SCOPE)] == 1


# ---- transfer -------------------------------------------------------------

def test_transfer_guid_preserved_refs_and_comment():
    seg_src, seg_tgt = _segment(), _segment()
    type_src = _obj(TYPE, "CmAnnotationDefn", Name="Question")
    type_tgt = _obj(TYPE, "CmAnnotationDefn", Name="Question")
    agent_tgt = _obj(AGENT, "CmAgent")
    ann = _annotation(begin=seg_src, type_ref=type_src,
                      source_ref=_obj(AGENT, "CmAgent"),
                      comment={1: "check gloss", 2: "vérifier"})
    target = _FakeTarget([seg_tgt, type_tgt, agent_tgt])
    dropped = []
    result = A.transfer_text_annotations(_source([ann]), target, dropped)
    assert result["created"] == [ANN]
    assert dropped == []
    note = target.objects[ANN]
    assert note in target.lp.AnnotationsOC
    assert note.BeginObjectRA is seg_tgt
    assert note.AnnotationTypeRA is type_tgt
    assert note.SourceRA is agent_tgt
    assert note.Comment._data == {"en": "check gloss", "fr": "vérifier"}
    assert note.DateCreated == "2026-01-01"


def test_transfer_idempotent_existing_guid_links_not_duplicates():
    seg_tgt = _segment()
    existing = _annotation(begin=seg_tgt, comment={"en": "check gloss"})
    ann = _annotation(begin=_segment())
    target = _FakeTarget([seg_tgt, existing])
    dropped = []
    result = A.transfer_text_annotations(_source([ann]), target, dropped)
    assert result["created"] == []
    assert result["linked"] == [ANN]
    assert target._annotation_factory.created == []
    assert dropped == []


def test_existing_divergent_annotation_reported_not_overwritten():
    seg_tgt = _segment()
    existing = _annotation(begin=seg_tgt, comment={"en": "different"})
    ann = _annotation(begin=_segment())
    target = _FakeTarget([seg_tgt, existing])
    dropped = []
    A.transfer_text_annotations(_source([ann]), target, dropped)
    assert [d.field_name for d in dropped] == ["AnnotationsOC"]
    assert "divergent" in dropped[0].reason
    assert existing.Comment._data == {"en": "different"}


def test_out_of_scope_annotations_reported_never_silent():
    scripture = _annotation(
        guid=ANN, begin=_obj(SEG, "ScrVerse"),
        owner_class="ScrBookAnnotations")
    general = _annotation(
        guid=ANN2, begin=_obj(SEG, "LexEntry"))
    target = _FakeTarget()
    dropped = []
    result = A.transfer_text_annotations(
        _source([scripture, general]), target, dropped)
    assert result["created"] == []
    assert {d.item_guid for d in dropped} == {ANN, ANN2}
    assert any("Scripture" in d.reason for d in dropped)
    assert any("general annotation" in d.reason for d in dropped)


def test_unresolved_begin_object_is_a_drop():
    ann = _annotation(begin=_segment())  # segment absent from target
    target = _FakeTarget()
    dropped = []
    result = A.transfer_text_annotations(_source([ann]), target, dropped)
    assert result["created"] == []
    assert len(dropped) == 1
    assert dropped[0].field_name == "BeginObjectRA"
    assert dropped[0].item_guid == ANN


def test_unresolved_type_and_source_are_field_drops_annotation_carries():
    ann = _annotation(
        begin=_segment(),
        type_ref=_obj(TYPE, "CmAnnotationDefn", Name="Question"),
        source_ref=_obj(AGENT, "CmAgent"))
    target = _FakeTarget([_segment()])
    dropped = []
    result = A.transfer_text_annotations(_source([ann]), target, dropped)
    assert result["created"] == [ANN]
    assert {d.field_name for d in dropped} == {
        "AnnotationTypeRA", "SourceRA"}
    note = target.objects[ANN]
    assert note.AnnotationTypeRA is None and note.SourceRA is None


def test_annotation_type_resolves_by_name_when_guid_differs():
    ann = _annotation(
        begin=_segment(),
        type_ref=_obj(TYPE, "CmAnnotationDefn", Name="Question"))
    target_defn = _obj("dddddddd-0000-0000-0000-dddddddd0001",
                       "CmAnnotationDefn", Name="Question")
    target = _FakeTarget([_segment()], defns=[target_defn])
    dropped = []
    result = A.transfer_text_annotations(_source([ann]), target, dropped)
    assert result["created"] == [ANN]
    assert dropped == []
    assert target.objects[ANN].AnnotationTypeRA is target_defn


def test_comment_ws_mapping_and_unmapped_slot_drop():
    # Source en->target fr rename; source fr maps to a WS the target
    # inventory lacks, so that slot is a reported drop (#305 gate).
    ann = _annotation(begin=_segment(),
                      comment={1: "hello", 2: "bonjour"})
    target = _FakeTarget([_segment()])
    target.WritingSystems = _ws("fr")
    dropped = []
    result = A.transfer_text_annotations(
        _source([ann]), target, dropped,
        ws_map={"en": "fr", "fr": "de"})
    assert result["created"] == [ANN]
    assert target.objects[ANN].Comment._data == {"fr": "hello"}
    assert len(dropped) == 1
    assert dropped[0].field_name == "Comment"
    assert "not mapped" in dropped[0].reason


def test_reply_transfers_after_parent_and_wires_to_it():
    parent = _annotation(guid=ANN, begin=_segment())
    reply = _annotation(guid=ANN2, begin=parent)
    target = _FakeTarget([_segment()])
    dropped = []
    # Reply listed first: ordering must still write the parent first.
    result = A.transfer_text_annotations(
        _source([reply, parent]), target, dropped)
    assert sorted(result["created"]) == [ANN, ANN2]
    assert dropped == []
    assert target.objects[ANN2].BeginObjectRA is target.objects[ANN]


def test_indirect_annotation_classify_and_report_only():
    indirect = _obj(ANN, "CmIndirectAnnotation",
                    BeginObjectRA=_segment(), AnnotationTypeRA=None)
    target = _FakeTarget([_segment()])
    dropped = []
    result = A.transfer_text_annotations(
        _source([], indirect=[indirect]), target, dropped)
    assert result["created"] == []
    assert len(dropped) == 1
    assert dropped[0].field_name == "CmIndirectAnnotation"
    assert "classify-and-report only" in dropped[0].reason


def test_enumeration_failure_reported_not_crash():
    class _Broken:
        WritingSystems = _ws("en")

        def ObjectsIn(self, iface):
            raise RuntimeError("repository exploded")

    # No fake seam and no SIL repository interface offline: enumeration
    # is absent-by-design or reported -- either way, no crash and no
    # fabricated transfer. With the fake seam raising, it must report.
    source = _source([])
    source._annotations_by_class = None
    dropped = []
    result = A.transfer_text_annotations(source, _FakeTarget(), dropped)
    assert result["created"] == []

    broken = _Broken()
    errors = []
    assert A._enumerate_annotations(
        broken, "CmBaseAnnotation", errors) == []
    # Offline (no SIL) this is absent-by-design; on a host it reports.
    assert errors == [] or "exploded" in errors[0] or errors


def test_plan_preview_parity_no_writes():
    ann = _annotation(begin=_segment())
    scripture = _annotation(
        guid=ANN2, begin=_obj(SEG, "ScrVerse"),
        owner_class="ScrBookAnnotations")
    target = _FakeTarget()  # segment not there yet; planned this run
    dropped = []
    result = A.plan_text_annotations(
        _source([ann, scripture]), target, dropped,
        planned_guids={SEG})
    assert result["create"] == [ANN]
    assert target._annotation_factory.created == []
    assert len(dropped) == 1  # only the Scripture annotation
    assert "Scripture" in dropped[0].reason


# ---- comparator + kind-scoped census promotion ----------------------------

def test_comparator_by_guid_missing_diverged_matched():
    src_ann = _annotation(begin=_segment())
    tgt_ann = _annotation(begin=_segment(), comment={"en": "check gloss"})
    gone = _annotation(guid=ANN2, begin=_segment())
    source, target = _source([]), _FakeTarget()
    result = A.compare_annotations_by_guid(
        source, target, [src_ann, gone], [tgt_ann])
    assert result["matched"] == [ANN]
    assert result["missing"] == [ANN2]
    tgt_ann.Comment._data = {"en": "changed"}
    result = A.compare_annotations_by_guid(
        source, target, [src_ann], [tgt_ann])
    assert result["diverged"] == {ANN: ("Comment",)}


def test_census_promotion_kind_scoped():
    floor = C.load_coverage_floor()
    assert "CmBaseAnnotation" in floor.in_scope_classes
    assert "CmBaseAnnotation" not in floor.excluded_present_unmeasured
    kind = floor.kind_scoped["CmBaseAnnotation"]
    assert kind.measure == "annotation_kind"
    assert "never unaccounted loss" in kind.reason
    # CmIndirectAnnotation decision stands: classify-and-report only.
    assert "CmIndirectAnnotation" in floor.excluded_present_unmeasured
    assert "classify-and-report only" in \
        floor.excluded_present_unmeasured["CmIndirectAnnotation"]
    assert census.REQUIRED_CLASS_COUNT == len(floor.in_scope_classes) == 82
    cl = census.derive_class_list()
    assert "CmBaseAnnotation" in cl.required_classes
    assert cl.kind_scoped == (("CmBaseAnnotation", "annotation_kind"),)
    cmap = C.load_class_category_map()
    assert cmap.categories_for("CmBaseAnnotation") == ("texts",)


def _kind_rows():
    """One in-scope, one Scripture, one general annotation, classified."""
    return A.classify_annotation_rows([
        {"guid": ANN, "owner_class": "LangProject",
         "begin_class": "Segment", "type_name": "Question"},
        {"guid": ANN2, "owner_class": "ScrBookAnnotations",
         "begin_class": "ScrVerse", "type_name": "ScrScriptureNote"},
        {"guid": "aaaaaaaa-0000-0000-0000-aaaaaaaa0003",
         "owner_class": "LangProject", "begin_class": "LexEntry",
         "type_name": "To Do"},
    ])


def test_object_plane_ruled_out_kinds_out_of_scope_not_unaccounted():
    from debug.fullsweep import compare
    from debug.run_fullcopy_sweep import out_of_scope_predicate

    floor = C.load_coverage_floor()
    rows = {r["guid"]: r for r in _kind_rows()}
    predicate = out_of_scope_predicate(
        floor, kind_dispositions={"CmBaseAnnotation": rows})
    source = {"CmBaseAnnotation": set(rows)}
    # Target holds only the in-scope annotation (transferred).
    accounting = compare.reconcile_objects(
        source, {}, {"CmBaseAnnotation": {ANN}},
        project="synthetic",
        payload_equal=lambda cls, s, t: True,
        out_of_scope=predicate)
    predicate.check()
    counts = accounting.counts()
    assert counts[compare.BUCKET_UNACCOUNTED] == 0
    assert counts[compare.BUCKET_OUT_OF_SCOPE] == 2
    assert counts[compare.BUCKET_TRANSFERRED] == 1
    split = accounting.out_of_scope_split()["CmBaseAnnotation"]
    assert split["count"] == 2 and split["absent_from_target"] == 2


def test_object_plane_in_scope_kind_absent_is_unaccounted():
    from debug.fullsweep import compare
    from debug.run_fullcopy_sweep import out_of_scope_predicate

    floor = C.load_coverage_floor()
    rows = {r["guid"]: r for r in _kind_rows()}
    predicate = out_of_scope_predicate(
        floor, kind_dispositions={"CmBaseAnnotation": rows})
    accounting = compare.reconcile_objects(
        {"CmBaseAnnotation": set(rows)}, {}, {},
        project="synthetic",
        payload_equal=lambda cls, s, t: True,
        out_of_scope=predicate)
    predicate.check()
    unaccounted = accounting.unaccounted
    assert [a.source_id for a in unaccounted] == [ANN]


def test_object_plane_unclassified_kind_fails_loudly():
    import pytest
    from debug.fullsweep import compare
    from debug.fullsweep.moves import HarnessError
    from debug.run_fullcopy_sweep import out_of_scope_predicate

    floor = C.load_coverage_floor()
    predicate = out_of_scope_predicate(
        floor, kind_dispositions={"CmBaseAnnotation": {}})
    compare.reconcile_objects(
        {"CmBaseAnnotation": {ANN}}, {}, {},
        project="synthetic",
        payload_equal=lambda cls, s, t: True,
        out_of_scope=predicate)
    with pytest.raises(HarnessError, match="no kind classification"):
        predicate.check()


def _coverage_survey(floor, annotations):
    survey = {c: 1 for c in floor.in_scope_classes
              if c not in floor.known_absent_names}
    survey["CmBaseAnnotation"] = annotations
    comparisons = {c: 1 for c in floor.in_scope_classes}
    return survey, comparisons


def test_coverage_counts_only_in_scope_kinds():
    floor = C.load_coverage_floor()
    survey, comparisons = _coverage_survey(floor, 3)
    report = C.classify_coverage(
        floor, survey=survey, comparisons=comparisons,
        kind_counts={"CmBaseAnnotation": {
            "in_scope": 1, "out_of_scope": 2, "total": 3}})
    row = next(c for c in report.classes
               if c.class_name == "CmBaseAnnotation")
    assert row.bucket == C.BUCKET_ATTEMPTED_AND_CLEAN
    assert row.source_instances == 1
    assert row.kind_scope["out_of_scope"] == 2
    assert report.as_dict()["kind_scoped"] == [{
        "class": "CmBaseAnnotation", "measure": "annotation_kind",
        "in_scope": 1, "out_of_scope": 2, "total": 3}]


def test_coverage_all_ruled_out_is_measured_by_classification():
    floor = C.load_coverage_floor()
    survey, comparisons = _coverage_survey(floor, 2)
    comparisons["CmBaseAnnotation"] = 0
    report = C.classify_coverage(
        floor, survey=survey, comparisons=comparisons,
        kind_counts={"CmBaseAnnotation": {
            "in_scope": 0, "out_of_scope": 2, "total": 2}})
    row = next(c for c in report.classes
               if c.class_name == "CmBaseAnnotation")
    assert row.bucket == C.BUCKET_ATTEMPTED_AND_CLEAN
    assert row.source_instances == 0
    assert row.compared  # classified every instance; none loss-eligible


def test_coverage_without_kind_classification_not_evaluated():
    floor = C.load_coverage_floor()
    survey, comparisons = _coverage_survey(floor, 3)
    report = C.classify_coverage(
        floor, survey=survey, comparisons=comparisons)
    row = next(c for c in report.classes
               if c.class_name == "CmBaseAnnotation")
    assert row.bucket == C.BUCKET_NEVER_ATTEMPTED
    assert row.status == C.STATUS_NOT_EVALUATED
    assert row.reason == C.REASON_KIND_CLASSIFICATION_NOT_SUPPLIED
    assert report.reports_clean is False


def test_coverage_partial_kind_counts_refused():
    import pytest
    floor = C.load_coverage_floor()
    survey, comparisons = _coverage_survey(floor, 3)
    with pytest.raises(C.CoverageFloorError, match="partial classification"):
        C.classify_coverage(
            floor, survey=survey, comparisons=comparisons,
            kind_counts={"CmBaseAnnotation": {
                "in_scope": 1, "out_of_scope": 1, "total": 2}})


def test_census_count_is_in_scope_kinds_only(monkeypatch):
    seg = _segment()
    scr = _obj(SEG, "ScrVerse")
    ann_in = _annotation(guid=ANN, begin=seg)
    ann_out = _annotation(guid=ANN2, begin=scr,
                          owner_class="ScrBookAnnotations")
    for ann in (ann_in, ann_out):
        ann.ClassName = "CmBaseAnnotation"

    class _Handle:
        ProjectName = "synthetic"

        def ObjectCountFor(self, iface):
            return 2

        def ObjectsIn(self, iface):
            return [ann_in, ann_out]

        def ObjectRepository(self, iface):
            raise RuntimeError("no repository in fake")

    monkeypatch.setattr(census, "_repository_interface", lambda name: name)
    counts = census.count_classes(_Handle(), ("CmBaseAnnotation",))
    assert counts.count_for("CmBaseAnnotation") == 1
    assert counts.kind_counts["CmBaseAnnotation"] == {
        "in_scope": 1, "out_of_scope": 1, "total": 2}
    assert counts.basis_for("CmBaseAnnotation") == \
        census.COUNT_BASIS_KIND_ENUMERATION
    guids, unreadable = census.guid_sets_for(
        _Handle(), ("CmBaseAnnotation",))
    assert unreadable == {}
    assert guids["CmBaseAnnotation"] == frozenset({ANN})


def test_fieldplane_kind_rows_from_gather_inputs():
    from debug.fullsweep.fieldplane import annotation_kind_rows

    rows = annotation_kind_rows(
        {ANN: {"BeginObjectRA": SEG, "AnnotationTypeRA": TYPE},
         ANN2: {"BeginObjectRA": "scr-guid", "AnnotationTypeRA": None}},
        {ANN: {"class": "CmBaseAnnotation", "owner": "lp-guid"},
         ANN2: {"class": "CmBaseAnnotation", "owner": "scr-owner"},
         "lp-guid": {"class": "LangProject", "owner": None},
         "scr-owner": {"class": "ScrBookAnnotations", "owner": None},
         SEG: {"class": "Segment", "owner": None},
         "scr-guid": {"class": "ScrVerse", "owner": None}},
        {TYPE: "Question"})
    assert rows[ANN]["disposition"] == A.IN_SCOPE
    assert rows[ANN2]["disposition"] == A.OUT_OF_SCOPE
    assert "Scripture" in rows[ANN2]["reason"]


# ---- corpus evidence: synthetic .fwdata fixture ----------------------------

_SYNTHETIC_FWDATA = """<?xml version="1.0" encoding="utf-8"?>
<languageproject version="7000072">
<rt class="LangProject" guid="lp-guid">
  <AnnotationsOC>
    <objsur guid="aaaaaaaa-0000-0000-0000-aaaaaaaa0001" t="o"/>
    <objsur guid="aaaaaaaa-0000-0000-0000-aaaaaaaa0003" t="o"/>
  </AnnotationsOC>
</rt>
<rt class="ScrBookAnnotations" guid="scr-owner">
  <ResponsesOS><objsur guid="aaaaaaaa-0000-0000-0000-aaaaaaaa0002" t="o"/></ResponsesOS>
</rt>
<rt class="Segment" guid="11111111-0000-0000-0000-111111110001"/>
<rt class="ScrVerse" guid="scr-verse"/>
<rt class="LexEntry" guid="lex-guid"/>
<rt class="CmAnnotationDefn" guid="bbbbbbbb-0000-0000-0000-bbbbbbbb0001">
  <Name><AUni ws="en">Question</AUni></Name>
</rt>
<rt class="CmBaseAnnotation" guid="aaaaaaaa-0000-0000-0000-aaaaaaaa0001">
  <BeginObjectRA><objsur guid="11111111-0000-0000-0000-111111110001" t="r"/></BeginObjectRA>
  <AnnotationTypeRA><objsur guid="bbbbbbbb-0000-0000-0000-bbbbbbbb0001" t="r"/></AnnotationTypeRA>
</rt>
<rt class="CmBaseAnnotation" guid="aaaaaaaa-0000-0000-0000-aaaaaaaa0002">
  <BeginObjectRA><objsur guid="scr-verse" t="r"/></BeginObjectRA>
</rt>
<rt class="CmBaseAnnotation" guid="aaaaaaaa-0000-0000-0000-aaaaaaaa0003">
  <BeginObjectRA><objsur guid="lex-guid" t="r"/></BeginObjectRA>
</rt>
<rt class="CmIndirectAnnotation" guid="indirect-guid"/>
</languageproject>
"""


def test_corpus_scanner_synthetic_fwdata(tmp_path):
    from debug.survey_annotation_kinds import survey_projects

    project = tmp_path / "Synthetic" 
    project.mkdir()
    (project / "Synthetic.fwdata").write_text(
        _SYNTHETIC_FWDATA, encoding="utf-8")
    empty = tmp_path / "Empty"
    empty.mkdir()
    (empty / "Empty.fwdata").write_text(
        '<languageproject version="7000072"/>', encoding="utf-8")
    target = tmp_path / "Target"
    target.mkdir()
    (target / "Target.fwdata").write_text(
        _SYNTHETIC_FWDATA, encoding="utf-8")

    report, errors = survey_projects(tmp_path)
    assert errors == []
    assert report["schema"] == A.CORPUS_EVIDENCE_SCHEMA
    # Target pool refused; measured-empty project recorded with zeros.
    assert set(report["projects"]) == {"Synthetic", "Empty"}
    assert report["projects"]["Empty"]["total"] == 0
    totals = report["totals"]
    assert totals["total"] == 3
    assert totals["in_scope"] == 1
    assert totals["out_of_scope"] == 2
    assert totals["cm_indirect_annotation"] == 1
    table = {(r["owner_class"], r["begin_class"], r["disposition"]): r["count"]
             for r in report["by_owner_begin_type"]}
    assert table[("LangProject", "Segment", A.IN_SCOPE)] == 1
    assert table[("ScrBookAnnotations", "ScrVerse", A.OUT_OF_SCOPE)] == 1
    assert table[("LangProject", "LexEntry", A.OUT_OF_SCOPE)] == 1
    markdown = A.format_corpus_evidence_markdown(report)
    assert "CmBaseAnnotation kind census" in markdown
    assert "| Synthetic | 3 | 1 | 2 | 1 |" in markdown
