"""Issue #290: scaffold deferred_links + RunPlan/RunReport hooks.

No Preview/Move behaviour change — SCHEDULE is empty, plan/apply are stubs.
Pins the hybrid public surface and snapshot round-trip for deferred_links.
"""
from __future__ import annotations

import json

from gramtrans.Lib import deferred_links as dl
from gramtrans.Lib.models import (
    GrammarCategory,
    RunContext,
    RunMode,
    RunPlan,
    RunReport,
    Selection,
    WSMapping,
)
from gramtrans.Lib.report import to_snapshot_json


def _ctx() -> RunContext:
    return RunContext(
        source_handle=object(),
        source_project_name="Src",
        source_project_path=r"C:\p\Src",
        target_handle=object(),
        target_project_name="Tgt",
        target_project_path=r"C:\p\Tgt",
        run_id="GT-20261204-000000",
        started_at="2026-12-04T00:00:00",
    )


def _empty_plan(**kwargs) -> RunPlan:
    return RunPlan(
        context=_ctx(),
        selection=Selection(categories={GrammarCategory.AFFIXES: True}),
        ws_mapping=WSMapping(entries=()),
        **kwargs,
    )


# ---------------------------------------------------------------------------
# Module surface + empty stubs
# ---------------------------------------------------------------------------

def test_schedule_includes_msa_slots_and_infl_feats():
    """#291–#294: live SCHEDULE is the full Deferred Link ladder."""
    assert isinstance(dl.SCHEDULE, tuple)
    assert dl.DeferredLinkKind.INFL_FEATURE_LINKS in dl.SCHEDULE
    assert dl.DeferredLinkKind.MSA_SLOTS in dl.SCHEDULE
    assert dl.DeferredLinkKind.MSA_INFL_FEATS in dl.SCHEDULE
    assert dl.DeferredLinkKind.OWNER_FEAT_STRUCS in dl.SCHEDULE
    assert dl.DeferredLinkKind.MATCHED_NC_SEGMENTS in dl.SCHEDULE
    assert dl.DeferredLinkKind.ENTRYREF_CREATE in dl.SCHEDULE
    assert dl.DeferredLinkKind.ENTRYREF_WIRE in dl.SCHEDULE
    assert dl.DeferredLinkKind.COMPLEX_FEATURE_TYPE_RA in dl.SCHEDULE
    assert dl.DeferredLinkKind.STRUCT_TYPE_FEATURES_RS in dl.SCHEDULE
    assert dl.DeferredLinkKind.LATE_RULE_REFS in dl.SCHEDULE
    assert dl.DeferredLinkKind.REF_REPOINT in dl.SCHEDULE
    assert dl.SCHEDULE.index(dl.DeferredLinkKind.INFL_FEATURE_LINKS) < (
        dl.SCHEDULE.index(dl.DeferredLinkKind.MSA_SLOTS))
    assert dl.SCHEDULE.index(dl.DeferredLinkKind.MSA_SLOTS) < dl.SCHEDULE.index(
        dl.DeferredLinkKind.MSA_INFL_FEATS)
    assert dl.SCHEDULE.index(dl.DeferredLinkKind.MSA_INFL_FEATS) < (
        dl.SCHEDULE.index(dl.DeferredLinkKind.OWNER_FEAT_STRUCS))
    assert dl.SCHEDULE.index(dl.DeferredLinkKind.OWNER_FEAT_STRUCS) < (
        dl.SCHEDULE.index(dl.DeferredLinkKind.MATCHED_NC_SEGMENTS))
    assert dl.SCHEDULE.index(dl.DeferredLinkKind.MATCHED_NC_SEGMENTS) < (
        dl.SCHEDULE.index(dl.DeferredLinkKind.ENTRYREF_CREATE))
    assert dl.SCHEDULE.index(dl.DeferredLinkKind.ENTRYREF_CREATE) < (
        dl.SCHEDULE.index(dl.DeferredLinkKind.ENTRYREF_WIRE))
    assert dl.SCHEDULE.index(dl.DeferredLinkKind.ENTRYREF_WIRE) < (
        dl.SCHEDULE.index(dl.DeferredLinkKind.COMPLEX_FEATURE_TYPE_RA))
    assert dl.SCHEDULE.index(dl.DeferredLinkKind.LATE_RULE_REFS) < (
        dl.SCHEDULE.index(dl.DeferredLinkKind.REF_REPOINT))


def test_deferred_link_kind_documents_ladder_order():
    """Declaration order is the intended fixed schedule (#282)."""
    names = [k.name for k in dl.DeferredLinkKind]
    assert names[0] == "INFL_FEATURE_LINKS"
    assert "MSA_SLOTS" in names
    assert "MSA_INFL_FEATS" in names
    assert names[-1] == "REF_REPOINT"


