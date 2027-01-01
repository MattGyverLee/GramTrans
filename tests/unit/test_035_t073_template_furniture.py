"""Feature 035 -- T073: template-furniture natural-key disposition (CmDomainQ, CmPerson).

Authority: specs/035-fullsweep-fidelity/reviews/cycle24-domain.md, option (a).
Hermetic: no FLEx project, no LCM. Every divergence kind is REPORTED, never read
as equal; a divergence is report-only (lowers ``reports_clean``, creates no
verdict path).
"""
from __future__ import annotations

import json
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
from debug.fullsweep import template_furniture as T  # noqa: E402
from gramtrans.Lib import census  # noqa: E402

CONTRACTS = _ROOT / "specs" / "035-fullsweep-fidelity" / "contracts"
FLOOR_JSON = CONTRACTS / C.COVERAGE_FLOOR_NAME

D1, D2, D3 = "domain-1", "domain-2", "domain-3"
STOCK = "5d543e4f-50d7-41fe-93a7-cf851c1d229e"


def q(text, ws="en", **extra):
    """One question: ``{field: {ws: text}}``."""
    out = {"Question": {ws: text}}
    out.update(extra)
    return out


def measure(src, tgt):
    return T.measure_domain_questions(src, tgt)


def kinds(res):
    return res.counts_by_kind


# ===========================================================================
# CmDomainQ: every divergence is reported, never silently equal
# ===========================================================================


def test_identical_is_measured_with_zero_items():
    side = {D1: [q("a"), q("b")], D2: [q("c")]}
    res = measure(side, {D1: [q("a"), q("b")], D2: [q("c")]})
    assert res.items == []
    assert res.comparisons == 2                      # measured, not skipped
    assert res.stats["domains_clean"] == 2
    d = res.as_dict()
    assert d["ran"] is True and d["authored_not_carried"] == 0 and d["counts_by_kind"] == {}


def test_pairing_is_by_domain_guid_never_by_question_guid():
    """The inputs carry no question GUID at all: two projects whose question
    GUIDs all differ (the cycle-18 measurement) still pair by owning domain."""
    res = measure({D1: [q("a")]}, {D1: [q("a")]})
    assert res.items == []


def test_authored_extra_question_is_reported():
    res = measure({D1: [q("a"), q("b"), q("authored")]}, {D1: [q("a"), q("b")]})
    assert kinds(res) == {T.KIND_EXTRA_QUESTION: 1}
    item = res.items[0]
    assert item["source_count"] == 3 and item["target_count"] == 2
    assert item["source_only_keys"] and not item["target_only_keys"]


def test_missing_question_is_reported_in_the_other_direction():
    res = measure({D1: [q("a")]}, {D1: [q("a"), q("b")]})
    assert kinds(res) == {T.KIND_MISSING_QUESTION: 1}


def test_changed_question_text_is_text_divergent():
    res = measure({D1: [q("a"), q("B-changed")]}, {D1: [q("a"), q("b")]})
    assert kinds(res) == {T.KIND_TEXT_DIVERGENT: 1}
    assert res.items[0]["source_only_keys"] and res.items[0]["target_only_keys"]


def test_reordered_same_multiset_is_order_divergent_not_authored():
    res = measure({D1: [q("a"), q("b"), q("c")]}, {D1: [q("c"), q("a"), q("b")]})
    assert kinds(res) == {T.KIND_ORDER_DIVERGENT: 1}
    # never merged into an authored-question count
    assert T.KIND_EXTRA_QUESTION not in kinds(res) and T.KIND_TEXT_DIVERGENT not in kinds(res)


def test_text_change_plus_reorder_is_text_divergent():
    res = measure({D1: [q("a"), q("b"), q("c")]}, {D1: [q("c"), q("a"), q("B-changed")]})
    assert kinds(res) == {T.KIND_TEXT_DIVERGENT: 1}


def test_duplicates_are_multisets():
    res = measure({D1: [q("a"), q("a"), q("b")]}, {D1: [q("a"), q("b"), q("b")]})
    assert kinds(res) == {T.KIND_TEXT_DIVERGENT: 1}
    again = measure({D1: [q("a"), q("a"), q("b")]}, {D1: [q("b"), q("a"), q("a")]})
    assert kinds(again) == {T.KIND_ORDER_DIVERGENT: 1}


