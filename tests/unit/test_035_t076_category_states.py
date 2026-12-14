"""Feature 035 -- T076: CATEGORY-COVERAGE's distinct counted states (FR-136).

Owner ruling 2026-12-14: the guard PASSES when the only enabled-but-unmeasured
categories are in one of three counted states, and only NEVER-ATTEMPTED fails:

  (a) covered_via_parent         -- categoryless reason
                                    ``phase0-surface-category-not-in-full-run-dispatch``
  (b) declared_no_object         -- categoryless reason ``no-lcm-object-created``
                                    or ``configuration-artifact-not-an-lcm-object``
  (c) source_empty_corroborated  -- every mapped class has an ``absent-or-null``
                                    FR-098 record with an independent count of 0

None of the three is an exclusion (FR-137 mode (1) is untouched). Also covers the
T074-QC ride-along: ``compare.assert_object_plane_only`` walks nested keys.

NO FLEx project and NO LCM.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_ROOT), str(_ROOT / "tests" / "integration")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from debug.fullsweep import compare, guards  # noqa: E402
from debug.fullsweep.coverage import load_class_category_map  # noqa: E402

#: Transcribed state names (FR-176: independent literals, not imported).
A, B, C, NEVER = ("covered_via_parent", "declared_no_object",
                  "source_empty_corroborated", "never_attempted")

DECL = {
    "classes_by_category": {
        "pos": ["PartOfSpeech"],
        "strata": ["MoStratum"],
        "phonological_rules": ["PhRegularRule", "PhMetathesisRule"],
        "stems": ["LexEntry"],
        "entry": [], "custom_fields": [], "writing_systems_check": [],
    },
    "categories_without_in_scope_class": [
        {"category": "entry", "reason": "phase0-surface-category-not-in-full-run-dispatch",
         "detail": "LexEntry is created under AFFIXES / STEMS"},
        {"category": "custom_fields", "reason": "no-lcm-object-created", "detail": "d"},
        {"category": "writing_systems_check",
         "reason": "configuration-artifact-not-an-lcm-object", "detail": "d"},
    ],
}


def _absent(cls, count=0):
    return {"class": cls, "outcome": "absent-or-null", "corroborating_count": count}


def _run(enabled, measured, *, decl=DECL, empties=(), excluded=()):
    return guards.guard_category_coverage(guards.RunContext(
        project="T076", enabled_categories=list(enabled),
        measured_categories=list(measured), excluded_categories=list(excluded),
        category_declarations=decl,
        empty_measurements=None if empties is None else list(empties)))


def _states(res):
    return {s: [r["category"] for r in v]
            for s, v in res.evidence["category_states"].items()}


# -- (a) ---------------------------------------------------------------------

def test_covered_via_parent_is_its_own_counted_state_and_passes():
    res = _run(["pos", "entry"], ["pos"])
    assert res.result == "pass"
    assert _states(res)[A] == ["entry"]
    assert res.evidence["category_state_counts"][A] == 1
    assert res.evidence["never_attempted"] == []
    assert res.evidence["excluded"] == []          # NOT recorded as excluded


# -- (b) ---------------------------------------------------------------------

def test_declared_no_object_is_counted_and_names_what_stays_uncompared():
    res = _run(["pos", "custom_fields", "writing_systems_check"], ["pos"])
    assert res.result == "pass"
    assert _states(res)[B] == ["custom_fields", "writing_systems_check"]
    rec = res.evidence["category_states"][B][0]
    joined = " ".join(rec["uncompared"])
    assert "custom-field definitions" in joined
    assert "writing-system configuration" in joined
    assert "custom-field definitions" in res.message
    assert "writing-system configuration" in res.message


# -- (c) ---------------------------------------------------------------------

def test_source_empty_corroborated_is_counted_and_disclaims_fidelity():
    res = _run(["pos", "strata", "phonological_rules"], ["pos"],
               empties=[_absent("MoStratum"), _absent("PhRegularRule"),
                        _absent("PhMetathesisRule")])
    assert res.result == "pass"
    assert _states(res)[C] == ["phonological_rules", "strata"]
    assert res.evidence["fidelity_not_demonstrated_for"] == ["phonological_rules", "strata"]
    for rec in res.evidence["category_states"][C]:
        assert rec["fidelity_demonstrated"] is False
        assert "does NOT demonstrate" in rec["caveat"]
    assert "does NOT demonstrate" in res.message


def test_source_empty_needs_every_mapped_class_absent():
    # one of the two rule classes is not recorded empty -> source may hold it
    res = _run(["phonological_rules"], [], empties=[_absent("PhRegularRule")])
    assert res.result == "fail"
    assert _states(res)[NEVER] == ["phonological_rules"]


@pytest.mark.parametrize("record", [
    _absent("MoStratum", count=None),          # uncorroborated
    _absent("MoStratum", count=3),             # scan disagrees
    {"class": "MoStratum", "outcome": "present-but-empty", "corroborating_count": 0},
])
def test_source_empty_requires_corroborated_absent_or_null(record):
    res = _run(["strata"], [], empties=[record])
    assert res.result == "fail"
    assert _states(res)[NEVER] == ["strata"]


def test_without_empty_measurements_nothing_reaches_source_empty():
    res = _run(["strata"], [], empties=None)
    assert res.result == "fail"
    assert _states(res)[NEVER] == ["strata"]


# -- never-attempted ---------------------------------------------------------

def test_dispatched_category_with_source_objects_and_zero_comparisons_fails():
    # ``stems`` maps LexEntry, the source has LexEntry (no empty record), and
    # nothing was compared: neither (a), (b) nor (c) can claim it.
    res = _run(["pos", "stems", "entry"], ["pos"])
    assert res.result == "fail"
    assert _states(res)[NEVER] == ["stems"]
    assert _states(res)[A] == ["entry"]
    assert guards.GUARD_FAILURE_VERDICT["CATEGORY-COVERAGE"] == "COVERAGE_REDUCED"
    assert "never attempted" in res.message


def test_no_declarations_fails_closed():
    res = _run(["pos", "entry"], ["pos"], decl=None)
    assert res.result == "fail"
    assert _states(res)[NEVER] == ["entry"]
    assert res.evidence["category_declarations_supplied"] is False


def test_unknown_categoryless_reason_is_never_attempted():
    decl = {"classes_by_category": {},
            "categories_without_in_scope_class": [
                {"category": "x", "reason": "some-new-reason"}]}
    res = _run(["x"], [], decl=decl)
    assert res.result == "fail"
    assert _states(res)[NEVER] == ["x"]


def test_exclusion_still_fails_fr137_even_with_every_state_satisfied():
    res = _run(["pos", "entry"], ["pos"],
               excluded=[{"category": "stems", "reason": "operator"}])
    assert res.result == "fail"
    assert "FR-137" in res.message
    # an excluded category is not double-counted into a state
    assert "stems" not in sum(_states(res).values(), [])


def test_every_enabled_non_excluded_category_lands_in_exactly_one_state():
    res = _run(["pos", "entry", "custom_fields", "strata", "stems"], ["pos"],
               empties=[_absent("MoStratum")])
    flat = sum(_states(res).values(), [])
    assert sorted(flat) == sorted(["pos", "entry", "custom_fields", "strata", "stems"])
    assert len(flat) == len(set(flat))


# -- the real tracked map, the Ejagham Mini shape (T075's 12) ----------------

def test_tracked_map_classifies_t075s_twelve_as_four_four_four():
    cmap = load_class_category_map()
    decl = {
        "classes_by_category": {c: list(cmap.classes_for(c)) for c in cmap.category_vocabulary},
        "categories_without_in_scope_class": [
            g.as_dict() for g in cmap.categories_without_in_scope_class],
    }
    twelve_a = ["allomorph", "entry", "msa", "sense"]
    twelve_b = ["custom_fields", "exception_features", "pos_inflectable_feats",
                "writing_systems_check"]
    twelve_c = ["inflection_classes", "phonological_rules", "stem_names", "strata"]
    enabled = list(cmap.category_vocabulary)
    measured = sorted(set(enabled) - set(twelve_a + twelve_b + twelve_c))
    empties = [_absent(cls) for c in twelve_c for cls in cmap.classes_for(c)]
    res = _run(enabled, measured, decl=decl, empties=empties)
    assert res.result == "pass", res.message
    counts = res.evidence["category_state_counts"]
    assert (counts[A], counts[B], counts[C], counts[NEVER]) == (4, 4, 4, 0)
    assert _states(res)[A] == twelve_a
    assert _states(res)[B] == twelve_b
    assert _states(res)[C] == twelve_c


def test_negative_control_for_category_coverage_still_fails():
    ctx = guards._seeded_context("CATEGORY-COVERAGE")
    assert guards.guard_category_coverage(ctx).result == "fail"


# -- ride-along: FR-093 at every depth ---------------------------------------

def test_field_plane_key_nested_one_level_down_is_refused():
    block = {"out_of_scope": {"CmPerson": {"findings": []}}}
    with pytest.raises(Exception, match=r"FR-093.*out_of_scope\.CmPerson\.findings"):
        compare.assert_object_plane_only(block)


def test_field_plane_key_nested_in_a_list_is_refused():
    with pytest.raises(Exception, match="FR-093"):
        compare.assert_object_plane_only({"rows": [{"ok": 1}, {"link_findings": []}]})


def test_nested_object_plane_block_without_intruders_passes():
    compare.assert_object_plane_only(
        {"counts": {"transferred": 3}, "out_of_scope": {"CmPerson": {"reason": "r"}}})


# -- the driver deposits the declarations the guard reads ---------------------

def test_driver_deposits_category_declarations_into_the_guard_context(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from debug import run_fullcopy_sweep as sweep
    from debug.fullsweep import fieldplane as FP

    d = tmp_path / "Src"
    d.mkdir()
    (d / "Src.fwdata").write_text("<languageproject>\n</languageproject>\n", encoding="utf-8")
    monkeypatch.setattr(sweep, "record_field_plane", lambda artifact, **kw: None)
    side = FP.FieldPlaneSide(project="Src", template_furniture={})
    cmp_ = SimpleNamespace(
        class_category_map=load_class_category_map(),
        class_counters=lambda: ({}, {}), comparisons_block=lambda: {},
        field_loss_block=lambda: {}, findings_by_class=lambda: {},
        link_findings=lambda: [], value_findings=lambda: [],
        source_side=side, target_side=side)
    measured: dict = {}
    sweep.record_plane_2_measurements(
        SimpleNamespace(errors=[], project="Src", findings=[]), cmp_,
        measured=measured, source_inventory={},
        contracts_dir=_ROOT / "specs" / "035-fullsweep-fidelity" / "contracts",
        projects_root=str(tmp_path), source_name="Src")
    decl = measured["category_declarations"]
    assert decl["classes_by_category"]["strata"] == ["MoStratum"]
    assert {g["category"] for g in decl["categories_without_in_scope_class"]} >= {
        "entry", "custom_fields", "writing_systems_check"}
    ctx = sweep.build_run_context("Src", measured)
    assert ctx.category_declarations is decl
