"""Issue #286 -- one Preview/Move narration seam.

`Lib/narration.py` composes operator text section by section (summary,
Preview extra sections under the #164 safe wrapper, dropped, relocated)
so CLI/wizard/stats-panel stop stitching two channels. Rendered text is
preserved: the summary embeds exactly the dropped/relocated lines the
seam exposes standalone (the GUI stats panel now renders those too --
previously CLI-only).
"""
from __future__ import annotations

from gramtrans.Lib import narration, preview
from gramtrans.Lib.models import (
    DroppedItemRecord, RunContext, RunMode, RunPlan, Selection, WSMapping,
)
from gramtrans.Lib.report import RunReport, render_text_summary


def _plan():
    ctx = RunContext(
        source_handle=object(), source_project_name="Src",
        source_project_path="src.fwdata", target_handle=object(),
        target_project_name="Tgt", target_project_path="tgt.fwdata",
        run_id="GT-test", started_at="2026-12-31T00:00:00")
    return RunPlan(context=ctx, selection=Selection(categories={}),
                   ws_mapping=WSMapping(entries=()))


def _record(**kw):
    base = dict(owner_kind="LexSense", owner_guid="12345678-abcd",
                owner_label="wash", field_name="SenseTypeRA",
                item_name="Water", item_guid="dddddddd-0000",
                reason="shared-default diverged")
    base.update(kw)
    return DroppedItemRecord(**base)


def _report():
    return RunReport.build_from_plan(
        _plan(), RunMode.MOVE,
        extra_dropped_items=(
            _record(),
            _record(field_name="Gloss", item_name="ciel",
                    reason="relocated: written in en", relocated=True),
        ))


def test_narrate_report_sections_match_summary_bytes():
    report = _report()
    n = narration.narrate(report=report)
    assert n.summary_lines == tuple(render_text_summary(report))
    # Dropped/relocated sections appear verbatim inside the summary.
    for line in n.dropped_lines + n.relocated_lines:
        assert line in n.summary_lines
    assert any("Dropped references" in ln for ln in n.dropped_lines)
    assert any("different writing system" in ln for ln in n.relocated_lines)
    # Relocated is not in the dropped section (#169 separation preserved).
    assert not any("ciel" in ln for ln in n.dropped_lines)


def test_narrate_plan_extra_lines_and_warning_contract():
    plan = _plan()
    n = narration.narrate(plan=plan, render_extra=lambda p: ("  extra",))
    assert n.extra_lines == ("  extra",)
    assert n.warning == ""
    assert n.preview_detail_lines == ("  extra",)

    def _boom(p):
        raise RuntimeError("renderer broke")
    n2 = narration.narrate(plan=plan, render_extra=_boom)
    assert n2.extra_lines == ()
    assert "Preview detail lines could not be rendered" in n2.warning
    assert "RuntimeError: renderer broke" in n2.warning
    assert n2.preview_detail_lines == ("[WARN] " + n2.warning,)


def test_preview_wrappers_delegate_to_narration():
    plan = _plan()
    lines, warning = preview.safe_preview_extra_lines(
        plan, lambda p: ("  x",))
    assert (lines, warning) == (("  x",), "")
    assert preview.preview_extra_lines_or_warning(
        plan, lambda p: ("  x",)) == ("  x",)
    # Default renderer path (real plan, empty) does not raise.
    lines, warning = preview.safe_preview_extra_lines(plan)
    assert warning == ""


def test_narrate_empty_is_empty():
    n = narration.narrate()
    assert n.summary_lines == n.extra_lines == ()
    assert n.dropped_lines == n.relocated_lines == ()
    assert n.warning == ""


# --- #286 remainder: Preview predicts relocations; Move extra sections ---

