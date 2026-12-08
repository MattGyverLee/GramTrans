"""Feature 035 -- T045i cycle 14, item 1: OUT classes never reach the comparator.

R7: an OUT class is "listed, not compared". The production gather used to be
called with no ``classes=``, so every present class (including the OUT ones)
was read and compared. These tests pin the narrowed call, the early guard, and
an end-to-end run with an OUT class present on both sides.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_ROOT = Path(__file__).resolve().parents[2]
for _p in (_ROOT, _ROOT / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from debug import run_fullcopy_sweep as sweep  # noqa: E402
from debug.fullsweep import coverage as C  # noqa: E402
from debug.fullsweep import fieldplane as FP  # noqa: E402
WS_MODE_FULL = sweep.WS_MODE_FULL

G1 = "0889c48c-716a-4533-87dd-1a9d17868cd6"
G2 = "26813520-5cb6-4b1c-bef0-a33195ac1586"
OUT_CLASS = "Note"           # excluded_present_unmeasured on the shipped floor
IN_CLASS = "PartOfSpeech"
CONTRACTS = sweep.DEFAULT_CONTRACTS_DIR


def _art():
    return SimpleNamespace(errors=[], field_plane=None, writing_system_mapping=None)


class _Ws:
    def __init__(self, tag, handle):
        self.Tag, self.Handle = tag, handle


class _Proj:
    class WritingSystems:
        @staticmethod
        def GetAll():
            return [SimpleNamespace(Id="en", Handle=1), SimpleNamespace(Id="etu", Handle=2)]

    def GetDefaultVernacularWS(self):
        return ("etu", "Ejagham")

    def GetDefaultAnalysisWS(self):
        return ("en", "English")


class _Schema:
    def field_types(self):
        return {"Name": "MultiUnicode"}

    def custom_fields(self):
        return ()


class _Reader:
    def __init__(self):
        self.read_classes = []

    def schema(self, cls):
        return _Schema()

    def field_source(self, cls, guid):
        self.read_classes.append(cls)
        model = {"Name"} | set(_roster().excluded_for(cls))
        return (frozenset(model),
                {f: ({"en": "x"} if f == "Name" else None) for f in model})


def _roster():
    from debug.fullsweep.census import load_expected_divergent
    return load_expected_divergent(CONTRACTS / "expected-divergent.json")


def _fake_gather(monkeypatch, calls, reader):
    monkeypatch.setattr(
        FP, "_enumerate_objects",
        lambda _p, _n: ({IN_CLASS: [G1], OUT_CLASS: [G2]}, {}))

    def gather(name, **kw):
        calls.append((name, dict(kw)))
        return FP.gather_field_plane_side(
            name, open_project=lambda _n: (_Proj(), lambda: None),
            reader_factory=lambda _p: reader, **kw)
    return gather


def test_production_call_passes_the_floors_in_scope_classes_to_both_gathers(monkeypatch):
    calls, reader = [], _Reader()
    gather = _fake_gather(monkeypatch, calls, reader)
    cmp_ = sweep.build_field_plane(
        _art(), source_name="S", target_name="T", contracts_dir=CONTRACTS,
        gather_side=gather, ws_mapping_mode=WS_MODE_FULL,
        max_objects_per_class=None, natural_key_roster=None)
    assert cmp_ is not None
    floor = C.load_coverage_floor(CONTRACTS / sweep.COVERAGE_FLOOR_NAME)
    assert [c[0] for c in calls] == ["S", "T"]
    for _name, kw in calls:
        assert kw["classes"] is not None
        assert set(kw["classes"]) == set(floor.in_scope_classes)
        assert not set(kw["classes"]) & set(floor.excluded_present_unmeasured)


def test_out_class_present_on_both_sides_is_listed_not_compared_end_to_end(monkeypatch):
    calls, reader = [], _Reader()
    gather = _fake_gather(monkeypatch, calls, reader)
    art = _art()
    cmp_ = sweep.build_field_plane(
        art, source_name="S", target_name="T", contracts_dir=CONTRACTS,
        gather_side=gather, ws_mapping_mode=WS_MODE_FULL,
        max_objects_per_class=None, natural_key_roster=None)
    assert cmp_ is not None and art.field_plane["measured"] is True
    assert not art.errors
    # the OUT class's fields were never read, on either side
    assert OUT_CLASS not in reader.read_classes
    assert IN_CLASS in reader.read_classes
    # the in-scope pair compares cleanly; the run completes
    assert cmp_.payload_equal(IN_CLASS, G1, G1) is True
    # no comparisons exist for the OUT class
    assert OUT_CLASS not in cmp_.class_counters()[0]
    assert OUT_CLASS not in cmp_.field_counters()
    # and the coverage report reads it "listed, not compared"
    floor = C.load_coverage_floor(CONTRACTS / sweep.COVERAGE_FLOOR_NAME)
    survey = {c: 1 for c in floor.in_scope_classes if c not in floor.known_absent_names}
    survey.update({c: 0 for c in floor.excluded_present_unmeasured})
    survey[OUT_CLASS] = 1
    rpt = C.classify_coverage(floor, survey=survey,
                              comparisons=cmp_.class_counters()[0])
    d = rpt.as_dict()
    assert d["coverage_claim"] == C.COVERAGE_CLAIM == "listed, not compared"
    assert OUT_CLASS not in {r["class"] for r in d["per_class"]}


def _bare_comparator(**kw):
    return FP.FieldPlaneComparator(
        source_census=SimpleNamespace(values={}, coverage={}),
        target_census=SimpleNamespace(values={}, coverage={}),
        ws_mapping=None, **kw)


def test_out_of_scope_class_in_payload_equal_raises_naming_class_and_r7():
    cmp_ = _bare_comparator(in_scope_classes=[IN_CLASS],
                            category_for=lambda c: (_ for _ in ()).throw(
                                AssertionError("must fail before category_for")))
    with pytest.raises(FP.OutOfScopeClassError) as ei:
        cmp_.payload_equal(OUT_CLASS, G1, G2)
    assert OUT_CLASS in str(ei.value) and "R7" in str(ei.value)


def test_out_of_scope_class_in_a_census_is_refused_at_construction():
    census = SimpleNamespace(values={OUT_CLASS: {G1: {"Name": {"en": "x"}}}}, coverage={})
    with pytest.raises(FP.OutOfScopeClassError, match="R7"):
        FP.FieldPlaneComparator(
            source_census=census, target_census=SimpleNamespace(values={}, coverage={}),
            ws_mapping=None, in_scope_classes=[IN_CLASS])


# ===========================================================================
# Cycle 14 item 5 -- inline ws=/baseWs= annotations bypass the ws mapping
# ===========================================================================

from debug.fullsweep.compare import build_writing_system_mapping  # noqa: E402

_MARK = "\ufdd0"
_ANNOTATED_SRC = "text " + _MARK + "[ws=etu]"
_ANNOTATED_TGT = "text " + _MARK + "[ws=etu]"


def _cmp_text(mode, mapping, src=_ANNOTATED_SRC, tgt=_ANNOTATED_TGT, ftype="MultiUnicode",
              wrap=True):
    comparator = FP.FieldPlaneComparator(
        source_census=SimpleNamespace(
            values={IN_CLASS: {G1: {"Name": {"en": src} if wrap else src}}},
            coverage={IN_CLASS: SimpleNamespace(field_types={"Name": ftype})}),
        target_census=SimpleNamespace(
            values={IN_CLASS: {G2: {"Name": {"en": tgt} if wrap else tgt}}},
            coverage={IN_CLASS: SimpleNamespace(field_types={"Name": ftype})}),
        ws_mapping=mapping, source_ws_keys=("en",), target_ws_keys=("en",),
        target_ws_tags=("en", "etu"), ws_mapping_mode=mode)
    verdict = comparator.payload_equal(IN_CLASS, G1, G2)
    return comparator, verdict


def _identity():
    return build_writing_system_mapping(("en", "etu"), ("en", "etu"))


def test_full_mode_identity_mapping_still_compares_inline_ws_annotations():
    comparator, verdict = _cmp_text(FP.WS_MODE_FULL, _identity())
    assert verdict is True
    assert comparator.field_counters()[IN_CLASS]["Name"]["performed"] == 1


def test_default_vernacular_mode_refuses_an_inline_ws_annotation():
    mapping = FP.build_ws_mapping_for_mode(
        FP.WS_MODE_DEFAULT_VERNACULAR, source_tags=("en", "etu"),
        target_tags=("en", "etu"), source_default_vernacular="etu",
        target_default_vernacular="etu")
    comparator, verdict = _cmp_text(FP.WS_MODE_DEFAULT_VERNACULAR, mapping)
    assert verdict is None                      # unverified, not "equal"
    row = comparator.field_counters()[IN_CLASS]["Name"]
    assert row["refused"] == 1 and row["performed"] == 0
    assert FP.NOT_COMPARED_INLINE_WS in comparator._per_class[IN_CLASS]["refusal_reasons"]


def test_a_non_identity_mapping_refuses_even_in_full_mode():
    mapping = build_writing_system_mapping(("en", "etu"), ("en", "etu"))
    mapping = type(mapping)(mapped={"en": "en", "etu": "xyz"},
                            to_create=frozenset(), skip_records=frozenset())
    comparator, verdict = _cmp_text(FP.WS_MODE_FULL, mapping)
    assert verdict is None
    assert comparator.field_counters()[IN_CLASS]["Name"]["refused"] == 1


def test_a_value_without_an_inline_ws_annotation_is_unaffected_by_the_refusal():
    mapping = FP.build_ws_mapping_for_mode(
        FP.WS_MODE_DEFAULT_VERNACULAR, source_tags=("en", "etu"),
        target_tags=("en", "etu"), source_default_vernacular="etu",
        target_default_vernacular="etu")
    # a non-ws run property is not an inline ws annotation: not refused.
    c2, _v2 = _cmp_text(FP.WS_MODE_DEFAULT_VERNACULAR, mapping,
                       src="x " + _MARK + "[i5=10]", tgt="x " + _MARK + "[i5=10]")
    assert c2.field_counters()[IN_CLASS]["Name"]["refused"] == 0


def test_a_text_value_field_is_refused_too():
    mapping = FP.build_ws_mapping_for_mode(
        FP.WS_MODE_DEFAULT_VERNACULAR, source_tags=("en", "etu"),
        target_tags=("en", "etu"), source_default_vernacular="etu",
        target_default_vernacular="etu")
    comparator, verdict = _cmp_text(
        FP.WS_MODE_DEFAULT_VERNACULAR, mapping, ftype="Binary", wrap=False,
        src=_MARK + "[ws=etu]", tgt=_MARK + "[ws=etu]")
    assert verdict is None
    assert comparator.field_counters()[IN_CLASS]["Name"]["refused"] == 1
