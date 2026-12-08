"""T045g / FR-194: the engine-gap ledger. OFFLINE -- no project is opened and
no real ``gh`` call is made. Ledger entries here are FIXTURES; the shipped
ledger is empty (unseeded)."""
from __future__ import annotations

import json
import re
import shutil
import sys
import types
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
for _p in (_REPO / "debug", _REPO / "src", _REPO / "tests" / "integration", _REPO):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from fullsweep import compare, guards, verdict                  # noqa: E402
from fullsweep import census as CE                              # noqa: E402
from fullsweep import fieldplane as FP                          # noqa: E402
from fullsweep import issue_state as IS                         # noqa: E402
from fullsweep import ledger as L                               # noqa: E402
from fullsweep.census import FieldCensus                        # noqa: E402

CONTRACTS = _REPO / "specs" / "035-fullsweep-fidelity" / "contracts"
G1 = "0889c48c-716a-4533-87dd-1a9d17868cd6"
G2 = "26813520-5cb6-4b1c-bef0-a33195ac1586"
PROJ = "Ejagham Mini"


def _entry(**kw):
    raw = {"id": "EG-1", "class": "LexEntry", "field": "ImportResidue",
           "issue": "#999", "evidence": "artifacts/fixture.json"}
    raw.update(kw)
    return {k: v for k, v in raw.items() if v is not ...}


def _entries(*raws):
    return tuple(L.LedgerEntry.from_json(r) for r in raws)


def _write(tmp_path, entries, name="ledger.json"):
    p = tmp_path / name
    p.write_text(json.dumps({"entries": entries}), encoding="utf-8")
    return p


class FakeIssues:
    """dict-backed fake; records every call."""

    def __init__(self, states=None):
        self.states = states or {}
        self.calls = []

    def __call__(self, ref):
        self.calls.append(ref)
        state = self.states.get(ref, "open")
        return IS.IssueState(state, 1.0, "fake %s" % state, ref)


def _spy_no_call(ref):
    raise AssertionError("an issue check was made for %r" % (ref,))


# ===========================================================================
# shipped contract
# ===========================================================================

def test_shipped_ledger_is_empty_and_loads():
    assert L.load_ledger(contracts_dir=CONTRACTS) == ()
    raw = json.loads((CONTRACTS / "engine-gap-ledger.json").read_text(encoding="utf-8"))
    assert raw["entries"] == [] and raw["schema_version"] == 1


def test_sub_absent_constant_matches_fieldplane():
    assert L.SUB_ABSENT == FP.SUB_ABSENT
    assert L.RULE_LINK == FP.RULE_LINK


# ===========================================================================
# loader refusals
# ===========================================================================

def test_missing_file_is_refused(tmp_path):
    with pytest.raises(L.LedgerInvalid, match="does not exist"):
        L.load_ledger(tmp_path / "nope.json")


def test_bad_json_is_refused(tmp_path):
    p = tmp_path / "l.json"
    p.write_text("{not json", encoding="utf-8")
    with pytest.raises(L.LedgerInvalid, match="not valid JSON"):
        L.load_ledger(p)


def test_no_entries_list_is_refused(tmp_path):
    p = tmp_path / "l.json"
    p.write_text("{}", encoding="utf-8")
    with pytest.raises(L.LedgerInvalid, match="'entries' list"):
        L.load_ledger(p)


@pytest.mark.parametrize("missing", ["id", "class", "field", "issue", "evidence"])
def test_missing_required_field_is_refused(tmp_path, missing):
    with pytest.raises(L.LedgerInvalid, match="missing required"):
        L.load_ledger(_write(tmp_path, [_entry(**{missing: ...})]))


@pytest.mark.parametrize("field_", ["id", "class", "field", "issue", "evidence"])
@pytest.mark.parametrize("bad", [None, "", "  ", 3])
def test_null_or_empty_required_field_is_refused(tmp_path, field_, bad):
    with pytest.raises(L.LedgerInvalid):
        L.load_ledger(_write(tmp_path, [_entry(**{field_: bad})]))


def test_duplicate_id_is_refused(tmp_path):
    with pytest.raises(L.LedgerInvalid, match="used twice"):
        L.load_ledger(_write(tmp_path, [_entry(), _entry(field="Other")]))


