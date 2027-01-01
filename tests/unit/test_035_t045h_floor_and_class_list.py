"""Feature 035 -- T045h(+T069): the floor, the exclusion field, and the class
list, cross-checked through ``census.derive_class_list()``.

Hermetic: no FLEx project, no LCM. CP-1 (inventory == floor), CP-4 (floor and
additions ledger disjoint) and the required-class count are exercised through
the real derivation, which no earlier unit test did.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
for _p in (_ROOT, _ROOT / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from debug.fullsweep import coverage as C  # noqa: E402
from gramtrans.Lib import census  # noqa: E402

FLOOR_JSON = (_ROOT / "specs" / "035-fullsweep-fidelity" / "contracts"
              / C.COVERAGE_FLOOR_NAME)

# T073 (2026-12-09): CmPerson and CmDomainQ left this set -- they moved from
# in_scope_classes to excluded_template_furniture_natural_key (cycle24-domain.md),
# so the T045h in-set is 9 classes, not 11.
IN_SET = {
    "PhCode", "CmTranslation", "MoAffixProcess", "FsComplexValue",
    "PhIterationContext", "PhPhonRuleFeat",
    "MoCopyFromInput", "MoInsertPhones", "PhVariable",
}

# Cycle 20: the 45 present classes that were on no floor list (byte scan of 197
# projects). All are excluded_present_unmeasured; none is in_scope.
CYCLE20_UNLISTED = frozenset({
    "ChkRef", "ChkRendering", "CmCell", "CmFilter",
    "CmIndirectAnnotation", "CmMediaURI", "CmOverlay", "CmResource", "CmRow",
    "ConstChartClauseMarker", "ConstChartMovedTextMarker", "ConstChartRow",
    "ConstChartTag", "ConstChartWordGroup", "DsConstChart", "DsDiscourseData",
    "FsFeatureSystem", "LangProject", "LexDb", "MoMorphData",
    "PhPhonData", "PhPhonemeSet", "PubDivision", "PubHeader", "PubPageLayout",
    "RnGenericRec", "RnResearchNbk", "RnRoledPartic", "ScrBook",
    "ScrBookAnnotations", "ScrBookRef", "ScrCheckRun", "ScrDraft",
    "ScrImportP6Project", "ScrImportSFFiles", "ScrImportSet", "ScrMarkerMapping",
    "ScrRefSystem", "ScrScriptureNote", "ScrSection", "Scripture",
})
assert len(CYCLE20_UNLISTED) == 41  # #310/#311/#312: VirtualOrdering/StStyle/CmBaseAnnotation promoted out

CORPUS_JSON = FLOOR_JSON.parent / "class-presence-corpus.json"


@pytest.fixture
def doc():
    return json.loads(FLOOR_JSON.read_text(encoding="utf-8"))


def _write(tmp_path, doc) -> Path:
    p = tmp_path / C.COVERAGE_FLOOR_NAME
    p.write_text(json.dumps(doc), encoding="utf-8")
    return p


# ---- derive_class_list: CP-1, CP-4 and the count -------------------------


def test_derive_class_list_measures_exactly_82_required_classes():
    """T073: 80 -> 78 (CmPerson/CmDomainQ out); #309: 78 -> 79 (FsOpenFeature
    in); #310: 79 -> 80 (VirtualOrdering in); #311: 80 -> 81 (StStyle in);
    #312: 81 -> 82 (CmBaseAnnotation in, kind-scoped)."""
    cl = census.derive_class_list()
    assert cl.derivation_check["result"] == "match"       # CP-1
    assert len(cl.required_classes) == 82
    assert census.REQUIRED_CLASS_COUNT == 82
    assert cl.kind_scoped == (("CmBaseAnnotation", "annotation_kind"),)
    # 69 original floor classes + 9 T045h classes still in scope + 0 additions
    # + FsOpenFeature (#309) + VirtualOrdering (#310) + StStyle (#311)
    # + CmBaseAnnotation (#312, kind-scoped).
    assert len(cl.required_classes) == 69 + len(IN_SET) + len(census.CENSUS_ADDITIONS) + 4
    # Row count = required + the two abstract excluded_not_measurable rows.
    assert cl.required_class_count == 84
    # The two moved classes get no census row at all (advisory inventory only).
    assert not ({"CmPerson", "CmDomainQ"} & set(cl.classes))