def test_source_only_ws_is_reported_separately_and_not_a_text_divergence():
    """Mini has fr/es the en-only Target lacks. The shared (en) text is equal, so
    there is NO text divergence; the source-only alternatives are a separate item
    per ws, counted per question, and never read as equal."""
    src = {D1: [q("a", ws="en"), q("b", ws="en")]}
    src[D1][0]["Question"]["fr"] = "a-fr"
    src[D1][1]["Question"]["fr"] = "b-fr"
    src[D1][1]["Question"]["es"] = "b-es"
    res = measure(src, {D1: [q("a"), q("b")]})
    assert kinds(res) == {T.KIND_SOURCE_ONLY_WS: 2}
    assert T.KIND_TEXT_DIVERGENT not in kinds(res)
    assert res.source_only_ws_alternatives == {"es": 1, "fr": 2}
    assert res.stats["domains_clean"] == 0           # not clean: content not carried


def test_target_only_ws_is_not_reported_but_counted_in_stats():
    tgt = {D1: [q("a")]}
    tgt[D1][0]["Question"]["fr"] = "a-fr"
    res = measure({D1: [q("a")]}, tgt)
    assert res.items == []
    assert res.stats["target_only_ws_domain_fields"] == 1


def test_disjoint_ws_is_not_silently_equal():
    """Source has only fr, target only en: no shared ws, so the text comparison
    is vacuous. It must NOT read as equal: the source text is SOURCE_ONLY_WS."""
    res = measure({D1: [q("a", ws="fr")]}, {D1: [q("a", ws="en")]})
    assert kinds(res) == {T.KIND_SOURCE_ONLY_WS: 1}
    assert res.stats["vacuous_text_domain_fields"] == 1
    # QC cycle 24 P2-2: a vacuous domain is never counted clean.
    assert res.stats["domains_clean"] == 0


def test_normalisation_strip_nfc_no_casefold_empty_equals_absent():
    nfd = "é"       # e + combining acute
    nfc = "é"
    assert measure({D1: [q(" " + nfd + " ")]}, {D1: [q(nfc)]}).items == []
    assert kinds(measure({D1: [q("Hello")]}, {D1: [q("hello")]})) == {T.KIND_TEXT_DIVERGENT: 1}
    # empty text on a shared ws == absent on that question
    src = {D1: [q("a"), {"Question": {"en": "   "}}]}
    tgt = {D1: [q("a"), {"Question": {}}]}
    assert measure(src, tgt).items == []


def test_domain_on_one_side_only_is_reported_not_dropped():
    res = measure({D1: [q("a")], D2: [q("x"), q("y")]}, {D1: [q("a")], D3: [q("z")]})
    assert kinds(res) == {T.KIND_EXTRA_QUESTION: 1, T.KIND_MISSING_QUESTION: 1}
    by = {i["domain"]: i for i in res.items}
    assert by[D2]["domain_present_on"] == "source" and by[D2]["source_count"] == 2
    assert by[D3]["domain_present_on"] == "target"
    assert res.stats["domains_only_in_source"] == 1 and res.stats["domains_only_in_target"] == 1
    assert res.comparisons == 3


def test_a_domain_present_with_zero_questions_is_not_an_absent_domain():
    res = measure({D1: []}, {D1: []})
    assert res.items == [] and res.stats["domains_only_in_source"] == 0


def test_example_fields_are_compared_too():
    src = {D1: [q("a", ExampleWords={"en": "w1"})]}
    tgt = {D1: [q("a", ExampleWords={"en": "w2"})]}
    assert kinds(measure(src, tgt)) == {T.KIND_TEXT_DIVERGENT: 1}


def test_sample_is_bounded_and_the_full_list_is_kept():
    src = {"d%03d" % i: [q("a")] for i in range(40)}
    tgt = {"d%03d" % i: [q("b")] for i in range(40)}
    res = T.measure_domain_questions(src, tgt, sample_limit=5)
    d = res.as_dict()
    assert d["authored_not_carried"] == 40 and len(d["sample"]) == 5
    assert d["sample_truncated"] is True and len(res.items) == 40


