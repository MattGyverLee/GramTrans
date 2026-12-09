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
        model = {"Name"} | set(_roster().excluded_for(cls))
        return frozenset(model), {
            f: ({"en": "x"} if f == "Name" else None) for f in model}


def _roster():
    from debug.fullsweep.census import load_expected_divergent
    return load_expected_divergent(CONTRACTS / "expected-divergent.json")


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


@pytest.fixture(autouse=True)
def _hermetic_projects_root(monkeypatch, tmp_path_factory):
    """Point the FR-017 single-authority projects root at an empty tmp dir so
    these tests never depend on a real FieldWorks install (absent on CI).
    The safety check itself is untouched; the dir merely has to exist."""
    root = tmp_path_factory.mktemp("projects_root")
    monkeypatch.setenv("GRAMTRANS_PROJECTS_ROOT", str(root))


_REAL_GUARDS = frozenset({"TOTAL-ACCOUNTING"})


_drive_driver = [None]    # the driver of the latest drive(), for failure-path asserts


def drive(monkeypatch, tmp_path, *, source, before, after, drops=(),
          gather=None, contracts=None, force_other_guards=False,
          real_guards=_REAL_GUARDS, presence=None, **kw):
    """Run the REAL ``run_one_project`` with the I/O edges faked."""
    from harness import full_run

    driver = load_driver()
    fp = SourceFingerprint(1, 1, "h", 1, "s", False)
    monkeypatch.setattr(driver, "capture_fingerprint", lambda *a, **k: fp)
    driver.writes = writes = []   # every Target-touching edge appends here

    def fake_restore(*a, **k):
        writes.append("restore")
        return SimpleNamespace(as_dict=lambda: {"fake": True})
    monkeypatch.setattr(driver, "restore_from_pinned_baseline", fake_restore)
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
    # Cycle 20: the up-front source byte scan is faked (hermetic): by default
    # the source inventory's own classes, one count per object.
    scanned = {c: len(v) for c, v in source.items()} if presence is None else presence
    scan_calls = []

    def fake_scan(root, **k):
        scan_calls.append(k)
        return {"projects_scanned": 1, "skipped": [], "missing": [],
                "instances": dict(scanned), "projects_with": {}}
    monkeypatch.setattr(driver, "scan_class_presence", fake_scan)

    report = SimpleNamespace(dropped_items=tuple(drops), per_category={}, skips=())
    def fake_transfer(*a, **k):
        writes.append("transfer")
        return SimpleNamespace(actions=()), report
    monkeypatch.setattr(full_run, "run_full_transfer", fake_transfer)

    if force_other_guards:
        # A fake run cannot satisfy every guard (preflight, corpus index, ...),
        # and one not-evaluated guard sinks the verdict to VACUOUS. Force every
        # guard EXCEPT the ones under test to pass; TOTAL-ACCOUNTING, the
        # allowlist/ledger consumption and ``finalize_verdict`` stay real.
        real_all = driver.run_all_guards

        def _forced(name, real):
            return real if name in real_guards else type(real)(
                guard=name, result="pass", message="forced by test", evidence={})
        monkeypatch.setattr(driver, "run_all_guards", lambda ctx: {
            k: _forced(k, v) for k, v in real_all(ctx).items()})
        real_ai = driver.guard_artifact_integrity
        monkeypatch.setattr(driver, "guard_artifact_integrity",
                            lambda ctx: _forced("ARTIFACT-INTEGRITY", real_ai(ctx)))

    pinned = types.SimpleNamespace(as_dict=lambda: {"fake": True})
    gather = gather or fake_gather(monkeypatch)
    driver.scan_calls = scan_calls
    _drive_driver[0] = driver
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


# ===========================================================================
# COMMIT 2: driver-level ledger tests (same run_one_project harness)
# ===========================================================================

from debug.fullsweep import ledger as L                      # noqa: E402
from debug.fullsweep import issue_state as IS                # noqa: E402

LOSS_FIELD = "Name"


def _entry(**kw):
    raw = {"id": "EG-1", "class": IN_CLASS, "field": LOSS_FIELD,
           "issue": "#999", "evidence": "artifacts/fixture.json"}
    raw.update(kw)
    return L.LedgerEntry.from_json(raw)


def _open_issue(ref):
    return IS.IssueState("open", 1.0, "fake open", ref)


