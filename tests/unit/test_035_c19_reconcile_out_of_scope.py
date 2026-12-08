"""Cycle 19 / issue #308: ``run_one_project`` forwards an ``out_of_scope``
predicate to the plane-1 reconciliation, so an identity-matched OUT-class
object is LISTED, never handed to the field-plane comparator.

The regression drives the real ``run_one_project`` with a REAL
``FieldPlaneComparator`` (``in_scope_classes`` set from the shipped floor) and
a fake gather. Only the I/O edges are faked: restore, census, the two
transfers, the fingerprint and the write-boundary assertions. Nothing here
opens a project.
"""
from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

_REPO = Path(__file__).resolve().parents[2]
for _p in (_REPO, _REPO / "src", _REPO / "tests" / "integration"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from debug import run_fullcopy_sweep as sweep               # noqa: E402
from debug.fullsweep import compare                         # noqa: E402
from debug.fullsweep import coverage as C                   # noqa: E402
from debug.fullsweep import fieldplane as FP                # noqa: E402
from debug.fullsweep.moves import HarnessError              # noqa: E402
from debug.fullsweep.safety import SourceFingerprint        # noqa: E402

CONTRACTS = sweep.DEFAULT_CONTRACTS_DIR
PROJ = "Ejagham Mini"
G_IN = "0889c48c-716a-4533-87dd-1a9d17868cd6"
G_OUT = "26813520-5cb6-4b1c-bef0-a33195ac1586"
G_OUT_ABSENT = "4f7a69a7-67fc-4b63-a85a-828ca8835bd2"
IN_CLASS = "PartOfSpeech"
OUT_CLASS = "CmAgentEvaluation"      # excluded_present_unmeasured on the floor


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
        return frozenset({"Name"}), {"Name": {"en": "x"}}


def fake_gather(monkeypatch, reader=None):
    """The cycle-14 pattern: the REAL gather over a fake project/reader."""
    reader = reader or _Reader()
    monkeypatch.setattr(FP, "_enumerate_objects",
                        lambda _p, _n: ({IN_CLASS: [G_IN]}, {}))

    def gather(name, **kw):
        return FP.gather_field_plane_side(
            name, open_project=lambda _n: (_Proj(), lambda: None),
            reader_factory=lambda _p: reader, **kw)
    gather.reader = reader
    return gather


def load_driver():
    spec = importlib.util.spec_from_file_location(
        "_c19_driver", _REPO / "debug" / "run_fullcopy_sweep.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def drive(monkeypatch, tmp_path, *, source, before, after, drops=(),
          gather=None, contracts=None, **kw):
    """Run the REAL ``run_one_project`` with the I/O edges faked."""
    from harness import full_run

    driver = load_driver()
    fp = SourceFingerprint(1, 1, "h", 1, "s", False)
    monkeypatch.setattr(driver, "capture_fingerprint", lambda *a, **k: fp)
    monkeypatch.setattr(driver, "restore_from_pinned_baseline",
                        lambda *a, **k: SimpleNamespace(as_dict=lambda: {"fake": True}))
    monkeypatch.setattr(driver, "assert_first_write_boundary", lambda *a, **k: None)
    monkeypatch.setattr(driver, "assert_both_boundaries_evaluated", lambda *a, **k: None)
    monkeypatch.setattr(driver, "survey_for_coverage",
                        lambda artifact, floor, objs, **k: (dict(objs), True))

    def census(name, **k):
        scope = k.get("scope", "")
        if scope.endswith("census_baseline"):
            return {c: set(v) for c, v in before.items()}
        if scope.endswith("source_inventory"):
            return {c: set(v) for c, v in source.items()}
        return {c: set(v) for c, v in after.items()}
    monkeypatch.setattr(driver, "census_project", census)

    report = SimpleNamespace(dropped_items=tuple(drops), per_category={}, skips=())
    monkeypatch.setattr(full_run, "run_full_transfer",
                        lambda *a, **k: (SimpleNamespace(actions=()), report))

    pinned = types.SimpleNamespace(as_dict=lambda: {"fake": True})
    gather = gather or fake_gather(monkeypatch)
    art = driver.run_one_project(
        PROJ, target_name="Target", frozen_sources=(PROJ,),
        allowlist=driver.DEFAULT_ALLOWLIST, run_intent="gate",
        pinned_baseline=pinned, exclude_categories=[], diagnostic_level="normal",
        artifacts_dir=tmp_path / "artifacts",
        contracts_dir=contracts or CONTRACTS, gather_side=gather, **kw)
    return art, driver


# ---------------------------------------------------------------------------
# the P0 regression: NO new kwargs are passed to run_one_project
# ---------------------------------------------------------------------------

def test_identity_matched_out_class_object_is_listed_not_compared(monkeypatch, tmp_path):
    """FAILS on f1c02d6 (OutOfScopeClassError escapes run_one_project)."""
    gather = fake_gather(monkeypatch)
    art, _d = drive(
        monkeypatch, tmp_path, gather=gather,
        source={IN_CLASS: {G_IN}, OUT_CLASS: {G_OUT}},
        before={}, after={IN_CLASS: {G_IN}, OUT_CLASS: {G_OUT}})
    counts = art.accounting["counts"]
    assert counts[compare.BUCKET_OUT_OF_SCOPE] == 1
    assert art.accounting["total"] == 2                 # FR-097: exactly one bucket each
    assert OUT_CLASS not in gather.reader.read_classes  # never read for comparison
    assert not any("OutOfScopeClassError" in e.get("error", "") for e in art.errors)


def test_out_bucket_detail_names_floor_list_and_presence():
    floor = C.load_coverage_floor(CONTRACTS / sweep.COVERAGE_FLOOR_NAME)
    acc = compare.reconcile_objects(
        {IN_CLASS: {G_IN}, OUT_CLASS: {G_OUT, G_OUT_ABSENT}}, {},
        {IN_CLASS: {G_IN}, OUT_CLASS: {G_OUT}}, project=PROJ,
        payload_equal=lambda *a: True,
        out_of_scope=sweep.out_of_scope_predicate(floor))
    detail = {a.source_id: a.detail for a in acc.in_bucket(compare.BUCKET_OUT_OF_SCOPE)}
    assert "listed, not compared" in detail[G_OUT]
    assert "excluded_present_unmeasured" in detail[G_OUT]
    assert "present in the target by identity" in detail[G_OUT]
    assert "listed, not compared" in detail[G_OUT_ABSENT]
    assert "absent from the target" in detail[G_OUT_ABSENT]
    assert not acc.unaccounted
    acc.assert_exactly_one_bucket_each()


def test_out_object_with_a_drop_record_skips_the_drop_loop_without_side_effects(
        monkeypatch, tmp_path):
    """OUT objects skip the drop loop. No guard reads the consumed-drop set, so a
    drop whose item is an OUT object changes neither the bucket nor the guards."""
    drop = SimpleNamespace(owner_kind="CmAgent", owner_guid=G_IN, owner_label="o",
                           field_name="Evaluations", item_name="n", item_guid=G_OUT_ABSENT,
                           reason="target list absent")
    base = dict(source={IN_CLASS: {G_IN}, OUT_CLASS: {G_OUT_ABSENT}},
                before={}, after={IN_CLASS: {G_IN}})
    a1, _ = drive(monkeypatch, tmp_path / "a", drops=(), **base)
    a2, _ = drive(monkeypatch, tmp_path / "b", drops=(drop,), **base)
    assert a1.accounting["counts"][compare.BUCKET_OUT_OF_SCOPE] == 1
    assert a2.accounting["counts"] == a1.accounting["counts"]
    assert {k: v["result"] for k, v in a2.guards.items()} == \
        {k: v["result"] for k, v in a1.guards.items()}


# ---------------------------------------------------------------------------
# a class on NO floor list fails loudly (nothing reads the contradiction)
# ---------------------------------------------------------------------------

def test_unrostered_class_fails_loudly_not_out_of_scope(monkeypatch, tmp_path):
    with pytest.raises(HarnessError, match="not on the coverage floor"):
        drive(monkeypatch, tmp_path,
              source={IN_CLASS: {G_IN}, "ZzNotOnAnyFloorList": {G_OUT}},
              before={}, after={IN_CLASS: {G_IN}, "ZzNotOnAnyFloorList": {G_OUT}})


def test_unrostered_contradiction_alone_does_not_reach_a_verdict():
    """The evidence behind the loud failure: coverage records the contradiction
    but no verdict code reads it, so quietly bucketing the class would pass."""
    floor = C.load_coverage_floor(CONTRACTS / sweep.COVERAGE_FLOOR_NAME)
    rpt = C.classify_coverage(floor, survey={"ZzNotOnAnyFloorList": 3})
    assert [c["kind"] for c in rpt.contradictions] == [C.CONTRADICTION_CLASS_NOT_ON_FLOOR]
    src = _REPO / "debug" / "fullsweep"
    for name in ("verdict.py", "guards.py", "artifact.py"):
        text = (src / name).read_text(encoding="utf-8")
        assert "contradictions" not in text and "reports_clean" not in text, name


def test_predicate_unit_contract():
    floor = C.load_coverage_floor(CONTRACTS / sweep.COVERAGE_FLOOR_NAME)
    pred = sweep.out_of_scope_predicate(floor)
    assert pred(IN_CLASS, G_IN) is None
    assert pred(OUT_CLASS, G_OUT) == "floor list: excluded_present_unmeasured"
    if floor.excluded_not_measurable:
        cls = sorted(floor.excluded_not_measurable)[0]
        assert pred(cls, G_OUT) == "floor list: excluded_not_measurable"
    assert set(floor.in_scope_classes).isdisjoint(floor.excluded_present_unmeasured)


def test_field_plane_guard_is_not_relaxed():
    """_require_in_scope still refuses an OUT class; payload_equal never answers
    None or True for it."""
    comp = FP.FieldPlaneComparator.__new__(FP.FieldPlaneComparator)
    comp.in_scope_classes = frozenset({IN_CLASS})
    with pytest.raises(FP.OutOfScopeClassError):
        comp.payload_equal(OUT_CLASS, G_OUT, G_OUT)