def test_the_additions_ledger_is_empty_and_every_in_class_is_on_the_floor():
    assert census.CENSUS_ADDITIONS == ()
    cl = census.derive_class_list()
    assert IN_SET <= set(cl.required_classes)
    for name in IN_SET:
        assert cl.entry_for(name).in_class_list_via == "coverage_floor"


def test_cp4_a_floor_class_also_in_the_ledger_raises():
    with pytest.raises(census.CoverageIncomplete, match="CP-4"):
        census.derive_class_list(additions=({"class": "PhCode"},))


def test_cp1_a_floor_class_missing_from_the_inventory_raises(tmp_path):
    for rel in (census.INVENTORY_DOCUMENT, census.COVERAGE_FLOOR_DOCUMENT):
        dest = tmp_path / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text((_ROOT / rel).read_text(encoding="utf-8"), encoding="utf-8")
    inv = tmp_path / census.INVENTORY_DOCUMENT
    inv.write_text(
        "\n".join(line for line in inv.read_text(encoding="utf-8").splitlines()
                  if not line.startswith("| PhCode |")), encoding="utf-8")
    with pytest.raises(census.CoverageIncomplete, match="PhCode"):
        census.derive_class_list(tmp_path)


def test_no_owned_out_class_leaks_into_the_census_roster():
    cl = census.derive_class_list()
    floor = C.load_coverage_floor()
    assert not (set(floor.excluded_present_unmeasured) & set(cl.classes))


# ---- the new exclusion field ---------------------------------------------


def test_shipped_floor_in_set_and_out_set():
    floor = C.load_coverage_floor()
    assert IN_SET <= set(floor.in_scope_classes)
    # T073: 80 -> 78. CmDomainQ/CmPerson are now on the fourth list instead.
    # #309/#310/#311 promoted FsOpenFeature/VirtualOrdering/StStyle to 81;
    # #312 promoted CmBaseAnnotation kind-scoped to 82.
    assert len(floor.in_scope_classes) == 82
    assert set(floor.kind_scoped) == {"CmBaseAnnotation"}
    assert floor.kind_scoped["CmBaseAnnotation"].measure == "annotation_kind"
    assert "CmDomainQ" not in floor.in_scope_classes
    assert set(floor.template_furniture) == {"CmDomainQ", "CmPerson"}
    out = floor.excluded_present_unmeasured
    assert len(out) == 34 + len(CYCLE20_UNLISTED) == 75
    assert CYCLE20_UNLISTED <= set(out)                 # pinned to the class set
    assert not (CYCLE20_UNLISTED & set(floor.in_scope_classes))
    assert all(reason.strip() for reason in out.values())
    for name in ("CmAgentEvaluation", "CmPossibilityList", "Note", "MoInsertNC",
                 "FsAbstractStructure", "PhContextOrVar", "Publication"):
        assert name in out
    assert "CmDomainQ" not in out


def test_the_four_lists_are_pairwise_disjoint():
    """T073: the template-furniture list is the fourth; one class, one list."""
    floor = C.load_coverage_floor()
    lists = [set(floor.in_scope_classes), set(floor.excluded_not_measurable),
             set(floor.excluded_present_unmeasured), set(floor.template_furniture)]
    for i in range(len(lists)):
        for j in range(i + 1, len(lists)):
            assert not (lists[i] & lists[j]), (i, j)