# ===========================================================================
# CmPerson
# ===========================================================================


def person(name="Default User", ws="en"):
    return {"Name": {ws: name}}


def test_person_identical_is_measured_with_zero_items():
    res = T.measure_persons({STOCK: person()}, {STOCK: person()})
    assert res.items == [] and res.comparisons >= 1


def test_extra_person_is_reported():
    extra = "11111111-2222-3333-4444-555555555555"
    res = T.measure_persons({STOCK: person(), extra: person("Informant")}, {STOCK: person()})
    assert kinds(res) == {T.KIND_EXTRA_PERSON: 1}
    assert res.items[0]["person"] == extra


def test_person_name_change_is_reported():
    res = T.measure_persons({STOCK: person("Admin")}, {STOCK: person("Default User")})
    assert kinds(res) == {T.KIND_PERSON_NAME_CHANGED: 1}


def test_person_name_with_no_shared_ws_is_not_read_as_equal():
    res = T.measure_persons({STOCK: person("Admin", ws="fr")}, {STOCK: person("Admin", ws="en")})
    assert kinds(res) == {T.KIND_PERSON_NAME_CHANGED: 1}


def test_stock_target_person_missing_in_source_is_reported_but_other_target_surplus_is_not():
    other = "99999999-9999-9999-9999-999999999999"
    res = T.measure_persons({}, {STOCK: person(), other: person("Extra in target")})
    assert kinds(res) == {T.KIND_PERSON_MISSING_IN_SOURCE: 1}
    assert res.items[0]["person"] == STOCK
    assert res.stats["target_only_not_stock"] == 1       # information, not an item


def test_person_guids_compare_case_insensitively():
    res = T.measure_persons({STOCK.upper(): person()}, {STOCK: person()})
    assert res.items == []


# ===========================================================================
# measure_template_classes: a check that did not run is never a result
# ===========================================================================


def _side(inputs):
    return SimpleNamespace(template_furniture=inputs)


def test_measure_template_classes_runs_both_classes():
    ins = {"CmDomainQ": {D1: [q("a")]}, "CmPerson": {STOCK: person()}}
    out = T.measure_template_classes(["CmDomainQ", "CmPerson"], _side(ins), _side(ins))
    assert all(isinstance(v, T.TemplateResult) for v in out.values())


@pytest.mark.parametrize("src", [None, SimpleNamespace(),
                                 _side({"CmDomainQ": {"__error__": "boom"},
                                        "CmPerson": {STOCK: person()}})])
def test_a_check_that_could_not_run_maps_to_ran_false(src):
    ok = _side({"CmDomainQ": {D1: [q("a")]}, "CmPerson": {STOCK: person()}})
    out = T.measure_template_classes(["CmDomainQ"], src, ok)
    assert out["CmDomainQ"]["ran"] is False and out["CmDomainQ"]["error"]


# ===========================================================================
# The floor: loading, validation, one class one list
# ===========================================================================


@pytest.fixture
def doc():
    return json.loads(FLOOR_JSON.read_text(encoding="utf-8"))


def _write(tmp_path, d) -> Path:
    p = tmp_path / C.COVERAGE_FLOOR_NAME
    p.write_text(json.dumps(d), encoding="utf-8")
    return p


def test_shipped_floor_carries_the_template_list():
    floor = C.load_coverage_floor()
    assert len(floor.in_scope_classes) == 82
    tf = floor.template_furniture
    assert set(tf) == {"CmDomainQ", "CmPerson"}
    assert tf["CmDomainQ"].measure == "per_owner_ordered_natural_key"
    assert (tf["CmDomainQ"].owner_class, tf["CmDomainQ"].owning_field) == (
        "CmSemanticDomain", "Questions")
    assert tf["CmPerson"].measure == "guid_subset"
    assert "question GUIDs are minted per project" in tf["CmDomainQ"].reason
    assert "GUID-identical default user" in tf["CmPerson"].reason


