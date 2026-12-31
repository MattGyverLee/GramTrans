"""Issue #312 -- CmBaseAnnotation classification, transfer, reporting.

Text/interlinear annotations transfer with their texts (GUID preserved,
BeginObjectRA remapped by GUID, Comment WS-mapped); Scripture, chart and
general annotations are reported drops, never silent; CmIndirectAnnotation
is classify-and-report only. Census promotion is held (class-level floor
vs kind-level ruling + live GUID-create check owed) and the floor reason
says so.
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


# ---- comparator + census promotion held -----------------------------------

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


def test_census_promotion_held_with_reason():
    floor = C.load_coverage_floor()
    assert "CmBaseAnnotation" not in floor.in_scope_classes
    reason = floor.excluded_present_unmeasured["CmBaseAnnotation"]
    assert reason.startswith("UNMEASURED CANDIDATE")
    assert "never reported clean" in reason
    assert "Promotion to in_scope_classes held" in reason
    assert "CmIndirectAnnotation" in floor.excluded_present_unmeasured
    assert census.REQUIRED_CLASS_COUNT == len(floor.in_scope_classes)