def _relocation_fixture():
    """Source item whose Name exists only in 'de' (absent in target, whose
    default analysis WS is 'en'): the CREATE arm relocates it."""
    import types

    from test_issue129_create_arm_multistring import _Ops, _Src, _Target, _WS
    from test_reference_create_paths import _FakeTypedTargetList

    from gramtrans.Lib.models import ReferenceCardinality, ReferenceFieldSpec

    ops = _Ops()
    src = _Src("f" * 8 + "-6666-6666-6666-" + "6" * 12, Name={1: "Hallo"})
    ws = types.SimpleNamespace(
        GetAll=lambda: [_WS("de", 1), _WS("qaa", 2)],
        GetVernacular=lambda: [_WS("qaa", 2)])
    source = types.SimpleNamespace(WritingSystems=ws)
    spec = ReferenceFieldSpec(
        owner_class="LexSense", field_name="ThesaurusItemsRC",
        cardinality=ReferenceCardinality.COLLECTION,
        target_list_path=lambda t: _FakeTypedTargetList(7), hierarchical=True)
    return ops, src, source, spec, _Target(ops)


def test_preview_decide_predicts_relocation_writer_emits(monkeypatch):
    """Planning-cache decide appends the relocated record; the writer emits
    the identical record (same classification, #286)."""
    from gramtrans.Lib import references
    from gramtrans.Lib.models import ReferenceAction
    from test_issue129_create_arm_multistring import _Owner, _run

    ops, src, source, spec, target = _relocation_fixture()
    cache = references.mark_planning_cache({})
    dropped = []
    decision = references.decide_reference(
        src, target, spec, cache, source=source,
        owner_guid=_Owner.Guid.lower(), owner_label="owner-name",
        dropped=dropped)
    assert decision.action is ReferenceAction.CREATE
    assert len(dropped) == 1 and dropped[0].relocated
    assert dropped[0].reason.startswith("relocated:")

    # Writer parity: identical record from apply_reference.
    ops2, src2, source2, _spec2, _t2 = _relocation_fixture()
    written = _run(monkeypatch, src2, ops2, source=source2, owner=_Owner())
    assert written == dropped

    # Move (unmarked cache) decide predicts nothing -- writer owns it.
    dropped_move = []
    references.decide_reference(
        src, target, spec, {}, source=source, dropped=dropped_move)
    assert dropped_move == []


def test_predicted_relocation_partitions_into_preview_report():
    """Report build (#169 classification) routes the predicted record to
    relocated_items, and narration renders it in Preview."""
    from gramtrans.Lib import references
    from gramtrans.Lib.models import RunMode

    _ops, src, source, spec, target = _relocation_fixture()
    dropped = []
    references.decide_reference(
        src, target, spec, references.mark_planning_cache({}),
        source=source, owner_guid="o" * 8, owner_label="owner",
        dropped=dropped)
    report = RunReport.build_from_plan(
        _plan(), RunMode.PREVIEW, extra_dropped_items=tuple(dropped))
    assert len(report.relocated_items) == 1
    assert report.dropped_items == ()
    n = narration.narrate(report=report)
    assert any("relocated:" in ln and "'de'" in ln
               for ln in n.relocated_lines)


def test_move_extra_lines_exclude_live_classified_sections():
    """Move narration shows plan-record sections only (#286 decision):
    overwrite blanking / re-points / custom planned fills excluded."""
    import dataclasses

    plan = _plan()
    # A plan-record section: one other-reference decision summary row.
    from gramtrans.Lib.models import (
        PlannedAction, ReferenceAction, ReferenceDecisionRecord, GrammarCategory,
    )
    action = PlannedAction(
        category=GrammarCategory.SENSE, source_guid="a" * 8,
        intended_target_guid="a" * 8, summary="s",
        reference_decisions=(ReferenceDecisionRecord(
            owner_kind="LexSense", owner_guid="a" * 8,
            field_name="SenseTypeRA", action=ReferenceAction.CREATE,
            item_name="Water", item_guid="b" * 8),))
    plan = dataclasses.replace(plan, actions=(action,))
    move_lines = preview.render_move_extra_lines(plan)
    assert any("Other reference decisions" in ln for ln in move_lines)
    assert not any("Overwrite blanking" in ln for ln in move_lines)
    assert not any("Custom fields" in ln for ln in move_lines)
    # Narration seam selects it via extra_kind="move".
    n = narration.narrate(plan=plan, extra_kind="move")
    assert n.extra_lines == move_lines
    assert n.detail_lines == n.preview_detail_lines