class _SidedReader(_Reader):
    """Source has Name; the target lost it. The side is set by the factory."""

    def __init__(self, source_value, target_value):
        super().__init__()
        self._vals = {"S": source_value, "T": target_value}
        self._side = "S"

    def field_source(self, cls, guid):
        self.read_classes.append(cls)
        model = {"Name"} | set(_roster().excluded_for(cls))
        return frozenset(model), {
            f: (self._vals[self._side] if f == "Name" else None) for f in model}


def lossy_gather(monkeypatch, *, source_value=None, target_value=None, dead=False):
    """The real gather over a fake project where TARGET lost ``Name``."""
    monkeypatch.setattr(FP, "_enumerate_objects",
                        lambda _p, _n: ({IN_CLASS: [G_IN]}, {}))
    reader = _SidedReader(source_value or {"en": "x"}, target_value)

    def gather(name, **kw):
        if dead:
            raise RuntimeError("the gather is dead")

        def factory(_p, _side="S" if name == PROJ else "T"):
            reader._side = _side
            return reader
        return FP.gather_field_plane_side(
            name, open_project=lambda _n: (_Proj(), lambda: None),
            reader_factory=factory, **kw)
    gather.reader = reader
    return gather


def _lossy_drive(monkeypatch, tmp_path, entries, **gkw):
    return drive(
        monkeypatch, tmp_path, gather=lossy_gather(monkeypatch, **gkw),
        source={IN_CLASS: {G_IN}}, before={}, after={IN_CLASS: {G_IN}},
        ledger_entries=entries, issue_checker=_open_issue,
        force_other_guards=True)


def test_loss_without_a_ledger_entry_is_unexplained(monkeypatch, tmp_path):
    art, _d = _lossy_drive(monkeypatch, tmp_path, ())
    assert art.verdict == "UNEXPLAINED_LOSS"
    assert art.accounting["counts"][compare.BUCKET_UNACCOUNTED] == 1


def test_consumed_ledger_entry_through_the_driver_is_pass_with_allowlist(
        monkeypatch, tmp_path):
    """Exercises ``_consumed``, ``finalize_verdict(field_plane_ran=...)`` and the
    artifact ``engine_gap_ledger`` block, none of which a hand-built verdict
    helper reaches."""
    art, _d = _lossy_drive(monkeypatch, tmp_path, (_entry(),))
    assert art.verdict == "PASS_WITH_ALLOWLIST" and art.exit_code == 0
    assert art.accounting["counts"][compare.BUCKET_LEDGER_EXPLAINED] == 1
    block = art.engine_gap_ledger
    assert block["entries"] == 1 and block["consumed"] == {"EG-1": 1}
    assert block["stale"] == [] and block["invalidations"] == []
    assert block["issue_checks"], "FR-119: the issue was checked"
    # the finding itself stays published (R7), and the loss section lists it
    assert any(f.get("class") == IN_CLASS and f.get("field") == LOSS_FIELD
               for f in art.findings)
    assert art.census["field_loss"]["lost_by_field"] == {
        IN_CLASS: [LOSS_FIELD]}
    assert art.census["field_loss"]["lost_ledger_eligible_by_field"] == {
        IN_CLASS: [LOSS_FIELD]}


def test_dead_field_plane_with_an_entry_is_vacuous_and_labels_stale_not_evaluated(
        monkeypatch, tmp_path):
    """The gather is dead, so no comparisons are measured. The only source object
    is OUT-class (listed, never compared), so plane 1 is clean and the verdict is
    decided by the not-evaluated field-plane guards."""
    art, _d = drive(
        monkeypatch, tmp_path, gather=lossy_gather(monkeypatch, dead=True),
        source={OUT_CLASS: {G_OUT}}, before={}, after={OUT_CLASS: {G_OUT}},
        ledger_entries=(_entry(),), issue_checker=_open_issue,
        force_other_guards=True,
        real_guards=frozenset({"TOTAL-ACCOUNTING", "COMPARISONS-PERFORMED"}))
    assert art.verdict == "VACUOUS", (art.verdict, art.reason)
    assert art.guards["COMPARISONS-PERFORMED"]["result"] == "not-evaluated"
    block = art.engine_gap_ledger
    assert block["stale"] == ["EG-1"]
    assert block["field_plane_ran"] is False
    assert block["stale_label"] == "stale: not evaluated (field plane did not run)"
    assert [i["why"] for i in block["invalidations"]] == [
        "stale: not evaluated (field plane did not run)"]