def test_unknown_field_is_refused(tmp_path):
    with pytest.raises(L.LedgerInvalid, match="unknown"):
        L.load_ledger(_write(tmp_path, [_entry(max_count=3)]))


@pytest.mark.parametrize("bad", ["*", "Import*", ".*", "Foo.+", "Foo.?", "100%", " Foo"])
def test_wildcard_intent_is_refused(tmp_path, bad):
    with pytest.raises(L.LedgerInvalid, match="wildcard|whitespace"):
        L.load_ledger(_write(tmp_path, [_entry(field=bad)]))
    with pytest.raises(L.LedgerInvalid, match="wildcard|whitespace"):
        L.load_ledger(_write(tmp_path, [_entry(**{"class": bad})]))


def test_custom_field_label_with_paren_or_question_is_NOT_refused(tmp_path):
    """Exact match means no pattern check on the label; allowlist.py's
    pattern_offenders would wrongly refuse these."""
    got = L.load_ledger(_write(tmp_path, [_entry(field="Target Equivalent (v2)?")]))
    assert got[0].field_name == "Target Equivalent (v2)?"


@pytest.mark.parametrize("bad", ["abc", "", "#", "#x", "owner#1"])
def test_unparseable_issue_ref_is_refused(tmp_path, bad):
    with pytest.raises(L.LedgerInvalid):
        L.load_ledger(_write(tmp_path, [_entry(issue=bad)]))


@pytest.mark.parametrize("bad", [[], "Ejagham Mini", [""], [1]])
def test_projects_when_present_must_be_a_nonempty_list(tmp_path, bad):
    with pytest.raises(L.LedgerInvalid, match="projects"):
        L.load_ledger(_write(tmp_path, [_entry(projects=bad)]))


# ===========================================================================
# exact match, no patterns, project scope, stale
# ===========================================================================

def _matcher(*raws, project=PROJ, drops=(), signatures=()):
    return L.LedgerMatcher(entries=_entries(*raws), project=project,
                           drop_index=L.DropJoinIndex(drops), signatures=signatures)


def test_exact_class_and_field_only():
    m = _matcher(_entry())
    assert m.match("LexEntry", "ImportResidue", G1).covered
    for cls, fld in [("LexEntry", "ImportResidu"), ("LexEntry", "importresidue"),
                     ("LexSense", "ImportResidue"), ("LexEntr", "ImportResidue")]:
        assert m.match(cls, fld, G1).entry is None


def test_projects_scope_in_scope_matches():
    m = _matcher(_entry(projects=[PROJ]))
    assert m.match("LexEntry", "ImportResidue", G1).covered
    assert m.stale_ids() == ()


def test_projects_scope_out_of_scope_neither_matches_nor_goes_stale():
    m = _matcher(_entry(projects=["Other"]))
    assert m.match("LexEntry", "ImportResidue", G1).entry is None
    assert m.stale_ids() == ()
    assert m.invalidations() == []
    assert m.active is False


def test_absent_projects_means_all_projects():
    for proj in ("A", "B"):
        assert _matcher(_entry(), project=proj).match(
            "LexEntry", "ImportResidue", G1).covered


def test_zero_matches_is_stale_and_one_match_is_not():
    m = _matcher(_entry())
    assert m.stale_ids() == ("EG-1",)
    m.match("LexEntry", "ImportResidue", G1)
    assert m.stale_ids() == ()


def test_stale_invalidates_to_allowlist_invalid_exit_8():
    m = _matcher(_entry())
    v = L.finalize_verdict("PASS_WITH_ALLOWLIST", m)
    assert v == "ALLOWLIST_INVALID" and verdict.exit_code_for(v) == 8
    # but a dead field plane stays VACUOUS, not an invalid ledger
    assert L.finalize_verdict("VACUOUS", m, field_plane_ran=False) == "VACUOUS"
    # a more severe verdict is kept
    assert L.finalize_verdict("HARNESS_ERROR", m) == "HARNESS_ERROR"
    # nothing stale -> verdict untouched; no ledger -> untouched
    m.match("LexEntry", "ImportResidue", G1)
    assert L.finalize_verdict("CLEAN_PASS", m) == "CLEAN_PASS"
    assert L.finalize_verdict("CLEAN_PASS", None) == "CLEAN_PASS"