def test_as_dict_round_trips_the_template_list(tmp_path):
    floor = C.load_coverage_floor()
    again = C.load_coverage_floor(_write(tmp_path, floor.as_dict()))
    assert {k: v.as_dict() for k, v in again.template_furniture.items()} == {
        k: v.as_dict() for k, v in floor.template_furniture.items()}


@pytest.mark.parametrize("other", ["in_scope_classes", "excluded_not_measurable",
                                   "excluded_present_unmeasured"])
def test_a_class_on_two_lists_raises(tmp_path, doc, other):
    victim = "CmPerson"
    if other == "in_scope_classes":
        doc[other].append(victim)
    else:
        doc[other].append({"class": victim, "reason": "x"})
    with pytest.raises(C.CoverageFloorError, match="BOTH"):
        C.load_coverage_floor(_write(tmp_path, doc))


def test_unknown_measure_raises(tmp_path, doc):
    doc["excluded_template_furniture_natural_key"][0]["measure"] = "vibes"
    with pytest.raises(C.CoverageFloorError, match="measure"):
        C.load_coverage_floor(_write(tmp_path, doc))


def test_empty_reason_raises(tmp_path, doc):
    doc["excluded_template_furniture_natural_key"][1]["reason"] = "  "
    with pytest.raises(C.CoverageFloorError, match="no recorded reason"):
        C.load_coverage_floor(_write(tmp_path, doc))


def test_duplicate_template_row_raises(tmp_path, doc):
    rows = doc["excluded_template_furniture_natural_key"]
    rows.append(dict(rows[0]))
    with pytest.raises(C.CoverageFloorError, match="more than once"):
        C.load_coverage_floor(_write(tmp_path, doc))


def test_missing_class_name_raises(tmp_path, doc):
    doc["excluded_template_furniture_natural_key"][0]["class"] = ""
    with pytest.raises(C.CoverageFloorError, match="no class name"):
        C.load_coverage_floor(_write(tmp_path, doc))


def test_known_absent_stays_in_scope_only(tmp_path, doc):
    doc["known_absent_corpus_wide"].append({"class": "CmPerson", "reason": "x"})
    with pytest.raises(C.CoverageFloorError, match="absent corpus-wide"):
        C.load_coverage_floor(_write(tmp_path, doc))


def test_a_floor_without_the_list_still_loads(tmp_path, doc):
    doc.pop("excluded_template_furniture_natural_key")
    floor = C.load_coverage_floor(_write(tmp_path, doc))
    assert dict(floor.template_furniture) == {}
    rpt = C.classify_coverage(floor, survey=None)
    assert rpt.template_furniture == () and rpt.template_furniture_clean is True


# ===========================================================================
# Coverage: NATURAL_KEY_MEASURED vs NOT-EVALUATED, and reports_clean
# ===========================================================================


def _all_clean_survey(floor):
    return {c: 1 for c in floor.in_scope_classes if c not in floor.known_absent_names}


def _results(src, tgt):
    return T.measure_template_classes(["CmDomainQ", "CmPerson"],
                                      _side(src), _side(tgt))


CLEAN_IN = {"CmDomainQ": {D1: [q("a"), q("b")]}, "CmPerson": {STOCK: person()}}


def _report(results, **kw):
    floor = C.load_coverage_floor()
    return C.classify_coverage(floor, survey=_all_clean_survey(floor),
                               template_furniture_results=results, **kw)


def test_template_check_not_supplied_is_not_evaluated_and_not_clean():
    rpt = _report(None)
    d = rpt.as_dict()
    for b in d["template_furniture"]:
        assert b["status"] == C.STATUS_NOT_EVALUATED
        assert "not supplied" in b["not_evaluated_reason"]
    assert rpt.reports_clean is False
    assert rpt.status_for("CmDomainQ") == C.STATUS_NOT_EVALUATED


def test_template_check_errored_is_not_evaluated_and_never_measured():
    res = _results({"CmDomainQ": {"__error__": "boom"}, "CmPerson": CLEAN_IN["CmPerson"]},
                   CLEAN_IN)
    rpt = _report(res)
    by = {b["class"]: b for b in rpt.as_dict()["template_furniture"]}
    assert by["CmDomainQ"]["status"] == C.STATUS_NOT_EVALUATED
    assert "boom" in by["CmDomainQ"]["not_evaluated_reason"]
    assert by["CmPerson"]["status"] == C.STATUS_NATURAL_KEY_MEASURED
    assert rpt.reports_clean is False