def test_stale_entry_on_a_live_plane_is_labelled_plain_stale(monkeypatch, tmp_path):
    art, _d = drive(
        monkeypatch, tmp_path, gather=lossy_gather(
            monkeypatch, source_value={"en": "x"}, target_value={"en": "x"}),
        source={IN_CLASS: {G_IN}}, before={}, after={IN_CLASS: {G_IN}},
        ledger_entries=(_entry(),), issue_checker=_open_issue,
        force_other_guards=True)
    assert art.verdict == "ALLOWLIST_INVALID" and art.exit_code == 8
    assert [i["why"] for i in art.engine_gap_ledger["invalidations"]] == [
        "stale: matched zero measured losses"]
    assert "field_plane_ran" not in art.engine_gap_ledger


def test_signature_refused_entry_is_whole_run_invalid_but_every_guard_is_published(
        monkeypatch, tmp_path):
    """P2(c), KEPT and DOCUMENTED: a signature-refused entry (R5 'entry is
    refused', R6 fail-closed) makes the whole run ALLOWLIST_INVALID. The artifact
    must still carry every guard's result so the underlying loss stays visible."""
    drop = SimpleNamespace(owner_kind="PartOfSpeech", owner_guid=G_IN, owner_label="o",
                           field_name="Name", item_name=None, item_guid=None,
                           reason="skipped, see issue #123 for the TODO")
    art, _d = drive(
        monkeypatch, tmp_path, gather=lossy_gather(monkeypatch), drops=(drop,),
        source={IN_CLASS: {G_IN}}, before={}, after={IN_CLASS: {G_IN}},
        ledger_entries=(_entry(),), issue_checker=_open_issue,
        force_other_guards=True)
    assert art.verdict == "ALLOWLIST_INVALID" and art.exit_code == 8
    block = art.engine_gap_ledger
    assert block["refusals"] and block["consumed"] == {}
    assert any(i["why"].startswith("refused") for i in block["invalidations"])
    # the underlying loss is NOT hidden: TOTAL-ACCOUNTING fails and every guard
    # ran and is on the artifact
    assert art.guards["TOTAL-ACCOUNTING"]["result"] == "fail"
    assert len(art.guards) == 15
    assert art.accounting["counts"][compare.BUCKET_UNACCOUNTED] == 1
    assert any(f.get("field") == LOSS_FIELD for f in art.findings)


def test_invalidations_label_unit():
    m = L.LedgerMatcher(entries=(_entry(),), project=PROJ)
    assert m.invalidations()[0]["why"] == "stale: matched zero measured losses"
    assert m.invalidations(field_plane_ran=False)[0]["why"] == (
        "stale: not evaluated (field plane did not run)")
    assert "field_plane_ran" not in m.as_dict()
    assert m.as_dict(field_plane_ran=False)["field_plane_ran"] is False


# ===========================================================================
# CYCLE 20: unlisted classes -- up-front check and the reconcile backstop
# ===========================================================================

import json                                                  # noqa: E402

CORPUS = CONTRACTS / "class-presence-corpus.json"


def _mini_classes():
    doc = json.loads(CORPUS.read_text(encoding="utf-8"))
    return {c: n for c, n in doc["per_project"][PROJ]["instances"].items() if n > 0}


def test_mini_real_65_class_source_runs_with_every_out_class_listed(
        monkeypatch, tmp_path):
    mini = _mini_classes()
    assert len(mini) == 65
    floor = C.load_coverage_floor(CONTRACTS / sweep.COVERAGE_FLOOR_NAME)
    out_classes = sorted(c for c in mini if c not in floor.in_scope_classes)
    assert out_classes and "CmCell" in out_classes
    # one object per class; in-scope classes get an identity too but are fed
    # to a fake gather that only enumerates PartOfSpeech, so reconcile them
    # as absent-from-target is not wanted: keep only OUT classes + one in-scope.
    source = {IN_CLASS: {G_IN}}
    for i, c in enumerate(out_classes):
        source[c] = {"00000000-0000-4000-8000-%012d" % i}
    art, driver = drive(
        monkeypatch, tmp_path, source=source, before={}, after=dict(source),
        presence=mini)
    assert not any("HarnessError" in e.get("error", "") for e in art.errors)
    # T074(e): the outcome itself, not only the absence of one error kind.
    assert art.status in ("passed", "failed") and art.verdict
    from debug.fullsweep.verdict import exit_code_for as _ec
    assert art.exit_code == _ec(art.verdict)
    assert art.accounting["counts"][compare.BUCKET_OUT_OF_SCOPE] == len(out_classes)
    assert driver.scan_calls and driver.scan_calls[0]["projects"] == [PROJ]
    assert driver.scan_calls[0]["classes"] is None