# ===========================================================================
# the normalizer (isolated) -- including the live-probe measured forms
# ===========================================================================

@pytest.mark.parametrize("raw,expected", [
    # measured live (cycle 17 probe): suffix forms join after stripping
    ("CategoryRA", "Category"), ("MorphTypeRA", "MorphType"), ("MorphRA", "Morph"),
    ("SenseRA", "Sense"), ("MsaRA", "Msa"), ("AnalysesRS", "Analyses"),
    ("InflTypeRA", "InflType"), ("VariantEntryTypesRS", "VariantEntryTypes"),
    ("TypeRA", "Type"), ("Form", "Form"),
    # statically seen in src/gramtrans/Lib
    ("FeaturesOA", "Features"), ("MembersOC", "Members"), ("StrucDescOS", "StrucDesc"),
    ("PhoneEnvRC", "PhoneEnv"), ("ReversalForm", "ReversalForm"),
    # a bare reader name passes through
    ("DefaultFeatures", "DefaultFeatures"),
])
def test_normalizer_maps_accessor_names_to_reader_names(raw, expected):
    assert L.normalize_field_name(raw) == expected


@pytest.mark.parametrize("raw", [
    "verdict",                                  # synthetic, 146 live drops
    "Create", "AppendSentence", "create_in_target", "activate_in_target", "filename",
    "FeaturesOA.FeatureSpecsOC", "StrucDescOS/RightHandSidesOS",
    "AffixTemplatesOS.", "(scalar UPDATE of x)", "", None, 7,
])
def test_normalizer_returns_none_for_unjoinable_forms(raw):
    assert L.normalize_field_name(raw) is None


def test_reader_side_name_is_normalized_for_the_join_too():
    idx = L.DropJoinIndex([{"owner_guid": G1, "field_name": "TypeRA", "reason": "r"}])
    assert idx.reasons_for(G1, "Type")[1] == "field"
    assert idx.reasons_for(G1, "TypeRA")[1] == "field"
    assert idx.reasons_for(G1, "Other")[1] == "none"


# ===========================================================================
# the R5 join and signature refusal
# ===========================================================================

SIGS = L.compile_signatures(
    json.loads((CONTRACTS / "engine-bug-signatures.json").read_text(encoding="utf-8")))


def test_ebs_001_signature_set_is_loaded():
    by_id = dict(SIGS)
    assert "EBS-001" in by_id and by_id["EBS-001"].search("see #123")


def test_join_uses_owner_guid_case_insensitively_and_ignores_owner_kind():
    idx = L.DropJoinIndex([{"owner_guid": G1.upper(), "owner_kind": "MoForm",
                            "field_name": "TypeRA", "reason": "target list absent"}])
    assert idx.reasons_for(G1, "Type") == (("target list absent",), "field")


def test_item_less_drop_is_still_joined():
    idx = L.DropJoinIndex([{"owner_guid": G1, "item_guid": None,
                            "field_name": "Form", "reason": "no item"}])
    assert idx.reasons_for(G1, "Form") == (("no item",), "field")


def test_signature_reason_through_normalized_join_refuses_ebs_001():
    drops = [{"owner_guid": G1, "field_name": "TypeRA",
              "reason": "skipped, see issue #123 for the TODO"}]
    m = _matcher(_entry(field="Type"), drops=drops, signatures=SIGS)
    res = m.match("LexEntry", "Type", G1)
    assert res.covered is False and res.refused["signature_id"]
    assert m.invalidations()[-1]["why"].startswith("refused")
    assert L.finalize_verdict("PASS_WITH_ALLOWLIST", m) == "ALLOWLIST_INVALID"
    assert m.any_consumed() is False


def test_signature_precedence_is_case_insensitive():
    drops = [{"owner_guid": G1, "field_name": "Form", "reason": "SEE ISSUE #5"}]
    m = _matcher(_entry(field="Form"), drops=drops, signatures=SIGS)
    assert m.match("LexEntry", "Form", G1).refused is not None


def test_non_signature_reason_is_consumed_with_reason_kept():
    reason = "target list absent"
    assert not any(p.search(reason) for _i, p in SIGS)
    drops = [{"owner_guid": G1, "field_name": "TypeRA", "reason": reason}]
    m = _matcher(_entry(field="Type"), drops=drops, signatures=SIGS)
    res = m.match("LexEntry", "Type", G1)
    assert res.covered and res.joined_reasons == (reason,)
    assert res.no_drop_reason is False