def test_zero_comparisons_is_not_measured():
    res = _results({"CmDomainQ": {}, "CmPerson": {}}, {"CmDomainQ": {}, "CmPerson": {}})
    by = {b["class"]: b for b in _report(res).as_dict()["template_furniture"]}
    assert all(b["status"] == C.STATUS_NOT_EVALUATED for b in by.values())
    assert "zero comparisons" in by["CmPerson"]["not_evaluated_reason"]


def test_measured_with_items_lowers_reports_clean_and_carries_counts():
    src = {"CmDomainQ": {D1: [q("a"), q("b"), q("extra")]},
           "CmPerson": {STOCK: person(), "x": person("Informant")}}
    rpt = _report(_results(src, CLEAN_IN))
    assert rpt.reports_clean is False
    by = {b["class"]: b for b in rpt.as_dict()["template_furniture"]}
    assert by["CmDomainQ"]["status"] == C.STATUS_NATURAL_KEY_MEASURED
    assert by["CmDomainQ"]["counts_by_kind"] == {T.KIND_EXTRA_QUESTION: 1}
    assert by["CmDomainQ"]["authored_not_carried"] == 1
    assert by["CmDomainQ"]["authored_not_carried_status"] == T.AUTHORED_NOT_CARRIED
    assert by["CmPerson"]["counts_by_kind"] == {T.KIND_EXTRA_PERSON: 1}
    assert by["CmDomainQ"]["sample"] and by["CmDomainQ"]["comparisons_performed"] == 1
    assert "never a verdict" in by["CmDomainQ"]["verdict_effect"]
    json.dumps(rpt.as_dict())                       # the artifact block is JSON-able


def test_source_only_ws_alone_lowers_reports_clean():
    src = {"CmDomainQ": {D1: [dict(q("a"), Question={"en": "a", "fr": "a-fr"}), q("b")]},
           "CmPerson": CLEAN_IN["CmPerson"]}
    rpt = _report(_results(src, CLEAN_IN))
    by = {b["class"]: b for b in rpt.as_dict()["template_furniture"]}
    assert by["CmDomainQ"]["counts_by_kind"] == {T.KIND_SOURCE_ONLY_WS: 1}
    assert by["CmDomainQ"]["source_only_ws_alternatives"] == {"fr": 1}
    assert rpt.reports_clean is False


def test_measured_clean_reports_natural_key_measured_and_reports_clean_stays_gated_elsewhere():
    """Template classes measured clean do not, alone, make a report clean (the 78
    in-scope classes still need comparisons); but they no longer block it."""
    rpt = _report(_results(CLEAN_IN, CLEAN_IN))
    by = {b["class"]: b for b in rpt.as_dict()["template_furniture"]}
    assert all(b["status"] == C.STATUS_NATURAL_KEY_MEASURED and b["authored_not_carried"] == 0
               for b in by.values())
    assert rpt.template_furniture_clean is True
    assert rpt.status_for("CmDomainQ") == C.STATUS_NATURAL_KEY_MEASURED
    # The only thing left lowering reports_clean is what lowered it before T073:
    # the known-absent classes (never attempted). The template classes add nothing.
    floor = C.load_coverage_floor()
    full = C.classify_coverage(
        floor, survey=_all_clean_survey(floor), excluded_survey_measured=True,
        comparisons={c: 1 for c in floor.in_scope_classes},
        # #312: the one surveyed CmBaseAnnotation is an in-scope kind.
        kind_counts={"CmBaseAnnotation": {
            "in_scope": 1, "out_of_scope": 0, "total": 1}},
        template_furniture_results=_results(CLEAN_IN, CLEAN_IN))
    assert {c.class_name for c in full.not_evaluated} == set(floor.known_absent_names)
    assert full.template_furniture_clean is True
    assert full.as_dict()["template_furniture"][0]["status"] == C.STATUS_NATURAL_KEY_MEASURED