def test_upfront_check_names_every_unlisted_class_before_any_write(
        monkeypatch, tmp_path):
    with pytest.raises(HarnessError) as ei:
        drive(monkeypatch, tmp_path,
              source={IN_CLASS: {G_IN}}, before={}, after={IN_CLASS: {G_IN}},
              presence={IN_CLASS: 1, "ZzUnlistedOne": 7, "ZzUnlistedTwo": 3})
    msg = str(ei.value)
    assert "ZzUnlistedOne (7)" in msg and "ZzUnlistedTwo (3)" in msg
    assert msg.count("[R7]") == 1
    # no restore and no transfer ran: nothing touched the target
    assert _drive_driver[0].writes == []
    # the error landed in an artifact rather than escaping with none
    arts = list((tmp_path / "artifacts").rglob("*.json"))
    assert arts, "the error must land in an artifact"
    doc = json.loads(arts[0].read_text(encoding="utf-8"))
    assert doc["status"] == "failed"
    assert "ZzUnlistedOne (7)" in doc["reason"] and "ZzUnlistedTwo (3)" in doc["reason"]
    assert doc["errors"] and doc["errors"][0]["phase"] == "setup"


def test_reconcile_backstop_collects_all_unlisted_then_raises_once():
    floor = C.load_coverage_floor(CONTRACTS / sweep.COVERAGE_FLOOR_NAME)
    pred = sweep.out_of_scope_predicate(floor)
    assert pred("ZzA", "1") and pred("ZzB", "2") and pred("ZzA", "3")  # no raise yet
    assert pred.unlisted == {"ZzA": 2, "ZzB": 1}
    with pytest.raises(HarnessError) as ei:
        pred.check()
    assert "ZzA (2)" in str(ei.value) and "ZzB (1)" in str(ei.value)
    sweep.out_of_scope_predicate(floor).check()          # clean predicate: no raise


def test_unlisted_source_classes_pure():
    floor = C.load_coverage_floor(CONTRACTS / sweep.COVERAGE_FLOOR_NAME)
    got = sweep.unlisted_source_classes(
        floor, {IN_CLASS: 5, OUT_CLASS: 2, "ZzX": 4, "ZzAbsent": 0})
    assert got == {"ZzX": 4}


# ===========================================================================
# T074: artifact observability + cycle-20 QC P2s
# ===========================================================================

def test_t074_mini_driver_run_records_verdict_and_out_split(monkeypatch, tmp_path):
    """(e) + (a): the Mini-65 run asserts the outcome, not only no HarnessError,
    and the artifact publishes the per-class OUT split."""
    mini = _mini_classes()
    floor = C.load_coverage_floor(CONTRACTS / sweep.COVERAGE_FLOOR_NAME)
    out_classes = sorted(c for c in mini if c not in floor.in_scope_classes)
    source = {IN_CLASS: {G_IN}}
    for i, c in enumerate(out_classes):
        source[c] = {"00000000-0000-4000-8000-%012d" % i}
    # half the OUT classes present in the target, half absent
    present = set(out_classes[::2])
    after = {IN_CLASS: {G_IN}, **{c: source[c] for c in present}}
    art, _d = drive(monkeypatch, tmp_path, source=source, before={}, after=after,
                    presence=mini)
    assert art.status in ("passed", "failed") and art.verdict
    from debug.fullsweep.verdict import exit_code_for as _ec
    assert art.exit_code == _ec(art.verdict)
    split = art.accounting["out_of_scope"]
    assert sorted(split) == out_classes
    for c, row in split.items():
        assert row["count"] == 1
        assert row["present_in_target"] == (1 if c in present else 0)
        assert row["absent_from_target"] == (0 if c in present else 1)
        assert row["floor_list"].startswith("floor list: ")
        assert row["reason"], "every OUT class carries its floor reason"
    assert sum(r["count"] for r in split.values()) == len(out_classes)


def test_t074_out_split_is_empty_without_out_objects():
    acc = compare.ObjectAccounting(project="p")
    acc.assign("A", "1", compare.BUCKET_TRANSFERRED)
    assert acc.as_dict()["out_of_scope"] == {}