def test_plan_over_empty_source_returns_empty():
    """No lexicon → no deferred links (plan still walks SCHEDULE safely)."""
    class _Empty:
        LangProject = type("LP", (), {"LexDbOA": None})()

    links = dl.plan(source=_Empty(), target=object(),
                    scope=dl.DeferredLinkScope())
    assert links == ()
    result = dl.apply(links, target=object())
    assert isinstance(result, dl.DeferredLinkResult)
    assert result.applied_count == 0
    assert result.failures == ()


def test_preview_lines_and_apply_only_power_helpers():
    assert dl.preview_lines(()) == []
    link = dl.DeferredLink(
        kind=dl.DeferredLinkKind.MSA_SLOTS,
        owner_guid="msa-1",
        endpoint_guids=("slot-1",),
        label="SlotsRC",
    )
    lines = dl.preview_lines((link,))
    assert len(lines) == 1
    assert "msa_slots" in lines[0]
    assert "msa-1" in lines[0]

    # apply_only with no resolvable endpoints → failure records, not a raise.
    result = dl.apply_only(
        (link,), target=object(), kinds=(dl.DeferredLinkKind.MSA_SLOTS,))
    assert isinstance(result, dl.DeferredLinkResult)


def test_deferred_link_rejects_empty_owner():
    import pytest
    with pytest.raises(ValueError, match="owner_guid"):
        dl.DeferredLink(kind=dl.DeferredLinkKind.MSA_SLOTS, owner_guid="")


def test_deferred_link_dict_round_trip():
    link = dl.DeferredLink(
        kind=dl.DeferredLinkKind.MSA_INFL_FEATS,
        owner_guid="msa-2",
        endpoint_guids=("feat-1", "val-1"),
        label="InflFeats",
        attr="InflFeatsOA",
    )
    restored = dl.DeferredLink.from_dict(link.to_dict())
    assert restored == link
    assert dl.links_from_snapshot(dl.links_to_snapshot((link,))) == (link,)


# ---------------------------------------------------------------------------
# RunPlan / RunReport wiring + snapshot round-trip
# ---------------------------------------------------------------------------

def test_run_plan_deferred_links_default_empty():
    plan = _empty_plan()
    assert plan.deferred_links == ()


def test_build_from_plan_carries_deferred_links_and_empty_results():
    link = dl.DeferredLink(
        kind=dl.DeferredLinkKind.MSA_SLOTS,
        owner_guid="msa-1",
        endpoint_guids=("slot-a", "slot-b"),
        label="column",
    )
    plan = _empty_plan(deferred_links=(link,))
    report = RunReport.build_from_plan(plan, RunMode.PREVIEW)
    assert report.deferred_links == (link,)
    assert report.deferred_link_results == ()
    assert report.deferred_link_failures == ()


def test_snapshot_omits_deferred_links_when_empty():
    report = RunReport.build_from_plan(_empty_plan(), RunMode.PREVIEW)
    data = json.loads(to_snapshot_json(report))
    assert "deferred_links" not in data
    assert "deferred_link_results" not in data
    assert "deferred_link_failures" not in data


def test_snapshot_round_trips_deferred_links():
    link = dl.DeferredLink(
        kind=dl.DeferredLinkKind.OWNER_FEAT_STRUCS,
        owner_guid="owner-1",
        endpoint_guids=("spec-1",),
        attr="MsFeaturesOA",
        label="stem feats",
    )
    failure = dl.DeferredLinkFailure(
        kind=dl.DeferredLinkKind.MSA_SLOTS,
        owner_guid="msa-x",
        message="slot missing in target",
        exception_type="",
        endpoint_guids=("slot-z",),
    )
    result = dl.DeferredLinkResult(applied_count=1, failures=(failure,))
    plan = _empty_plan(deferred_links=(link,))
    report = RunReport.build_from_plan(
        plan, RunMode.MOVE,
        extra_deferred_link_results=(result,),
        extra_deferred_link_failures=(failure,),
    )
    data = json.loads(report.to_snapshot_json())

    assert "deferred_links" in data
    restored_links = dl.links_from_snapshot(data["deferred_links"])
    assert restored_links == (link,)

    assert data["deferred_link_results"] == [result.to_dict()]
    restored_result = dl.DeferredLinkResult.from_dict(
        data["deferred_link_results"][0])
    assert restored_result == result

    assert data["deferred_link_failures"] == [failure.to_dict()]
    restored_failure = dl.DeferredLinkFailure.from_dict(
        data["deferred_link_failures"][0])
    assert restored_failure == failure