def test_template_classes_are_not_a_not_on_floor_contradiction():
    floor = C.load_coverage_floor()
    survey = dict(_all_clean_survey(floor), CmDomainQ=7938, CmPerson=1)
    rpt = C.classify_coverage(floor, survey=survey)
    assert not [c for c in rpt.contradictions if c["class"] in ("CmDomainQ", "CmPerson")]


def test_template_classes_are_in_no_claim_count_and_block_all_compared():
    floor = C.load_coverage_floor()
    d = C.classify_coverage(floor, survey=None).as_dict()
    assert set(d["claim_counts"]) == {C.COVERAGE_CLAIM_COMPARED, C.COVERAGE_CLAIM}
    n_listed = d["claim_counts"][C.COVERAGE_CLAIM]
    assert n_listed == len(floor.in_scope_classes) + len(floor.excluded_present_unmeasured)
    assert d["coverage_claim"] == C.COVERAGE_CLAIM


def test_report_only_no_verdict_reads_reports_clean():
    """cycle24-domain.md item 4: reports_clean lowers a flag and nothing on the
    project path turns it into a verdict. Pinned so adding such a path is a
    deliberate edit of this test (T074 or later), not an accident."""
    import re
    readers = []
    for p in list((_ROOT / "debug").rglob("*.py")) + list((_ROOT / "src").rglob("*.py")):
        if p.name == "coverage.py":
            continue
        if re.search(r"\.reports_clean|\[.reports_clean.\]", p.read_text(encoding="utf-8")):
            readers.append(p.name)
    assert readers == []


# ===========================================================================
# The census (shared with feature 038) and the driver
# ===========================================================================


def test_census_pinned_to_82():
    assert census.REQUIRED_CLASS_COUNT == 82
    cl = census.derive_class_list()
    assert len(cl.required_classes) == 82
    assert "CmDomainQ" not in cl.classes and "CmPerson" not in cl.classes


def test_src_census_rejects_a_template_class_also_in_scope(tmp_path):
    floor = json.loads(FLOOR_JSON.read_text(encoding="utf-8"))
    floor["in_scope_classes"].append("CmPerson")
    p = tmp_path / "f.json"
    p.write_text(json.dumps(floor), encoding="utf-8")
    with pytest.raises(census.CoverageIncomplete, match="CmPerson"):
        census.load_coverage_floor(p)


def test_src_census_rejects_a_template_class_also_not_measurable(tmp_path):
    floor = json.loads(FLOOR_JSON.read_text(encoding="utf-8"))
    floor["excluded_not_measurable"].append({"class": "CmDomainQ", "reason": "x"})
    p = tmp_path / "f.json"
    p.write_text(json.dumps(floor), encoding="utf-8")
    with pytest.raises(census.CoverageIncomplete, match="CmDomainQ"):
        census.load_coverage_floor(p)


def test_inventory_template_section_is_not_a_derivation_table():
    text = (_ROOT / census.INVENTORY_DOCUMENT).read_text(encoding="utf-8")
    derived = census.parse_inventory_tables(text)
    assert "CmPerson" not in derived and "CmDomainQ" not in derived
    assert "## TABLE 5 -- TEMPLATE FURNITURE" in text
    assert not any(h.startswith(("## TABLE 1", "## TABLE 2")) and "TEMPLATE" in h
                   for h in text.splitlines())


def test_the_038_provenance_block_gained_no_key():
    """038's classListProvenance is additionalProperties:false and 035 does not
    own it, so T073 adds no provenance key."""
    cl = census.derive_class_list()
    assert set(cl.provenance) <= {
        "inventory_document", "inventory_sha256", "coverage_floor_document",
        "coverage_floor_sha256", "census_additions", "excluded_not_measurable",
        "in_scope_class_count", "natural_key_roster_document", "natural_key_roster_sha256"}


@pytest.mark.parametrize("cls", ["CmDomainQ", "CmPerson"])
def test_driver_predicate_lists_the_template_class_without_registering_it_unlisted(cls):
    floor = C.load_coverage_floor()
    pred = sweep.out_of_scope_predicate(floor)
    got = pred(cls, "some-guid")
    assert got == "floor list: excluded_template_furniture_natural_key"
    assert pred.unlisted == {}
    pred.check()                                    # the R7 HarnessError does not fire