def test_as_dict_round_trips_the_new_field(tmp_path):
    floor = C.load_coverage_floor()
    again = C.load_coverage_floor(_write(tmp_path, floor.as_dict()))
    assert dict(again.excluded_present_unmeasured) == dict(floor.excluded_present_unmeasured)
    assert again.in_scope_classes == tuple(floor.in_scope_classes)


def test_new_key_is_not_silently_dropped(tmp_path, doc):
    doc["excluded_present_unmeasured"].append({"class": "ZzTest", "reason": "x"})
    floor = C.load_coverage_floor(_write(tmp_path, doc))
    assert "ZzTest" in floor.excluded_present_unmeasured


def test_exclusion_without_reason_raises(tmp_path, doc):
    doc["excluded_present_unmeasured"][0]["reason"] = "  "
    with pytest.raises(C.CoverageFloorError, match="no recorded reason"):
        C.load_coverage_floor(_write(tmp_path, doc))


@pytest.mark.parametrize("other", ["in_scope_classes", "excluded_not_measurable"])
def test_overlap_with_floor_or_abstract_list_raises(tmp_path, doc, other):
    victim = doc["excluded_present_unmeasured"][0]["class"]
    if other == "in_scope_classes":
        doc[other].append(victim)
    else:
        doc[other].append({"class": victim, "reason": "abstract"})
    with pytest.raises(C.CoverageFloorError, match="BOTH"):
        C.load_coverage_floor(_write(tmp_path, doc))


def test_duplicate_exclusion_raises(tmp_path, doc):
    doc["excluded_present_unmeasured"].append(dict(doc["excluded_present_unmeasured"][0]))
    with pytest.raises(C.CoverageFloorError, match="more than once"):
        C.load_coverage_floor(_write(tmp_path, doc))


def test_present_unmeasured_class_is_reported_and_never_clean():
    floor = C.load_coverage_floor()
    survey = {c: 1 for c in floor.in_scope_classes if c not in floor.known_absent_names}
    survey["Note"] = 5
    rpt = C.classify_coverage(floor, survey=survey)
    assert [x["class"] for x in rpt.present_unmeasured] == ["Note"]
    assert rpt.present_unmeasured[0]["status"] == C.STATUS_PRESENT_UNMEASURED
    assert rpt.present_unmeasured[0]["source_instances"] == 5
    assert not rpt.contradictions          # subtracted at add-or-record
    assert rpt.reports_clean is False
    assert rpt.as_dict()["present_unmeasured"][0]["class"] == "Note"


def test_unlisted_present_class_is_still_an_add_or_record_contradiction():
    floor = C.load_coverage_floor()
    survey = {c: 1 for c in floor.in_scope_classes if c not in floor.known_absent_names}
    survey["ZzUnknown"] = 3
    rpt = C.classify_coverage(floor, survey=survey)
    assert [c["class"] for c in rpt.contradictions] == ["ZzUnknown"]
    assert not rpt.present_unmeasured


# ---- R7 markers ----------------------------------------------------------


def test_r7_claim_wording_and_unreadable_classes_are_not_clean():
    """RE-PINNED (T045i), the wording asserts EXACTLY as before. They still hold
    because this survey measured nothing (``survey=None``) and no comparison was
    performed: the claim is now per class and 'compared' needs comparisons
    PERFORMED this run (see test_035_t045i_field_reader.py for the positive
    side). The dispatch half was dropped: ``field_dispatch`` is retired from the
    census path and the class-agnostic reader has no 'unreachable' class, so
    'every IN class is dispatchable or unreachable' no longer says anything."""
    floor = C.load_coverage_floor()
    d = C.classify_coverage(floor, survey=None).as_dict()
    assert d["coverage_claim"] == "listed, not compared"
    assert d["field_loss"] == "not measured"
    assert {r["coverage_claim"] for r in d["per_class"]} == {"listed, not compared"}
    rpt = C.classify_coverage(
        floor, survey={c: 1 for c in floor.in_scope_classes},
        comparisons={c: 0 for c in floor.in_scope_classes})
    for name in IN_SET:
        row = next(r for r in rpt.classes if r.class_name == name)
        assert row.status == C.STATUS_NOT_EVALUATED