def test_unjoinable_drop_field_falls_back_to_owner_so_it_cannot_fail_open():
    """`verdict` is a synthetic field (146 live drops) that can never join by
    name. A signature reason on it must STILL refuse: it is not silently
    treated as 'no drop record'."""
    drops = [{"owner_guid": G1, "field_name": "verdict", "reason": "bug #42"}]
    m = _matcher(_entry(), drops=drops, signatures=SIGS)
    res = m.match("LexEntry", "ImportResidue", G1)
    assert res.refused and res.refused["join_basis"] == "owner-fallback"


def test_drop_on_another_owner_or_field_does_not_refuse():
    drops = [{"owner_guid": G2, "field_name": "ImportResidue", "reason": "bug #42"},
             {"owner_guid": G1, "field_name": "OtherRA", "reason": "bug #42"}]
    m = _matcher(_entry(), drops=drops, signatures=SIGS)
    res = m.match("LexEntry", "ImportResidue", G1)
    assert res.covered and res.no_drop_reason is True


def test_no_drop_record_is_eligible_with_a_recorded_no_reason_flag():
    m = _matcher(_entry(), signatures=SIGS)
    res = m.match("LexEntry", "ImportResidue", G1)
    assert res.covered and res.no_drop_reason
    assert m.no_reason_flags == {"EG-1": 1}
    assert res.as_marker()["no_drop_reason"] is True


# ===========================================================================
# issue state: fail-closed, empty ledger makes no call
# ===========================================================================

def test_empty_ledger_makes_no_issue_call():
    assert L.verify_issues((), PROJ, issue_checker=_spy_no_call) == []


def test_out_of_scope_only_ledger_makes_no_issue_call():
    entries = _entries(_entry(projects=["Other"]))
    assert L.verify_issues(entries, PROJ, issue_checker=_spy_no_call) == []


def test_open_issue_passes_and_records_state():
    fake = FakeIssues({"#999": "open"})
    recs = L.verify_issues(_entries(_entry()), PROJ, issue_checker=fake)
    assert recs[0]["state"] == "open" and recs[0]["checked_at"] == 1.0
    assert fake.calls == ["#999"]


def test_closed_and_unverifiable_have_distinct_messages():
    entries = _entries(_entry())
    with pytest.raises(L.LedgerInvalid) as closed:
        L.verify_issues(entries, PROJ, issue_checker=FakeIssues({"#999": "closed"}))
    with pytest.raises(L.LedgerInvalid) as unver:
        L.verify_issues(entries, PROJ, issue_checker=FakeIssues({"#999": "unverifiable"}))
    assert "CLOSED" in str(closed.value) and "UNVERIFIABLE" not in str(closed.value)
    assert "UNVERIFIABLE" in str(unver.value) and "CLOSED" not in str(unver.value)


def _runner(returncode=0, stdout="", stderr="", exc=None):
    def run(cmd, **kw):
        if exc:
            raise exc
        assert cmd[:3] == ["gh", "issue", "view"] and "--repo" in cmd
        assert kw["timeout"]
        return types.SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)
    return run


@pytest.mark.parametrize("runner", [
    _runner(exc=FileNotFoundError("gh")),
    _runner(exc=TimeoutError("slow")),
    _runner(exc=OSError("network")),
    _runner(returncode=1, stderr="API rate limit exceeded"),
    _runner(stdout="not json"),
    _runner(stdout="[]"),
    _runner(stdout='{"state": "MERGED"}'),
    _runner(stdout='{}'),
])
def test_every_gh_failure_is_unverifiable_never_open(runner):
    st = IS.check_issue("#5", runner=runner)
    assert st.state == IS.STATE_UNVERIFIABLE and "unverifiable" in st.detail


def test_gh_open_and_closed_parse():
    assert IS.check_issue("#5", runner=_runner(stdout='{"state": "OPEN"}')).state == "open"
    assert IS.check_issue("#5", runner=_runner(stdout='{"state": "CLOSED"}')).state == "closed"