def test_driver_unlisted_source_classes_knows_the_template_list():
    floor = C.load_coverage_floor()
    assert sweep.unlisted_source_classes(
        floor, {"CmDomainQ": 7938, "CmPerson": 1, "ZzX": 4}) == {"ZzX": 4}


def test_driver_unlisted_message_names_the_fourth_list():
    assert "excluded_template_furniture_natural_key" in sweep.unlisted_classes_message({"ZzA": 1})


def test_driver_passes_the_template_results_into_the_coverage_block(tmp_path, monkeypatch):
    """record_plane_2_measurements measures the template classes from the two
    sides' same-open inputs and hands them to classify_coverage."""
    d = tmp_path / "Src"
    d.mkdir()
    (d / "Src.fwdata").write_text("<languageproject>\n</languageproject>\n", encoding="utf-8")
    captured = {}
    monkeypatch.setattr(sweep, "record_field_plane", lambda artifact, **kw: captured.update(kw))
    src = FP.FieldPlaneSide(project="Src", template_furniture=CLEAN_IN)
    tgt = FP.FieldPlaneSide(project="Tgt", template_furniture={
        "CmDomainQ": {D1: [q("a")]}, "CmPerson": CLEAN_IN["CmPerson"]})
    cmp_ = SimpleNamespace(
        class_category_map=C.load_class_category_map(),
        class_counters=lambda: ({}, {}), comparisons_block=lambda: {},
        field_loss_block=lambda: {}, findings_by_class=lambda: {},
        link_findings=lambda: [], value_findings=lambda: [],
        source_side=src, target_side=tgt)
    art = SimpleNamespace(errors=[], project="Src", findings=[])
    sweep.record_plane_2_measurements(
        art, cmp_, measured={}, source_inventory={}, contracts_dir=CONTRACTS,
        projects_root=str(tmp_path), source_name="Src")
    by = {b["class"]: b for b in captured["coverage"]["template_furniture"]}
    assert by["CmPerson"]["status"] == C.STATUS_NATURAL_KEY_MEASURED
    assert by["CmDomainQ"]["status"] == C.STATUS_NATURAL_KEY_MEASURED
    assert by["CmDomainQ"]["counts_by_kind"] == {T.KIND_EXTRA_QUESTION: 1}
    assert captured["coverage"]["reports_clean"] is False


# ===========================================================================
# The live adapter, over a fake reader (nothing opens a project)
# ===========================================================================


class _FakeReader:
    """``read_fields`` over canned objects; also counts reads."""

    def __init__(self, objects):
        self.objects = objects
        self.reads = 0

    def read_fields(self, cls, guid, names):
        obj = self.objects[(cls, guid)]
        self.reads += len(names)
        return {n: obj.get(n) for n in names}


def _fake():
    objs = {
        ("CmSemanticDomain", "dom-a"): {"Questions": ["qa2", "qa1"]},     # sequence order
        ("CmSemanticDomain", "dom-b"): {"Questions": []},
        ("CmDomainQ", "qa1"): {"Question": {"en": "first"}},
        ("CmDomainQ", "qa2"): {"Question": {"en": "second"}, "ExampleWords": {"en": "w"}},
        ("CmPerson", STOCK): {"Name": {"en": "Default User"}},
    }
    by_class = {"CmSemanticDomain": ["dom-a", "dom-b"], "CmDomainQ": ["qa1", "qa2", "qa-orphan"],
                "CmPerson": [STOCK]}
    return _FakeReader(objs), by_class


def test_extract_takes_questions_in_sequence_order_and_keys_every_domain():
    reader, by_class = _fake()
    inputs, stats = T.extract_template_inputs(reader, by_class)
    dq = inputs["CmDomainQ"]
    assert [x["Question"]["en"] for x in dq["dom-a"]] == ["second", "first"]
    assert dq["dom-b"] == []                         # present with zero questions
    assert dq["dom-a"][0]["ExampleWords"] == {"en": "w"}
    assert stats["CmDomainQ"]["questions_unreached"] == 1       # the orphan is counted
    assert inputs["CmPerson"] == {STOCK: {"Name": {"en": "Default User"}}}