def test_r7_classes_with_no_comparisons_this_run_are_unmeasured():
    """RE-PINNED (T045i). Was ``..._no_reader_classes_are_unreachable_and_
    unmeasured`` and asserted PhCode/CmTranslation were unreachable through the
    old accessor table. That premise is retired: the class-agnostic reader
    reaches them. What stays true, and is what this now pins, is that a class
    with ZERO comparisons performed this run (an empty ``comparisons`` mapping
    means "measured, none performed") reads "not evaluated" and "listed, not
    compared" -- measurement performed, not reader capability, earns
    "compared". The exact-equality asserts below are unchanged.
    """
    floor = C.load_coverage_floor()
    rpt = C.classify_coverage(
        floor, survey={c: 1 for c in floor.in_scope_classes
                       if c not in floor.known_absent_names},
        comparisons={})
    d = rpt.as_dict()
    assert d["coverage_claim"] == C.COVERAGE_CLAIM == "listed, not compared"
    assert d["field_loss"] == C.FIELD_LOSS_CLAIM == "not measured"
    for name in ("PhCode", "CmTranslation"):
        assert rpt.status_for(name) == C.STATUS_NOT_EVALUATED
    assert rpt.reports_clean is False


def test_status_for_excluded_present_unmeasured_class_never_raises():
    floor = C.load_coverage_floor()
    base = {c: 1 for c in floor.in_scope_classes if c not in floor.known_absent_names}
    present = C.classify_coverage(floor, survey=dict(base, Note=5))
    assert present.status_for("Note") == C.STATUS_PRESENT_UNMEASURED
    absent = C.classify_coverage(floor, survey=dict(base, Note=0))
    assert absent.status_for("Note") == C.STATUS_NOT_EVALUATED
    unknown = C.classify_coverage(floor, survey=dict(base))
    assert unknown.status_for("Note") == C.STATUS_NOT_EVALUATED
    with pytest.raises(C.CoverageFloorError):
        unknown.status_for("ZzNotAClass")


def test_out_reasons_for_moinsertnc_and_momodifyfrominput_state_the_measurement():
    floor = C.load_coverage_floor()
    for cls in ("MoInsertNC", "MoModifyFromInput"):
        reason = floor.excluded_present_unmeasured[cls]
        assert "rarely used" not in reason
        assert "_PROCESS_UNEXERCISED_CLASSES" in reason


# ---- cycle 20: every present class is on exactly one floor list ------------


def test_every_present_class_in_the_committed_corpus_is_on_exactly_one_floor_list():
    corpus = json.loads(CORPUS_JSON.read_text(encoding="utf-8"))
    floor = C.load_coverage_floor()
    lists = (set(floor.in_scope_classes), set(floor.excluded_present_unmeasured),
             set(floor.excluded_not_measurable),
             set(floor.template_furniture))     # T073: the fourth list
    present = {c for c, n in corpus["corpus"]["instances"].items() if n > 0}
    assert len(present) > 100
    bad = {c: [i for i, l in enumerate(lists) if c in l] for c in sorted(present)
           if sum(c in l for l in lists) != 1}
    assert not bad, "classes on zero or several floor lists: %r" % bad


def test_unmeasured_candidates_are_never_worded_as_furniture():
    # #312: CmBaseAnnotation was the last UNMEASURED CANDIDATE; it is now
    # promoted kind-scoped, so no excluded row may carry the wording and
    # the class must be in scope with its kind qualifier instead.
    floor = C.load_coverage_floor()
    assert "CmBaseAnnotation" in floor.in_scope_classes
    assert "CmBaseAnnotation" not in floor.excluded_present_unmeasured
    assert not any(r.startswith("UNMEASURED CANDIDATE")
                   for r in floor.excluded_present_unmeasured.values())