def test_issue_ref_forms():
    assert IS.parse_issue_ref("#5") == (IS.DEFAULT_REPO, 5)
    assert IS.parse_issue_ref("5") == (IS.DEFAULT_REPO, 5)
    assert IS.parse_issue_ref("a/b#7") == ("a/b", 7)
    assert IS.parse_issue_ref("x") is None


# ===========================================================================
# eligibility and consumption inside the comparator (BLOCKER a)
# ===========================================================================

def _ws():
    return compare.build_writing_system_mapping(["en"], ["en"])


def _comparator(src, tgt, ledger=None):
    return FP.FieldPlaneComparator(
        source_census=FieldCensus(values=src, coverage={c: None for c in src}),
        target_census=FieldCensus(values=tgt, coverage={c: None for c in tgt}),
        ws_mapping=_ws(), source_ws_keys=("en",), target_ws_keys=("en",),
        target_ws_tags=("en",), ledger=ledger)


def _run(comp, ids=(G1,), cls="LexEntry"):
    """Real reconcile_objects with the comparator as the payload comparator."""
    src = {cls: {i: {} for i in ids}}
    return compare.reconcile_objects(
        src, {cls: set()}, {cls: set(ids)}, project=PROJ,
        payload_equal=comp.payload_equal)


def _one_loss_comp(ledger, field="ImportResidue"):
    return _comparator({"LexEntry": {G1: {field: "x"}}},
                       {"LexEntry": {G1: {}}}, ledger=ledger)


def test_without_a_ledger_a_lost_field_is_unaccounted():
    acc = _run(_one_loss_comp(None))
    assert len(acc.unaccounted) == 1
    assert acc.unaccounted[0].detail == compare.UNACCOUNTED_PAYLOAD_DIVERGED


def test_ledger_covered_finding_is_explained_but_still_published():
    m = _matcher(_entry())
    comp = _one_loss_comp(m)
    acc = _run(comp)
    assert acc.unaccounted == ()
    assert acc.counts()[compare.BUCKET_LEDGER_EXPLAINED] == 1
    assert "EG-1" in acc.in_bucket(compare.BUCKET_LEDGER_EXPLAINED)[0].detail
    rows = comp.value_findings()
    assert len(rows) == 1 and rows[0]["field"] == "ImportResidue"       # published
    assert rows[0]["ledger"]["entry_id"] == "EG-1" and rows[0]["ledger"]["consumed"]
    assert m.any_consumed()


def test_partly_covered_object_stays_unaccounted():
    m = _matcher(_entry())
    comp = _comparator({"LexEntry": {G1: {"ImportResidue": "x", "Other": "y"}}},
                       {"LexEntry": {G1: {}}}, ledger=m)
    acc = _run(comp)
    assert len(acc.unaccounted) == 1
    rows = {r["field"]: r for r in comp.value_findings()}
    assert rows["ImportResidue"]["ledger"]["consumed"] and "ledger" not in rows["Other"]


def test_non_eligible_finding_is_not_covered_even_on_the_entrys_field():
    """A wrong value (not absent) is not an engine gap."""
    m = _matcher(_entry())
    comp = _comparator({"LexEntry": {G1: {"ImportResidue": "x"}}},
                       {"LexEntry": {G1: {"ImportResidue": "y"}}}, ledger=m)
    acc = _run(comp)
    assert len(acc.unaccounted) == 1 and not m.any_consumed()
    assert m.stale_ids() == ("EG-1",)


def test_refused_signature_leaves_object_unaccounted():
    drops = [{"owner_guid": G1, "field_name": "ImportResidue", "reason": "see #77"}]
    m = _matcher(_entry(), drops=drops, signatures=SIGS)
    acc = _run(_one_loss_comp(m))
    assert len(acc.unaccounted) == 1 and not m.any_consumed()


def test_ledger_explained_is_falsy_so_unaware_callers_stay_safe():
    assert not compare.LedgerExplained(("a",))


def test_eligibility_predicate():
    assert L.is_ledger_eligible({"subtype": "absent-from-target"})
    assert L.is_ledger_eligible({"kind": "link", "target_value": None})
    assert not L.is_ledger_eligible({"kind": "link", "target_value": "g"})
    assert not L.is_ledger_eligible({"kind": "order", "subtype": None})
    assert not L.is_ledger_eligible({"kind": "ws-alternatives", "subtype": "unmapped-ws"})