def test_extract_error_is_recorded_per_class_and_makes_the_class_not_evaluated():
    reader, by_class = _fake()
    by_class["CmSemanticDomain"].append("dom-missing")           # KeyError in the fake
    inputs, _ = T.extract_template_inputs(reader, by_class)
    assert "__error__" in inputs["CmDomainQ"]
    assert "CmPerson" in inputs and "__error__" not in inputs["CmPerson"]
    out = T.measure_template_classes(["CmDomainQ"], _side(inputs), _side(inputs))
    assert out["CmDomainQ"]["ran"] is False


def test_gather_sets_template_furniture_in_the_same_open(monkeypatch):
    reader, by_class = _fake()
    reader.schema = lambda cls: None
    monkeypatch.setattr(FP, "_enumerate_objects", lambda _p, _n: (dict(by_class), {}))

    class _Proj:
        class WritingSystems:
            @staticmethod
            def GetAll():
                return [SimpleNamespace(Id="en", Handle=1)]

        def GetDefaultVernacularWS(self):
            return ("en", "E")

        def GetDefaultAnalysisWS(self):
            return ("en", "E")

    opened = []
    side = FP.gather_field_plane_side(
        "Ejagham Mini", roster=None, classes=(),
        open_project=lambda n: (opened.append(n) or _Proj(), lambda: None),
        reader_factory=lambda _p: reader)
    assert opened == ["Ejagham Mini"]                # ONE open
    assert set(side.template_furniture) == {"CmDomainQ", "CmPerson"}
    assert side.cost["template_furniture_reads"] > 0
    assert side.cost["template_furniture_errors"] == 0
    # the template reads are NOT folded into the field-plane read counter
    assert side.cost["field_reads"] == 0


def test_gather_with_a_reader_that_cannot_read_fields_reports_errors_not_equality(monkeypatch):
    monkeypatch.setattr(FP, "_enumerate_objects", lambda _p, _n: ({}, {}))

    class _Proj:
        class WritingSystems:
            @staticmethod
            def GetAll():
                return []

        def GetDefaultVernacularWS(self):
            return ("en", "E")

        def GetDefaultAnalysisWS(self):
            return ("en", "E")

    side = FP.gather_field_plane_side(
        "X", roster=None, classes=(),
        open_project=lambda n: (_Proj(), lambda: None),
        reader_factory=lambda _p: SimpleNamespace(reads=0))
    assert all("__error__" in v for v in side.template_furniture.values())
    assert side.cost["template_furniture_errors"] == 2


def test_sample_is_per_kind_so_source_only_ws_cannot_bury_an_order_divergence():
    """QC cycle 24 P2-1: 30 SOURCE_ONLY_WS domains sorted BEFORE one
    ORDER_DIVERGENT domain. A flat first-N sample would show only
    SOURCE_ONLY_WS; the per-kind sample must carry the ORDER item."""
    src, tgt = {}, {}
    for i in range(30):
        d = "a%03d" % i
        src[d] = [q("x")]
        src[d][0]["Question"]["fr"] = "x-fr"
        tgt[d] = [q("x")]
    src["zzz"] = [q("a"), q("b")]
    tgt["zzz"] = [q("b"), q("a")]
    d = T.measure_domain_questions(src, tgt, sample_limit=5).as_dict()
    sampled = [i["kind"] for i in d["sample"]]
    assert T.KIND_ORDER_DIVERGENT in sampled
    assert sampled.count(T.KIND_SOURCE_ONLY_WS) == 5
    assert d["sample_truncated"] is True
    assert d["counts_by_kind"] == {T.KIND_ORDER_DIVERGENT: 1, T.KIND_SOURCE_ONLY_WS: 30}


def test_domain_guids_compare_case_insensitively_and_collisions_raise():
    """QC cycle 24 P3-2: symmetric with measure_persons."""
    assert measure({"ABC": [q("a")]}, {"abc": [q("a")]}).items == []
    with pytest.raises(ValueError):
        measure({"ABC": [q("a")], "abc": [q("a")]}, {"abc": [q("a")]})