def test_t074_unlisted_failure_sets_verdict_and_exit_code(monkeypatch, tmp_path):
    """(d)"""
    from debug.fullsweep.verdict import exit_code_for
    with pytest.raises(HarnessError):
        drive(monkeypatch, tmp_path, source={IN_CLASS: {G_IN}}, before={},
              after={IN_CLASS: {G_IN}}, presence={IN_CLASS: 1, "ZzUnlisted": 2})
    arts = list((tmp_path / "artifacts").rglob("*.json"))
    doc = json.loads(arts[0].read_text(encoding="utf-8"))
    assert doc["verdict"] == "HARNESS_ERROR"
    assert doc["exit_code"] == exit_code_for("HARNESS_ERROR")


def test_t074_failure_reason_names_the_actual_cause():
    """(c)"""
    ok = SimpleNamespace(passed=True, harness_error="")
    bad = SimpleNamespace(passed=False, harness_error="")
    herr = SimpleNamespace(passed=False, harness_error="boom")
    assert sweep.failure_reason(ok, [1, 2]) == "2 unresolved finding(s) (see .findings)"
    assert sweep.failure_reason(bad, []) == "idempotency divergence"
    r = sweep.failure_reason(bad, [1])
    assert "1 unresolved finding(s)" in r and "idempotency divergence" in r
    assert sweep.failure_reason(herr, [1]) == "boom"
    assert "idempotency" not in sweep.failure_reason(ok, [1])


def test_t074_unseeded_ledger_key_is_published_not_omitted():
    """(b) -- through the real comparator's block, with no ledger attached."""
    from debug.fullsweep.census import LEDGER_UNSEEDED
    cmp_ = FP.FieldPlaneComparator.__new__(FP.FieldPlaneComparator)
    cmp_.ledger = None
    cmp_.field_counters = lambda: {"LexEntry": {"Name": {
        "performed": 1, "findings": 1, "refused": 0}}}
    blk = FP.FieldPlaneComparator.field_loss_block(cmp_)
    assert blk["lost_ledger_eligible_by_field"] == LEDGER_UNSEEDED
    assert blk["lost_by_field"] == {"LexEntry": ["Name"]}


def test_t074_unlisted_path_process_exit_matches_artifact(monkeypatch, tmp_path):
    """QC P1: the single-project command returns HARNESS_ERROR's exit code
    when run_one_project raises HarnessError, instead of a traceback (exit 1)."""
    from debug.fullsweep.verdict import exit_code_for
    driver = load_driver()
    def boom(*a, **k):
        raise HarnessError("[R7] unlisted")
    monkeypatch.setattr(driver, "run_one_project", boom)
    monkeypatch.setattr(driver, "enumerate_corpus", lambda root: ["S"])
    monkeypatch.setattr(driver, "freeze_source_manifest", lambda c: ("S",))
    monkeypatch.setattr(driver, "_preflight_gate", lambda a: (None, {}))
    monkeypatch.setattr(driver, "_pinned_baseline_from_args", lambda a: None)
    args = SimpleNamespace(
        source="S", target="Target", allowlist=None, intent="gate",
        exclude_categories=[], diagnostic_level="normal", projects_root=None,
        artifacts_dir=str(tmp_path), contracts_dir=str(CONTRACTS),
        ws_mapping_mode=None, plane1_census=None, max_objects_per_class=None)
    assert driver._cmd_project(args) == exit_code_for("HARNESS_ERROR")


def test_t074_out_split_reason_covers_template_furniture_list():
    """Integration of T073 + T074: a class on the fourth OUT list
    (``excluded_template_furniture_natural_key``) gets its floor reason in the
    ``out_of_scope`` split, not an empty string."""
    floor = C.load_coverage_floor(CONTRACTS / C.COVERAGE_FLOOR_NAME)
    assert floor.template_furniture, "shipped floor carries the T073 list"
    block = {"out_of_scope": {c: {"count": 1} for c in floor.template_furniture}}
    block["out_of_scope"][OUT_CLASS] = {"count": 1}
    sweep.annotate_out_of_scope_reasons(block, floor)
    for cls, row in floor.template_furniture.items():
        assert row.reason
        assert block["out_of_scope"][cls]["reason"] == row.reason
    assert block["out_of_scope"][OUT_CLASS]["reason"] == \
        floor.excluded_present_unmeasured[OUT_CLASS]