# ===========================================================================
# END TO END: consumed -> TOTAL-ACCOUNTING pass -> PASS_WITH_ALLOWLIST, exit 0
# ===========================================================================

def _verdict_for(acc, ledger, loss_matcher_counts=None):
    ctx = guards.RunContext(project=PROJ, accounting=acc)
    total = guards.guard_total_accounting(ctx)
    other = guards.GuardResult(guard="X", result="pass", message="", evidence={})
    results = {"TOTAL-ACCOUNTING": total, "X": other}
    consumed = bool(loss_matcher_counts) or ledger.any_consumed()
    v = verdict.verdict_for_guard_results(results, allowlist_consumed=consumed)
    return total, L.finalize_verdict(v, ledger)


def test_end_to_end_consumed_entry_yields_pass_with_allowlist_exit_0():
    m = _matcher(_entry())
    acc = _run(_one_loss_comp(m))
    total, v = _verdict_for(acc, m)
    assert total.result == "pass"
    assert v == "PASS_WITH_ALLOWLIST" and verdict.exit_code_for(v) == 0


def test_end_to_end_without_entry_is_unexplained_loss():
    m = _matcher()
    acc = _run(_one_loss_comp(m))
    total, v = _verdict_for(acc, m)
    assert total.result == "fail" and v == "UNEXPLAINED_LOSS"


def test_end_to_end_partly_covered_object_fails_total_accounting():
    m = _matcher(_entry())
    comp = _comparator({"LexEntry": {G1: {"ImportResidue": "x", "Other": "y"}}},
                       {"LexEntry": {G1: {}}}, ledger=m)
    total, v = _verdict_for(_run(comp), m)
    assert total.result == "fail" and v == "UNEXPLAINED_LOSS"


def test_end_to_end_stale_entry_on_a_clean_run_is_allowlist_invalid():
    m = _matcher(_entry())
    comp = _comparator({"LexEntry": {G1: {"A": "x"}}}, {"LexEntry": {G1: {"A": "x"}}},
                       ledger=m)
    total, v = _verdict_for(_run(comp), m)
    assert total.result == "pass" and v == "ALLOWLIST_INVALID"
    assert verdict.exit_code_for(v) == 8


def test_end_to_end_nothing_consumed_is_clean_pass():
    m = _matcher()
    comp = _comparator({"LexEntry": {G1: {"A": "x"}}}, {"LexEntry": {G1: {"A": "x"}}},
                       ledger=m)
    _total, v = _verdict_for(_run(comp), m)
    assert v == "CLEAN_PASS"


# ===========================================================================
# census: unseeded marker kept exactly when the ledger is empty
# ===========================================================================

def test_empty_ledger_keeps_the_unseeded_marker():
    m = _matcher()
    comp = _one_loss_comp(m)
    _run(comp)
    blk = comp.field_loss_block()
    assert blk["ledger_covered_by_field"] == "unseeded"
    assert blk["ledger_growth_since_previous_run"] == "unseeded"
    assert blk["lost_by_field"] == {"LexEntry": ["ImportResidue"]}


def test_seeded_ledger_never_filters_lost_by_field_and_publishes_the_eligible_subset():
    """R7 (cycle 19, P1(b)): ``lost_by_field`` is the FULL lost set. A value
    difference is not ledger-eligible, but it is still a loss and must stay
    visible; the eligible subset is a SEPARATE key."""
    m = _matcher(_entry())
    comp = _comparator(
        {"LexEntry": {G1: {"ImportResidue": "x", "Gloss": "a"}}},
        {"LexEntry": {G1: {"Gloss": "b"}}}, ledger=m)
    _run(comp)
    blk = comp.field_loss_block()
    assert blk["ledger_covered_by_field"] == {"LexEntry": ["ImportResidue"]}
    assert blk["lost_by_field"] == {"LexEntry": ["Gloss", "ImportResidue"]}
    assert blk["lost_ledger_eligible_by_field"] == {"LexEntry": ["ImportResidue"]}


def test_ineligible_losses_stay_visible_when_a_ledger_has_entries():
    """Wrong-value, order and writing-system losses are never masked, and the
    loss section never reads '0 lost' while value_findings exist."""
    m = _matcher(_entry())
    comp = _comparator(
        {"LexEntry": {G1: {"Gloss": "a", "Name": {"en": "x"}}}},
        {"LexEntry": {G1: {"Gloss": "b", "Name": {"fr": "x"}}}}, ledger=m)
    _run(comp)
    findings = comp.value_findings()
    assert findings, "the fixture must produce findings"
    blk = comp.field_loss_block()
    assert blk["lost_by_field"], "loss section must not read '0 lost'"
    lost = {(c, f) for c, fs in blk["lost_by_field"].items() for f in fs}
    assert {(r["class"], r["field"]) for r in findings} <= lost
    assert blk["lost_ledger_eligible_by_field"] == {}      # none eligible, still published


def test_entries_all_out_of_scope_for_the_project_do_not_hide_losses():
    m = _matcher(_entry(projects=["Some Other Project"]))
    comp = _comparator({"LexEntry": {G1: {"Gloss": "a"}}},
                       {"LexEntry": {G1: {"Gloss": "b"}}}, ledger=m)
    _run(comp)
    assert comp.field_loss_block()["lost_by_field"] == {"LexEntry": ["Gloss"]}


def test_lost_fields_by_class_default_is_unfiltered():
    counters = {"C": {"A": {"performed": 1, "findings": 2, "refused": 0}}}
    assert CE.lost_fields_by_class(counters) == {"C": ["A"]}
    assert CE.lost_fields_by_class(counters, eligible={"C": []}) == {}


# ===========================================================================
# ALLOWLIST_INVALID wiring in run_one_project (exit 8, not 1)
# ===========================================================================

def _driver():
    import importlib.util
    path = _REPO / "debug" / "run_fullcopy_sweep.py"
    spec = importlib.util.spec_from_file_location("_t045g_driver", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _contracts_copy(tmp_path):
    dst = tmp_path / "contracts"
    shutil.copytree(CONTRACTS, dst)
    return dst


def _invoke(driver, tmp_path, contracts, **kw):
    pinned = types.SimpleNamespace(as_dict=lambda: {"fake": True})
    return driver.run_one_project(
        PROJ, target_name="Target", frozen_sources=(PROJ,),
        allowlist=driver.DEFAULT_ALLOWLIST, run_intent="gate",
        pinned_baseline=pinned, exclude_categories=[], diagnostic_level="normal",
        artifacts_dir=tmp_path / "artifacts", contracts_dir=contracts, **kw)


def test_invalid_loss_allowlist_now_exits_8_not_1(tmp_path):
    contracts = _contracts_copy(tmp_path)
    (contracts / "loss-allowlist.json").write_text(
        json.dumps({"entries": [{"id": "broken"}]}), encoding="utf-8")
    art = _invoke(_driver(), tmp_path, contracts, issue_checker=_spy_no_call)
    assert art.verdict == "ALLOWLIST_INVALID" and art.exit_code == 8
    assert "FR-115" in art.reason
    assert list((tmp_path / "artifacts").rglob("*.json"))      # artifact written


def test_invalid_ledger_exits_8(tmp_path):
    contracts = _contracts_copy(tmp_path)
    (contracts / "engine-gap-ledger.json").write_text("{bad", encoding="utf-8")
    art = _invoke(_driver(), tmp_path, contracts)
    assert (art.verdict, art.exit_code) == ("ALLOWLIST_INVALID", 8)


@pytest.mark.parametrize("state,word", [("closed", "CLOSED"), ("unverifiable", "UNVERIFIABLE")])
def test_closed_or_unverifiable_issue_exits_8_with_distinct_message(tmp_path, state, word):
    contracts = _contracts_copy(tmp_path)
    (contracts / "engine-gap-ledger.json").write_text(
        json.dumps({"entries": [_entry()]}), encoding="utf-8")
    art = _invoke(_driver(), tmp_path, contracts,
                  issue_checker=FakeIssues({"#999": state}))
    assert (art.verdict, art.exit_code) == ("ALLOWLIST_INVALID", 8)
    assert word in art.reason


def test_invalid_entry_exits_8(tmp_path):
    contracts = _contracts_copy(tmp_path)
    (contracts / "engine-gap-ledger.json").write_text(
        json.dumps({"entries": [_entry(field="Foo*")]}), encoding="utf-8")
    art = _invoke(_driver(), tmp_path, contracts)
    assert art.exit_code == 8 and "wildcard" in art.reason
